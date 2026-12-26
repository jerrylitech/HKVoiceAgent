"""CPU tests for the deterministic local smoke chain (no model downloads)."""

from __future__ import annotations

import json
import pathlib
import re
import threading
import urllib.request

import pytest

from data.smoke.generate_smoke_audio import generate
from hkvoiceagent.harness.dashboard_actuals import build_actual_dashboard_telemetry
from hkvoiceagent.harness.smoke_dashboard import dashboard_link
from hkvoiceagent.harness.smoke_voice_pipeline import (
    load_seed_rows,
    run_smoke,
)
from hkvoiceagent.harness.user_feedback_collector import (
    FeedbackValidationError,
    append_feedback,
    export_augmentation_candidates,
    feedback_summary,
    make_feedback_server,
    update_feedback_status,
)


def _seed_into(tmp_path: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path]:
    out = tmp_path / "seed"
    manifest_path, sources_path = generate(out)
    return manifest_path, sources_path


def _profile(tmp_path: pathlib.Path) -> dict:
    manifest_path, sources_path = _seed_into(tmp_path)
    return {
        "name": "test-smoke",
        "seed_manifest": str(manifest_path),
        "seed_sources": str(sources_path),
        "out_dir": str(tmp_path / "out"),
    }


def test_generate_seed_audio_is_deterministic(tmp_path):
    manifest_a, _ = _seed_into(tmp_path / "a")
    manifest_b, _ = _seed_into(tmp_path / "b")
    rows_a = load_seed_rows(manifest_a)
    rows_b = load_seed_rows(manifest_b)
    for row_a, row_b in zip(rows_a, rows_b):
        assert (
            pathlib.Path(row_a.pop("audio_path")).name == pathlib.Path(row_b.pop("audio_path")).name
        )
        assert row_a == row_b
    wav_a = sorted((tmp_path / "a" / "audio").glob("*.wav"))
    wav_b = sorted((tmp_path / "b" / "audio").glob("*.wav"))
    assert [p.name for p in wav_a] == [p.name for p in wav_b]
    assert all(a.read_bytes() == b.read_bytes() for a, b in zip(wav_a, wav_b))


def test_seed_manifest_matches_sample_schema(tmp_path):
    manifest_path, _ = _seed_into(tmp_path)
    rows = load_seed_rows(manifest_path)
    assert {row["lang"] for row in rows} == {"yue", "zh", "en"}
    for row in rows:
        assert row["sample_rate"] == 16_000
        assert len(row["alignment"]) == 3
        assert row["license_ref"] == "CC0-1.0"


def test_deterministic_smoke_chain_passes_acceptance(tmp_path):
    profile = _profile(tmp_path)
    report = run_smoke(profile, with_model=False, out_dir=pathlib.Path(profile["out_dir"]))
    assert report["ok"] is True
    assert report["tier"] == "deterministic"
    assert all(report["acceptance"].values())
    kept_counts = [stage["kept"] for stage in report["funnel_counters"].values()]
    assert kept_counts == sorted(kept_counts, reverse=True)

    out_dir = pathlib.Path(profile["out_dir"])
    assert (out_dir / "trajectory.json").exists()
    assert (out_dir / "smoke-report.json").exists()
    assert (out_dir / "counters-smoke.json").exists()
    replies = sorted(out_dir.glob("reply-*.wav"))
    assert len(replies) == 3

    trajectory = json.loads((out_dir / "trajectory.json").read_text(encoding="utf-8"))
    assert trajectory["task"]["task_id"] == "smoke-voice"
    assert trajectory["outcome"]["tasks_completed"] == 3
    assert trajectory["outcome"]["success"] is True
    assert len(trajectory["language_decisions"]) == 3


def test_policy_mirrors_seed_language_per_clip(tmp_path):
    profile = _profile(tmp_path)
    report = run_smoke(profile, with_model=False, out_dir=pathlib.Path(profile["out_dir"]))
    decided = {clip["id"]: clip["decided"] for clip in report["clips"]}
    assert decided == {"smoke-yue": "yue", "smoke-zh": "zh", "smoke-en": "en"}


def _iter_tables(value):
    if isinstance(value, dict):
        if "columns" in value and "rows" in value:
            yield value
        for child in value.values():
            yield from _iter_tables(child)
    elif isinstance(value, list):
        for child in value:
            yield from _iter_tables(child)


def _assert_standardized_schema(telemetry: dict) -> None:
    assert telemetry["meta"]["schema_version"] == "1"
    tables = list(_iter_tables(telemetry))
    assert tables
    for table in tables:
        keys = [column["key"] for column in table["columns"]]
        assert len(keys) == len(set(keys))
        assert table["rows"]
        for row in table["rows"]:
            for column in table["columns"]:
                key = column["key"]
                fields = (
                    (f"{key}_en", f"{key}_zh") if column.get("format") == "bilingual" else (key,)
                )
                assert all(field in row for field in fields), key


def _assert_tables_aligned(page: str) -> None:
    assert "<th><th" not in page
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", page, flags=re.DOTALL)
    assert tables
    for table in tables:
        rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, flags=re.DOTALL)
        counts = []
        for row in rows:
            cells = re.findall(r"<(?:th|td)\b([^>]*)>", row)
            count = 0
            for attrs in cells:
                match = re.search(r'colspan="(\d+)"', attrs)
                count += int(match.group(1)) if match else 1
            counts.append(count)
        if counts:
            assert len(set(counts)) == 1, counts


def _table_keys(telemetry: dict) -> list[dict]:
    return [
        {
            key: [column["key"] for column in value["columns"]]
            for key, value in stage.items()
            if isinstance(value, dict) and "columns" in value and "rows" in value
        }
        for stage in telemetry.values()
        if isinstance(stage, dict)
    ]


def test_dashboard_schema_is_stable_and_aligned_with_docs(tmp_path):
    profile = _profile(tmp_path)
    out_dir = pathlib.Path(profile["out_dir"])
    run_smoke(profile, with_model=False, out_dir=out_dir)
    telemetry_a = build_actual_dashboard_telemetry(out_dir)
    telemetry_b = build_actual_dashboard_telemetry(out_dir)
    _assert_standardized_schema(telemetry_a)
    assert _table_keys(telemetry_a) == _table_keys(telemetry_b)

    page = (out_dir / "dashboard.html").read_text(encoding="utf-8")
    _assert_tables_aligned(page)
    assert 'class="funnel-bar"' in page
    assert 'class="bar drop"' in page

    for evidence in (
        "Corpus scale",
        "Dataset distributions",
        "Dataset browser",
        "Audio funnel",
        "Mixing and gates",
        "Manifest rows",
        "Data counters",
        "Models",
        "Profile and tier settings",
        "Training config files",
        "Profile settings",
        "Training run",
        "SFT",
        "DPO",
        "GRPO",
        "OPD",
        "Inference overview",
        "Stage timings",
        "Clip routing and replies",
        "Runtime guardrails",
        "Report",
        "Harness overview",
        "Task outcome",
        "Episode actions",
        "Language policy",
        "Tool feedback",
        "Trajectory JSON",
        "Eval summary",
        "Acceptance checks",
        "Stage metrics",
        "Safety gates",
        "Gate results",
        "Policy and boundary",
        "License gate evidence",
        "Ops overview",
        "Feedback dashboard",
        "Configured scrape jobs",
        "Configured alerts",
        "Ops artifacts and configs",
        "smoke-yue",
        "smoke-zh",
        "smoke-en",
        "reply-smoke-yue.wav",
        "local-smoke",
        "deterministic",
        "tone-stub",
        "CC0-1.0",
        "prometheus.yml",
        "alerts.yml",
        "user-feedback.jsonl",
    ):
        assert evidence in page


def test_dashboard_renders_report_and_file_link(tmp_path):
    profile = _profile(tmp_path)
    out_dir = pathlib.Path(profile["out_dir"])
    report = run_smoke(profile, with_model=False, out_dir=out_dir)

    page = (out_dir / "dashboard.html").read_text(encoding="utf-8")
    ui_page = page.split('data-stage-panel="docs"', 1)[0]
    assert report["profile"] in page
    assert report["tier"] in page
    assert "<title>🎙️ HK Voice Agent</title>" in page
    assert '<header class="top"><div class="header-copy">' in page
    assert (
        '<a class="header-github" href="https://github.com/jerrylitech/HKVoiceAgent" '
        'target="_blank" rel="noreferrer" aria-label="HKVoiceAgent on GitHub">'
        '<svg class="github-icon"'
    ) in page
    assert "</svg><span>HKVoiceAgent</span></a>" in page
    assert 'class="page-eyebrow"' not in page and 'class="run-meta"' not in page
    assert 'class="page-subtitle"' not in page
    assert '<h3 class="doc-title"' in page
    assert '<div class="doc-body doc-lang" lang="en"><h2' not in page
    assert '<div class="doc-body doc-lang" lang="zh"><h2' not in page
    assert 'class="file-source"' in page
    assert "section-jump" in page
    assert "section-jump-label" not in page and "On this page" not in page
    assert "function updateSectionJump" in page
    assert "function requestSectionJumpUpdate" in page
    assert 'window.addEventListener("scroll", requestSectionJumpUpdate' in page
    assert "smoke dashboard" not in ui_page
    assert 'data-zh="数据"' in page
    assert 'data-zh="运维"' in page
    assert page.count('data-stage-tab="') == 13
    assert page.count('data-stage-panel="') == 13
    assert 'data-stage-tab="data"' in page and 'data-stage-tab="ops"' in page
    assert 'data-stage-tab="annotation"' in page and 'data-stage-panel="annotation"' in page
    assert 'data-stage-tab="feedback"' in page and 'data-stage-panel="feedback"' in page
    assert 'data-stage-tab="people"' in page and 'data-stage-panel="people"' in page
    assert 'data-stage-tab="smoke"' not in page and 'data-stage-panel="smoke"' not in page
    assert 'data-stage-tab="docs"' in page and 'data-stage-panel="docs"' in page
    assert 'data-stage-tab="test"' in page and 'data-stage-panel="test"' in page
    assert page.index('data-stage-tab="docs"') < page.index('data-stage-tab="test"')
    assert page.index('data-stage-tab="ops"') < page.index('data-stage-tab="annotation"')
    assert "data-stage-sep" in page
    assert 'id="task-toggle"' in page and 'id="task-menu"' in page
    task_match = re.search(r'data-task-choice="(\d{8}-\d{4}-test)"', page)
    assert task_match is not None
    task_key = task_match.group(1)
    assert 'data-task-choice="20261226"' not in page
    assert 'data-task-choice="pipeline"' not in page and 'data-task-choice="test"' not in page
    assert page.count(f'data-task-panel="{task_key}"') == 8
    assert 'id="task-add-toggle"' in page and 'id="task-add-form"' in page
    assert "M3.5 7.5a2 2 0 0 1 2-2h4l2 2h7" in page
    assert page.index('id="lang-toggle"') < page.index('id="task-toggle"')
    assert page.index('id="task-toggle"') < page.index('id="account-toggle"')
    assert 'class="docs-frame"' not in page
    assert "<iframe" not in page
    assert 'class="docs-browser"' in page
    assert page.count('<button class="docs-nav-btn') == 16
    assert page.count('<article class="doc-panel"') == 16
    assert page.count('<div class="docs-group"') == 9
    for group_label in (
        "System Design",
        "系统设计",
        "1 / DATA",
        "2 / MODEL",
        "3 / TRAINING",
        "4 / INFERENCE",
        "5 / HARNESS",
        "6 / EVAL",
        "7 / SAFETY",
        "8 / OPS",
    ):
        assert group_label in page
    assert 'data-doc-target="readme"' in page
    assert 'data-en="🎙️ HK Voice Agent" data-zh="🎙️ HK Voice Agent"' in page
    assert 'data-en="Analysis" data-zh="分析"' in page
    assert ".dataset-dialog-body table { font-size: 12px; table-layout: fixed; }" in page
    assert ".dataset-dialog-body td { vertical-align: top; overflow-wrap: anywhere; }" in page
    assert 'data-doc-panel="readme"' in page and 'data-doc-panel="ops-runbook"' in page
    assert 'class="doc-source-link"' in page
    assert 'class="doc-body doc-lang" lang="en"' in page
    assert 'class="doc-body doc-lang" lang="zh"' in page
    assert "../../docs/" not in page
    assert 'href="#doc-engineering-challenges"' in page
    assert "github.com/jerrylitech/HKVoiceAgent/blob/main/docs/engineering-challenges.md" in page
    assert page.count('class="ref-banner"') == 0
    assert 'class="section-note muted"' not in page
    assert (
        "README.md and docs/*.md, grouped by System Design and the eight lifecycle stages."
        not in page
    )
    assert "README.md 与 docs/*.md，按系统设计与八个生命周期阶段分组。" not in page
    assert "<p>English: <a" not in page
    assert "参考模拟数据" not in page
    assert "固定种子生成" not in page
    assert "stage-index" not in page
    assert "01 / " not in page
    assert "tab-number" not in page
    assert ">01<" not in page and ">08<" not in page
    assert 'class="snapshot-bar"' not in ui_page
    assert "Reference scale snapshot" not in ui_page
    assert "参考规模快照" not in ui_page
    assert "TensorBoard" not in ui_page
    assert "TensorBoard tags" not in ui_page
    assert "（TensorBoard 标签）" not in ui_page
    assert "(live measurement)" not in ui_page and "（实测）" not in ui_page
    assert ">打开 " not in ui_page
    assert ui_page.count('target="_blank"') == 1
    test_panel = page.split('data-stage-panel="test"', 1)[1]
    assert test_panel.count('data-en="Test" data-zh="测试">Test</button>') == 8
    assert test_panel.count('data-en="View" data-zh="查看">View</button>') == 8
    assert test_panel.count('data-test-run="') == 8
    assert test_panel.count('data-stage-jump="') == 8
    assert 'class="actions"' not in test_panel
    for key in ("data", "model", "training", "inference", "harness", "eval", "safety", "ops"):
        assert f'data-test-run="{key}"' in test_panel
        assert f'data-stage-jump="{key}"' in test_panel
    assert "run data test" not in page
    assert "function createTestTask" in page
    assert "pad2(date.getDate())" in page and "pad2(date.getHours())" in page
    assert "Unit tests" in test_panel and "单元测试" in test_panel
    assert "Stage tests" not in test_panel and "阶段测试" not in test_panel
    assert 'data-en="Stage" data-zh="阶段"' in test_panel
    assert 'data-en="Description" data-zh="说明"' in test_panel
    assert 'data-en="Test" data-zh="测试"' in test_panel
    assert 'data-en="Result" data-zh="结果"' in test_panel
    assert "Runs the deterministic smoke pipeline over seed data" in test_panel
    assert "在种子数据上运行确定性 smoke 链路" in test_panel
    assert (
        "Runs the deterministic training smoke configuration and verifies SFT / OPD / RL artifacts."
        in test_panel
    )
    assert "运行确定性训练 smoke 配置，检查 SFT / OPD / RL 产物。" in test_panel
    assert "SFT / DPO / GRPO / OPD" not in test_panel
    assert "run data smoke" not in page
    assert "device-service-tools" not in ui_page
    assert "scenario-simulator" not in ui_page and "voice-tools" not in ui_page
    assert "Corpus scale" in page
    assert "Models" in page and "Profile and tier settings" in page
    assert "Training smoke" not in page
    assert "Training run" in page and "SFT" in page and "DPO" in page and "GRPO" in page
    assert "OPD" in page
    assert "Runtime guardrails" in page
    assert "Trajectory JSON" in page
    assert 'class="kpi-grid"' in page
    assert 'class="scalar-grid"' not in ui_page
    assert 'class="scalar"' not in ui_page
    assert 'viewBox="0 0' in page
    assert "<pre>" in page
    assert "smoke-report.json" in page
    assert "prometheus.yml" in page
    assert "alerts.yml" in page
    assert "user-feedback.jsonl" in page
    assert 'id="lang-toggle"' in page
    assert 'class="globe-icon"' in page
    assert 'role="menu"' in page and 'id="lang-menu"' in page
    assert 'data-lang-choice="en"' in page and 'data-lang-choice="zh"' in page
    assert page.index('id="lang-toggle"') < page.index('id="account-toggle"')
    assert 'id="account-toggle"' in page
    assert 'class="account-icon"' in page
    assert 'id="account-menu"' in page
    assert 'id="account-login"' in page and 'id="account-logout"' in page
    assert 'id="account-switch"' in page and 'id="account-switch-list"' in page
    assert 'data-account-action="switch"' in page
    assert 'data-account-action="login"' in page and 'data-account-action="logout"' in page
    assert 'data-switch-user="u-admin"' in page
    assert 'data-switch-user="u-annotator"' in page
    assert 'data-switch-user="u-experience"' in page
    assert 'data-switch-role="u-admin"' in page
    assert "Switch account" in page and "切换账号" in page
    assert 'id="login-dialog"' in page and 'id="login-form"' in page
    assert 'id="signed-out"' in page
    assert 'id="no-access"' in page
    assert 'id="account-reset"' not in page
    assert 'data-account-action="reset"' not in page
    assert "Reset demo roles and permissions" not in page
    assert "重置示例角色与权限" not in page
    assert 'id="dashboard-config"' in page
    assert 'const languageKey = sessionKey + "-language";' in page
    assert "history.replaceState" in page
    assert "window.location.hash.slice(1)" in page
    assert 'id="identity-toggle"' not in page
    assert "data-identity-choice" not in page
    assert "overflow: visible;" in page
    assert 'data-user-role="u-admin"' in page
    assert 'data-user-role="u-annotator"' in page
    assert 'data-user-role="u-experience"' in page
    assert 'const statusOverrideKey = sessionKey + "-statuses";' in page
    assert 'data-user-status="u-admin"' in page
    assert '<select class="role-select" data-user-status="u-admin"' in page
    assert 'data-en="Enabled" data-zh="启用"' in page
    assert 'data-en="Disabled" data-zh="停用"' in page
    assert '<span class="pill" data-user-status=' not in page
    assert 'data-user-permission="u-admin"' in page
    assert "data-user-session" not in page
    assert "data-user-extra-permission" not in page
    assert "Chen Jie" in page and "Lin Yu" in page and "Wang Hao" in page
    assert 'data-zh="管理员"' in page and 'data-zh="标注员"' in page and 'data-zh="体验官"' in page
    assert "Experiencer" in page
    assert "Reviewer" in page and "Researcher" in page and "Operator" in page
    assert 'data-zh="审核员"' in page and 'data-zh="研究员"' in page and 'data-zh="运维员"' in page
    assert '<option value="reviewer"' in page
    assert '<option value="researcher"' in page
    assert '<option value="operator"' in page
    assert "Experience officer" not in page
    assert "experience_officer" not in page
    assert '"permissions":["data","annotation","eval","docs"]' in page
    assert (
        '"permissions":["data","model","training","inference","harness","eval","safety","test","docs"]'
        in page
    )
    assert (
        '"permissions":["inference","harness","eval","safety","ops","feedback","test","docs"]'
        in page
    )
    assert '"permissions":["data","annotation","docs"]' in page
    assert '"permissions":["feedback","docs"]' in page
    assert 'data-user-permission="u-admin" value="data" checked>' in page
    assert 'data-user-permission="u-admin" value="data" checked disabled' not in page
    assert "permission-option default" not in page
    assert "Grant extra permissions" not in page and "增加额外权限" not in page
    assert "All tabs" not in ui_page and "全部标签" not in ui_page
    assert 'data-en="Permissions" data-zh="权限"' in page
    assert 'data-en="Status" data-zh="状态"' in page
    assert 'data-en="Scope" data-zh="范围"' in page
    assert "data-user-action" not in ui_page
    assert "Models" in page and "模型" in page
    assert "Profile and tier settings" in page and "Profile 与档位配置" in page
    assert "Training config files" in page and "训练配置文件" in page
    assert "Profile settings" in page and "Profile 配置" in page
    assert "Inference overview" in page and "推理概览" in page
    assert "Clip routing and replies" in page and "音频路由与回复" in page
    assert "Runtime guardrails" in page and "运行护栏" in page
    assert "Harness overview" in page and "Harness 概览" in page
    assert "Task outcome" in page and "任务结果" in page
    assert "Episode actions" in page and "Episode 动作" in page
    assert "Language policy" in page and "语言策略" in page
    assert "Tool feedback" in page and "工具反馈" in page
    assert "Trajectory JSON" in page
    assert "Eval summary" in page and "评测摘要" in page
    assert "Acceptance checks" in page and "验收检查" in page
    assert "Stage metrics" in page and "阶段指标" in page
    assert "Safety gates" in page and "安全门禁" in page
    assert "Gate results" in page and "门禁结果" in page
    assert "Policy and boundary" in page and "策略与边界" in page
    assert "License gate evidence" in page and "许可门禁证据" in page
    assert "Ops overview" in page and "运维概览" in page
    assert "Configured scrape jobs" in page and "已配置抓取任务" in page
    assert "Configured alerts" in page and "已配置告警" in page
    assert "Ops artifacts and configs" in page and "运维产物与配置" in page
    assert "Personnel management" in page and "Role permissions" in page
    assert "no server database" not in ui_page
    assert "未接入服务端数据库" not in ui_page
    assert "hk-dashboard-session" in page
    assert "EN | 中文" not in page
    assert "data-copy=" in page
    assert "data-audio=" in page
    assert 'id="task-add-toggle"' in page
    assert 'role="tablist"' in page and 'role="tabpanel"' in page
    assert 'aria-controls="data"' in page and 'aria-labelledby="tab-data"' in page
    assert "ArrowRight" in page and "ArrowLeft" in page
    assert "data-table-filter" not in page
    assert "Filter rows in this stage" not in page
    assert "data-dataset-browser" in page
    assert "data-dataset-filter" in page
    assert "data-dataset-row" in page
    assert "data-dataset-dialog" in page
    assert "data-dataset-reset" in page
    assert "showModal" in page
    assert "Data annotation platform" not in ui_page
    assert "data-annotation-platform" not in ui_page
    assert "Annotation queue" in page and "标注队列" in page
    assert 'data-dataset-filter="lang"' in page
    assert 'data-dataset-filter="zone"' in page
    assert 'data-dataset-filter="noise"' in page
    assert 'data-dataset-filter="license"' in page
    assert 'data-dataset-filter="reviewer"' not in page
    assert "Dataset distributions" in page
    assert "Dataset browser" in page
    assert "Language distribution (manifest segments)" in page
    assert "Zone distribution (manifest segments)" in page
    assert "Noise profile distribution (manifest segments)" in page
    assert "SNR bands (manifest segments)" in page
    assert page.count('class="dataset-row"') == 9
    assert page.count('class="dataset-dialog"') == 9
    data_panel = page.split('data-stage-panel="data"', 1)[1].split('data-stage-panel="model"', 1)[0]
    model_panel = page.split('data-stage-panel="model"', 1)[1].split(
        'data-stage-panel="training"', 1
    )[0]
    assert 'class="detail-row"' in data_panel
    assert 'class="detail-row"' in model_panel
    assert "data-detail-json=" in data_panel and "data-detail-json=" in model_panel
    detail_rows = page.count('class="detail-row"')
    assert detail_rows > 0
    assert page.count('data-detail-row="') == detail_rows
    assert page.count('data-detail-title="') == detail_rows
    assert page.count('data-detail-json="') == detail_rows
    assert 'id="row-detail-dialog"' in page
    assert "data-row-detail-prev" in page and "data-row-detail-next" in page
    assert "data-row-detail-copy" in page and "data-row-detail-close" in page
    assert "Original transcript" in data_panel
    assert "Raw manifest record" in data_panel
    assert "Original config" in model_panel
    assert "Reply transcript" in page and "Rollout" in page
    assert "Raw action" in page and "Raw rollout" in page and "Raw feedback" in page
    assert "function renderMermaid" in page
    assert "function mermaidOrthogonalRoute" in page
    assert "function mermaidPlaceLabel" in page
    assert 'id="feedback-form"' in page
    assert "http://127.0.0.1:8788/feedback" in page
    assert "localStorage" in page and "hk-feedback-queue" in page
    assert "data-feedback-download" in page
    assert "Feedback dashboard" in page
    assert "Feedback submission" in page
    ops_panel = page.split('data-stage-panel="ops"', 1)[1].split(
        'data-stage-panel="annotation"', 1
    )[0]
    feedback_panel = page.split('data-stage-panel="feedback"', 1)[1].split(
        'data-stage-panel="people"', 1
    )[0]
    people_panel = page.split('data-stage-panel="people"', 1)[1].split(
        'data-stage-panel="docs"', 1
    )[0]
    assert 'id="feedback-form"' not in ops_panel
    assert "Feedback dashboard" in ops_panel
    assert 'id="feedback-form"' in feedback_panel
    assert 'data-user-role="u-admin"' in people_panel
    assert 'id="feedback-form"' not in people_panel
    assert "Audio and credentials are never requested." not in feedback_panel
    assert "表单不收集音频与凭据。" not in feedback_panel
    assert "·" not in page
    assert "wiring check, not a quality gate" not in ui_page
    assert "smoke-yue" in page
    assert "reply-smoke-yue.wav" in page

    telemetry = json.loads((out_dir / "scale-telemetry.json").read_text(encoding="utf-8"))
    assert telemetry["meta"]["kind"] == "actual_local_smoke_run"
    assert telemetry["meta"]["profile"] == report["profile"]
    assert telemetry["meta"]["tier"] == "deterministic"
    assert telemetry["meta"]["source"] == "local smoke artifacts and repository configs"
    assert set(telemetry) >= {
        "meta",
        "data",
        "model",
        "training",
        "inference",
        "harness",
        "eval",
        "safety",
        "ops",
    }
    data = telemetry["data"]
    assert len(data["kpis"]) == 4
    assert "9" in {item["value"] for item in data["kpis"]}
    assert len(data["funnel"]["rows"]) == 8
    assert len(data["mix"]["rows"]) == 3
    assert len(data["manifest"]["rows"]) == 9
    assert len(data["annotation"]["rows"]) == 3
    assert len(data["profile_charts"]) == 4
    browser = data["dataset_browser"]
    assert browser["key"] == "smoke"
    assert len(browser["samples"]) == 9
    assert {item["key"] for item in browser["filters"]} == {
        "lang",
        "zone",
        "noise",
        "license",
    }
    assert {item["key"] for item in browser["columns"]} >= {
        "sample_id",
        "lang",
        "duration_s",
        "zone",
        "snr_db",
        "license",
    }
    assert all(
        {"lang", "zone", "noise", "license"} <= set(sample["facets"]) and sample["details"]
        for sample in browser["samples"]
    )
    assert all(
        any(
            detail["label_en"] == "Original transcript" and detail["value"]
            for detail in sample["details"]
        )
        and any(
            detail["label_en"] == "Raw manifest record" and detail["value"]
            for detail in sample["details"]
        )
        for sample in browser["samples"]
    )
    model = telemetry["model"]
    assert len(model["models"]["rows"]) == 3
    assert {row["component"] for row in model["models"]["rows"]} == {"vad", "asr", "tts"}
    assert len(model["configs"]["rows"]) == 4
    assert all(row.get("Original config") for row in model["configs"]["rows"])
    training = telemetry["training"]
    assert training["kpis"]
    assert training["rows"]
    for key in ("sft", "dpo", "rl", "opd"):
        assert training[key]["rows"]
    inference = telemetry["inference"]
    assert len(inference["routing"]["rows"]) == 3
    assert len(inference["guardrails"]["rows"]) == 5
    assert all(
        row.get("Reply transcript") and row.get("Rollout") for row in inference["routing"]["rows"]
    )
    harness = telemetry["harness"]
    assert {"kpis", "task", "actions", "language", "feedback", "report", "trajectory"} <= set(
        harness
    )
    assert len(harness["actions"]["rows"]) == 3
    assert len(harness["language"]["rows"]) == 3
    assert all(row.get("Raw action") for row in harness["actions"]["rows"])
    assert all(row.get("Raw rollout") for row in harness["language"]["rows"])
    assert all(row.get("Raw feedback") for row in harness["feedback"]["rows"])
    evaluation = telemetry["eval"]
    assert len(evaluation["acceptance"]["rows"]) == 4
    assert len(evaluation["summary"]["rows"]) == 4
    safety = telemetry["safety"]
    assert len(safety["gates"]["rows"]) == 4
    assert len(safety["policy"]["rows"]) == 5
    ops = telemetry["ops"]
    assert len(ops["feedback"]["rows"]) == 1
    assert len(ops["services"]["rows"]) == 5
    assert len(ops["alerts"]["rows"]) >= 5

    link = dashboard_link(out_dir)
    assert link.startswith("file://")
    assert link.endswith("/dashboard.html")


def _feedback_payload() -> dict:
    return {
        "feedback_id": "fb-test-hk-1",
        "category": "quality",
        "severity": "high",
        "stage": "inference",
        "scenario": "cockpit",
        "language": "code-switch",
        "gate": "ASR / dialogue",
        "trace_ref": "trace-1842",
        "summary": "Cantonese reply switched to Mandarin after highway noise",
        "details": "The policy mirrored the seed transcript language incorrectly after ASR dropped one word.",
        "expected": "Keep the requested Cantonese reply language.",
        "include_in_augmentation": True,
    }


def test_feedback_collector_validates_verifies_and_exports(tmp_path):
    store = tmp_path / "user-feedback.jsonl"
    record, created = append_feedback(store, _feedback_payload())
    assert created is True
    assert record["project"] == "hk-voice-agent"
    assert record["status"] == "submitted"
    assert record["augmentation_candidate"] is False

    duplicate, created_again = append_feedback(store, _feedback_payload())
    assert created_again is False
    assert duplicate["feedback_id"] == "fb-test-hk-1"

    updated = update_feedback_status(store, "fb-test-hk-1", "verified", "reproduced in sim")
    assert updated["status"] == "verified"
    assert updated["augmentation_candidate"] is True

    export_path = tmp_path / "augmentation.jsonl"
    exported = export_augmentation_candidates(store, export_path)
    assert [row["feedback_id"] for row in exported] == ["fb-test-hk-1"]
    assert export_path.read_text(encoding="utf-8").count("fb-test-hk-1") == 1
    summary = feedback_summary([updated])
    assert summary["total"] == 1
    assert summary["by_status"]["verified"] == 1
    assert summary["augmentation_candidates"] == 1

    with pytest.raises(FeedbackValidationError):
        append_feedback(store, {**_feedback_payload(), "stage": "unknown"})


def test_feedback_collector_http_contract(tmp_path):
    store = tmp_path / "http-feedback.jsonl"
    server = make_feedback_server(store, "127.0.0.1", 0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        request = urllib.request.Request(
            f"http://127.0.0.1:{port}/feedback",
            data=json.dumps(_feedback_payload()).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            body = json.loads(response.read().decode("utf-8"))
            assert response.status == 201
            assert body["created"] is True
            assert body["feedback_id"] == "fb-test-hk-1"
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=5) as response:
            assert json.loads(response.read().decode("utf-8"))["status"] == "ok"
        with urllib.request.urlopen(
            f"http://127.0.0.1:{port}/feedback/summary", timeout=5
        ) as response:
            summary = json.loads(response.read().decode("utf-8"))
            assert summary["total"] == 1
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_actual_telemetry_is_internally_consistent(tmp_path):
    profile = _profile(tmp_path)
    out_dir = pathlib.Path(profile["out_dir"])
    report = run_smoke(profile, with_model=False, out_dir=out_dir)
    telemetry = build_actual_dashboard_telemetry(out_dir)

    assert telemetry["meta"]["kind"] == "actual_local_smoke_run"
    assert telemetry["meta"]["smoke_dir"] == str(out_dir)
    data_kpis = {kpi["label_en"]: kpi["value"] for kpi in telemetry["data"]["kpis"]}
    assert data_kpis["Manifest segments"] == "9"
    assert data_kpis["Funnel kept clips"] == "3"
    assert len(telemetry["data"]["funnel"]["rows"]) == len(report["funnel_counters"])
    manifest = telemetry["data"]["manifest"]
    assert len(manifest["rows"]) == len(report["clips"]) * 3
    assert {row["lang"] for row in manifest["rows"]} == {"yue", "zh", "en"}
    routing = telemetry["inference"]["routing"]["rows"]
    assert [row["clip"] for row in routing] == ["smoke-yue", "smoke-zh", "smoke-en"]
    assert all(row["seed_lang"] == row["decided"] for row in routing)
    feedback = telemetry["ops"]["feedback"]["rows"]
    assert len(feedback) == 1
    assert feedback[0]["status"] == "verified"
    assert feedback[0]["augmentation_candidate"] in (True, "true", "True")
    assert telemetry["ops"]["alerts"]["rows"]


def test_project_site_uses_current_stage_numbering_and_plain_terms():
    docs = pathlib.Path("site/docs.html").read_text(encoding="utf-8")
    for label in (
        "1 / DATA",
        "2 / MODEL",
        "3 / TRAINING",
        "4 / INFERENCE",
        "5 / HARNESS",
        "6 / EVAL",
        "7 / SAFETY",
        "8 / OPS",
    ):
        assert label in docs
    assert "01 / " not in docs
    assert "production-grade factory" not in docs.lower()
    assert "first-class" not in docs.lower()
    assert "classic hack" not in docs.lower()
    assert 'href="index.html"' in docs
    dashboard = pathlib.Path("site/dashboard.html").read_text(encoding="utf-8")
    index = pathlib.Path("site/index.html").read_text(encoding="utf-8")
    assert index == dashboard
    assert "<title>🎙️ HK Voice Agent</title>" in dashboard
    assert 'name="viewport"' in dashboard
    assert dashboard.count("data-stage-tab=") == 13
    assert 'data-stage-tab="annotation"' in dashboard
    assert 'data-stage-tab="feedback"' in dashboard
    assert 'data-stage-tab="people"' in dashboard
    assert 'data-stage-tab="smoke"' not in dashboard
    assert 'data-stage-tab="docs"' in dashboard
    assert 'data-stage-tab="test"' in dashboard
    assert 'id="task-toggle"' in dashboard
    assert 'class="docs-frame"' not in index
    assert "<iframe" not in index
    assert 'class="docs-browser"' in index
    assert 'id="account-toggle"' in dashboard
    assert 'id="login-dialog"' in dashboard
    assert "data-dataset-browser" in dashboard
    assert 'id="feedback-form"' in dashboard


def test_dashboard_ux_enhancements(tmp_path):
    profile = _profile(tmp_path)
    out_dir = pathlib.Path(profile["out_dir"])
    run_smoke(profile, with_model=False, out_dir=out_dir)
    page = (out_dir / "dashboard.html").read_text(encoding="utf-8")

    assert 'class="header-meta"' not in page
    assert "data-dataset-search" in page
    assert "data-dataset-prev" in page and "data-dataset-next" in page
    assert "data-dataset-copy" in page
    assert 'class="hist-row"' in page and 'class="hist-fill"' in page
    assert "<pre>" in page
    assert 'class="ref-banner"' not in page
    assert "data-feedback-queue-panel" in page
    assert "data-feedback-retry" in page
    assert "data-feedback-clear-queue" in page
    assert "ensureSectionJump" in page
    assert "back-to-top" in page
    assert "ui-toast" in page
    assert "·" not in page
