"""Self-contained bilingual HTML dashboard for a local smoke run.

Reads `artifacts/smoke/` (`smoke-report.json`, `trajectory.json`, manifest and
counters, reply WAVs, ops feedback artifacts), the smoke profile and repository
configs, then writes `dashboard.html` plus `scale-telemetry.json` next to them.
Every lifecycle tab renders this local run's actual outputs directly, including
inline artifact/config previews instead of external "open" buttons. The DOCS
tab renders README.md and docs/*.md as grouped bilingual sub-documents matching
System Design plus the eight lifecycle stages.
"""

from __future__ import annotations

import json
import pathlib

from .dashboard_actuals import build_actual_dashboard_telemetry
from .dashboard_visual_components import (
    SCRIPT,
    STYLE,
    account_dialog,
    account_switcher,
    action_bar,
    bi,
    button,
    chart_grid,
    dashboard_config,
    dashboard_header,
    dataset_browser,
    docs_browser,
    esc,
    feedback_form,
    funnel_table,
    histogram_chart,
    kpi_grid,
    language_switcher,
    load_docs_sections,
    no_access_notice,
    personnel_management,
    render_table,
    section,
    signed_out_notice,
    stage_panel,
    stage_tabs,
    subsection,
    task_panel,
    task_switcher,
    theme_switcher,
)

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
REPO_URL = "https://github.com/jerrylitech/HKVoiceAgent"
DOC_GROUPS = [
    {
        "title_en": "System Design",
        "title_zh": "系统设计",
        "slugs": ["readme", "engineering-challenges"],
    },
    {
        "title_en": "1 / DATA",
        "title_zh": "1 / 数据",
        "slugs": ["data-spec", "dataset-budget"],
    },
    {
        "title_en": "2 / MODEL",
        "title_zh": "2 / 模型",
        "slugs": ["model-selection"],
    },
    {
        "title_en": "3 / TRAINING",
        "title_zh": "3 / 训练",
        "slugs": ["training-objectives", "reward-design"],
    },
    {
        "title_en": "4 / INFERENCE",
        "title_zh": "4 / 推理",
        "slugs": ["inference-serving", "distributed"],
    },
    {
        "title_en": "5 / HARNESS",
        "title_zh": "5 / HARNESS",
        "slugs": ["full-duplex", "harness-sandbox", "language-policy"],
    },
    {
        "title_en": "6 / EVAL",
        "title_zh": "6 / 评测",
        "slugs": ["eval-metrics"],
    },
    {
        "title_en": "7 / SAFETY",
        "title_zh": "7 / 安全",
        "slugs": ["safety-playbook"],
    },
    {
        "title_en": "8 / OPS",
        "title_zh": "8 / 运维",
        "slugs": ["ops-runbook", "smoke-test"],
    },
]

STAGE_NAMES = {
    "data": ("DATA", "数据"),
    "model": ("MODEL", "模型"),
    "training": ("TRAINING", "训练"),
    "inference": ("INFERENCE", "推理"),
    "harness": ("HARNESS", "HARNESS"),
    "eval": ("EVAL", "评测"),
    "safety": ("SAFETY", "安全"),
    "ops": ("OPS", "运维"),
    "annotation": ("ANNOTATION", "标注"),
    "feedback": ("FEEDBACK", "反馈"),
    "people": ("PEOPLE", "人员"),
    "docs": ("DOCS", "文档"),
}

STAGE_ORDER = (
    "data",
    "model",
    "training",
    "inference",
    "harness",
    "eval",
    "safety",
    "ops",
    "annotation",
    "feedback",
    "people",
    "docs",
)

TASK_STAGE_KEYS = (
    "data",
    "model",
    "training",
    "inference",
    "harness",
    "eval",
    "safety",
    "ops",
)

TASK_KEY = "20261226"
TASKS = [
    (TASK_KEY, "20261226 Test", "20261226 测试"),
]

STAGE_TEST_COMMANDS = {
    "data": ("data", "数据", "make smoke-deterministic"),
    "model": ("model", "模型", "make smoke"),
    "training": ("training", "训练", "make smoke-deterministic"),
    "inference": ("inference", "推理", "make smoke"),
    "harness": ("harness", "harness", "make smoke"),
    "eval": ("eval", "评测", "make smoke-deterministic"),
    "safety": ("safety", "安全", "make smoke-deterministic"),
    "ops": ("ops", "运维", "make smoke-deterministic"),
}


def dashboard_link(out_dir: pathlib.Path) -> str:
    """`file://` link to the dashboard page, printed to the terminal by the CLI."""
    return (out_dir / "dashboard.html").resolve().as_uri()


def _inline_file(
    rel: str,
    title_en: str,
    title_zh: str,
    base: pathlib.Path | None = None,
    max_chars: int = 12000,
) -> str:
    root = base if base is not None else REPO_ROOT
    path = root / rel
    if not path.exists():
        text = "Not present in this local run."
    else:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            text = "Unreadable file."
    if len(text) > max_chars:
        text = text[:max_chars] + f"\n... truncated ({len(text)} chars total)"
    label_en = title_en if title_en and title_en != rel else pathlib.PurePosixPath(rel).name
    label_zh = title_zh if title_zh and title_zh != rel else label_en
    source = f'<div class="file-source"><code>{esc(rel)}</code></div>'
    return subsection(label_en, label_zh, f"{source}<pre>{esc(text)}</pre>")


def _smoke_inline(
    tel: dict, rel: str, title_en: str | None = None, title_zh: str | None = None
) -> str:
    smoke = pathlib.Path(
        str(tel.get("meta", {}).get("smoke_dir") or (REPO_ROOT / "artifacts" / "smoke"))
    )
    label = title_en or pathlib.PurePosixPath(rel).name
    return _inline_file(rel, label, title_zh or label, base=smoke)


def _data_body(tel: dict) -> str:
    data = tel["data"]
    profile = chart_grid(
        [
            histogram_chart(
                chart["title_en"],
                chart["title_zh"],
                chart["bins"],
                chart["color"],
            )
            for chart in data.get("profile_charts", [])
        ]
    )
    counters_preview = json.dumps(
        {
            "release_version": data["counters"].get("release_version", ""),
            "hours": data["counters"].get("hours", 0),
            "stages": data["counters"].get("stages", {}),
        },
        ensure_ascii=False,
        indent=2,
    )
    return "\n".join(
        [
            section(
                "Corpus scale",
                "语料规模",
                kpi_grid(data["kpis"]) + render_table(data["subsets"]),
            ),
            section("Dataset distributions", "数据分布", profile),
            section(
                "Dataset browser",
                "样本浏览器",
                dataset_browser(data["dataset_browser"]),
            ),
            section(
                "Audio funnel",
                "音频漏斗",
                funnel_table(data["funnel"], "kept", "dropped"),
            ),
            section("Mixing and gates", "配比与门禁", render_table(data["mix"])),
            section("Manifest rows", "Manifest 行", render_table(data["manifest"])),
            section(
                "Data counters",
                "数据计数",
                f"<pre>{esc(counters_preview)}</pre>",
            ),
        ]
    )


def _annotation_body(tel: dict) -> str:
    return section(
        "Annotation queue",
        "标注队列",
        render_table(tel["data"]["annotation"]),
    )


def _model_body(tel: dict) -> str:
    model = tel["model"]
    root = pathlib.Path(str(tel.get("meta", {}).get("root") or REPO_ROOT))
    config_previews = "\n".join(
        _inline_file(
            str(row["config"]),
            str(row["config"]),
            str(row["config"]),
            base=root,
        )
        for row in model["configs"]["rows"]
    )
    return "\n".join(
        [
            section(
                "Models",
                "模型",
                kpi_grid(model["kpis"]) + render_table(model["models"]),
            ),
            section(
                "Profile and tier settings", "Profile 与档位配置", render_table(model["tiers"])
            ),
            section(
                "Training config files",
                "训练配置文件",
                render_table(model["configs"]) + config_previews,
            ),
            section(
                "Profile settings",
                "Profile 配置",
                _inline_file(
                    "data/smoke/smoke_profile.yaml",
                    "data/smoke/smoke_profile.yaml",
                    "data/smoke/smoke_profile.yaml",
                    base=root,
                ),
            ),
        ]
    )


def _kv_rows(rows: list[dict]) -> str:
    body = "\n".join(
        f"<tr>{bi('th', str(row.get('label_en', '')), str(row.get('label_zh', '')))}"
        f"<td><code>{esc(row.get('value', ''))}</code></td></tr>"
        for row in rows
    )
    return f'<div class="table-wrap"><table>{body}</table></div>' if body else ""


def _training_body(tel: dict) -> str:
    training = tel["training"]
    return "\n".join(
        [
            section("SFT", "SFT", render_table(training["sft"])),
            section("DPO", "DPO", render_table(training["dpo"])),
            section("GRPO", "GRPO", render_table(training["rl"])),
            section("OPD", "OPD", render_table(training["opd"])),
            section(
                "Training run",
                "训练运行",
                kpi_grid(training["kpis"]) + _kv_rows(training.get("rows", [])),
            ),
        ]
    )


def _audio_controls(routing: dict) -> str:
    rows = routing.get("rows", [])
    items = []
    for row in rows:
        clip = str(row.get("clip", ""))
        reply = str(row.get("reply_audio", ""))
        if not clip or not reply:
            continue
        audio_id = f"audio-{clip}"
        play = button("play / stop", "播放 / 停止", f'data-audio="{esc(audio_id)}"')
        items.append(
            f'<div class="audio-row"><code>{esc(clip)}</code> '
            f'<audio id="{esc(audio_id)}" controls preload="none" src="{esc(reply)}"></audio> '
            f"{play}</div>"
        )
    return "\n".join(items)


def _inference_body(tel: dict) -> str:
    inference = tel["inference"]
    routing = inference["routing"]
    return "\n".join(
        [
            section(
                "Inference overview",
                "推理概览",
                kpi_grid(inference["kpis"]),
            ),
            section("Stage timings", "阶段耗时", render_table(inference["timings"])),
            section(
                "Clip routing and replies",
                "音频路由与回复",
                render_table(routing) + _audio_controls(routing),
            ),
            section("Runtime guardrails", "运行护栏", render_table(inference["guardrails"])),
            section(
                "Report",
                "报告",
                _smoke_inline(tel, "smoke-report.json", "smoke-report.json", "smoke-report.json"),
            ),
        ]
    )


def _harness_body(tel: dict) -> str:
    harness = tel["harness"]
    trajectory_json = json.dumps(harness["trajectory"], ensure_ascii=False, indent=2)
    return "\n".join(
        [
            section(
                "Harness overview",
                "Harness 概览",
                kpi_grid(harness["kpis"]),
            ),
            section("Task outcome", "任务结果", render_table(harness["task"])),
            section("Episode actions", "Episode 动作", render_table(harness["actions"])),
            section("Language policy", "语言策略", render_table(harness["language"])),
            section("Tool feedback", "工具反馈", render_table(harness["feedback"])),
            section(
                "Trajectory JSON",
                "Trajectory JSON",
                f"<pre>{esc(trajectory_json)}</pre>",
            ),
        ]
    )


def _eval_body(tel: dict) -> str:
    evaluation = tel["eval"]
    return "\n".join(
        [
            section(
                "Eval summary",
                "评测摘要",
                kpi_grid(evaluation["kpis"]),
            ),
            section("Acceptance checks", "验收检查", render_table(evaluation["acceptance"])),
            section("Stage metrics", "阶段指标", render_table(evaluation["summary"])),
            section(
                "Report",
                "报告",
                _smoke_inline(tel, "smoke-report.json", "smoke-report.json", "smoke-report.json"),
            ),
        ]
    )


def _safety_body(tel: dict) -> str:
    safety = tel["safety"]
    counters_json = json.dumps(
        {
            "release_version": "smoke",
            "license": next(
                (row for row in safety["gates"]["rows"] if row["gate"] == "license"),
                {},
            ),
        },
        ensure_ascii=False,
        indent=2,
    )
    return "\n".join(
        [
            section(
                "Safety gates",
                "安全门禁",
                kpi_grid(safety["kpis"]),
            ),
            section("Gate results", "门禁结果", render_table(safety["gates"])),
            section("Policy and boundary", "策略与边界", render_table(safety["policy"])),
            section(
                "License gate evidence",
                "许可门禁证据",
                f"<pre>{esc(counters_json)}</pre>",
            ),
        ]
    )


def _ops_body(tel: dict) -> str:
    ops = tel["ops"]
    return "\n".join(
        [
            section(
                "Ops overview",
                "运维概览",
                kpi_grid(ops["kpis"]),
            ),
            section("Stage timings", "阶段耗时", render_table(ops["timings"])),
            section("Feedback dashboard", "反馈看板", render_table(ops["feedback"])),
            section("Configured scrape jobs", "已配置抓取任务", render_table(ops["services"])),
            section("Configured alerts", "已配置告警", render_table(ops["alerts"])),
            section(
                "Ops artifacts and configs",
                "运维产物与配置",
                "\n".join(
                    [
                        _smoke_inline(
                            tel,
                            "smoke-report.json",
                            "smoke-report.json",
                            "smoke-report.json",
                        ),
                        _inline_file(
                            "hkvoiceagent/telemetry/prometheus.yml",
                            "prometheus.yml",
                            "prometheus.yml",
                            base=pathlib.Path(str(tel.get("meta", {}).get("root") or REPO_ROOT)),
                        ),
                        _inline_file(
                            "hkvoiceagent/telemetry/alerts.yml",
                            "alerts.yml",
                            "alerts.yml",
                            base=pathlib.Path(str(tel.get("meta", {}).get("root") or REPO_ROOT)),
                        ),
                        _smoke_inline(
                            tel,
                            "stage_runs/ops/user-feedback.jsonl",
                            "user-feedback.jsonl",
                            "user-feedback.jsonl",
                        ),
                    ]
                ),
            ),
            action_bar(
                [
                    button(
                        "copy deterministic command",
                        "复制确定性档命令",
                        'data-copy="make smoke-deterministic"',
                    ),
                    button(
                        "copy model-tier command",
                        "复制模型档命令",
                        'data-copy="make smoke"',
                    ),
                    button(
                        "copy metrics scrape command",
                        "复制指标抓取命令",
                        'data-copy="curl -fsS http://127.0.0.1:8889/metrics | head -n 40"',
                    ),
                ]
            ),
        ]
    )


def _feedback_body() -> str:
    feedback_extra = (
        '<div class="feedback-field">'
        f'<label for="fb-scenario">{bi("span", "Scenario (optional)", "场景（可选）")}</label>'
        '<input id="fb-scenario" name="scenario" maxlength="160" '
        'data-en-placeholder="daily / office / cockpit" data-zh-placeholder="daily / office / cockpit"></div>'
        '<div class="feedback-field">'
        f'<label for="fb-language">{bi("span", "Language (optional)", "语种（可选）")}</label>'
        '<input id="fb-language" name="language" maxlength="32" '
        'data-en-placeholder="yue / zh / en / code-switch" data-zh-placeholder="yue / zh / en / code-switch"></div>'
        '<div class="feedback-field">'
        f'<label for="fb-gate">{bi("span", "Gate (optional)", "门禁（可选）")}</label>'
        '<input id="fb-gate" name="gate" maxlength="160" '
        'data-en-placeholder="ASR / TTS / dialogue / safety" data-zh-placeholder="ASR / TTS / 对话 / 安全"></div>'
        '<div class="feedback-field">'
        f'<label for="fb-trace">{bi("span", "Trace reference (optional)", "trace 引用（可选）")}</label>'
        '<input id="fb-trace" name="trace_ref" maxlength="240" '
        'data-en-placeholder="trace-1842" data-zh-placeholder="trace-1842"></div>'
    )
    note_en = (
        "Submissions are POSTed to the local collector, retried from browser storage "
        "when offline, and reviewed by an engineer before export as augmentation "
        "candidates. Audio and credentials are never requested."
    )
    note_zh = (
        "提交内容通过 POST 发送至本地采集服务，离线时保存在浏览器存储中重试，"
        "经工程师核验后再导出为增强候选。表单不收集音频与凭据。"
    )
    return "\n".join(
        [
            section(
                "Feedback submission",
                "反馈提交",
                feedback_form(
                    "http://127.0.0.1:8788/feedback",
                    extra_fields=feedback_extra,
                    queue_key="hk-feedback-queue",
                ),
                note_en,
                note_zh,
            ),
            action_bar(
                [
                    button(
                        "copy feedback collector command",
                        "复制反馈采集命令",
                        'data-copy="python -m hkvoiceagent.harness.user_feedback_collector serve --store artifacts/smoke/user-feedback.jsonl --port 8788"',
                    ),
                    button(
                        "copy feedback export command",
                        "复制反馈导出命令",
                        'data-copy="python -m hkvoiceagent.harness.user_feedback_collector export --store artifacts/smoke/user-feedback.jsonl --out artifacts/smoke/feedback-augmentation.jsonl"',
                    ),
                ]
            ),
        ]
    )


def _people_body() -> str:
    return personnel_management(STAGE_NAMES)


def _smoke_run_button(stage_en: str, stage_zh: str, command: str) -> str:
    return action_bar(
        [
            button(
                f"run {stage_en} test",
                f"运行{stage_zh}测试",
                f'data-copy="{esc(command)}"',
            )
        ]
    )


def _docs_body(root: pathlib.Path = REPO_ROOT) -> str:
    sections = load_docs_sections(root, DOC_GROUPS, REPO_URL)
    return section(
        "Project documentation",
        "项目文档",
        docs_browser(DOC_GROUPS, sections, REPO_URL),
        "README.md and docs/*.md, grouped by System Design and the eight lifecycle stages.",
        "README.md 与 docs/*.md，按系统设计与八个生命周期阶段分组。",
    )


def render_smoke_dashboard(
    report: dict,
    trajectory: dict,
    telemetry: dict | None = None,
    docs_root: pathlib.Path | None = None,
) -> str:
    tel = telemetry if telemetry is not None else build_actual_dashboard_telemetry()
    bodies = {
        "data": _data_body(tel),
        "model": _model_body(tel),
        "training": _training_body(tel),
        "inference": _inference_body(tel),
        "harness": _harness_body(tel),
        "eval": _eval_body(tel),
        "safety": _safety_body(tel),
        "ops": _ops_body(tel),
        "annotation": _annotation_body(tel),
        "feedback": _feedback_body(),
        "people": _people_body(),
        "docs": _docs_body(docs_root or REPO_ROOT),
    }
    sections = []
    for key in STAGE_ORDER:
        body = bodies[key]
        command = STAGE_TEST_COMMANDS.get(key)
        if command:
            stage_en, stage_zh, copy_command = command
            body = task_panel(
                TASK_KEY,
                body + "\n" + _smoke_run_button(stage_en, stage_zh, copy_command),
                active=True,
            )
        sections.append(stage_panel(key, body, active=key == STAGE_ORDER[0]))
    header = dashboard_header(
        "🎙️ HK Voice Agent",
        "🎙️ HK Voice Agent",
        theme_switcher()
        + language_switcher()
        + task_switcher(TASKS)
        + account_switcher(),
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>HK Voice Agent</title>
<style>{STYLE}</style>
</head>
<body>
{header}
{signed_out_notice()}
{no_access_notice()}
{stage_tabs(STAGE_ORDER, STAGE_NAMES)}
{chr(10).join(sections)}
{account_dialog()}
{dashboard_config("hk-dashboard-session")}
<script>{SCRIPT}</script>
</body>
</html>
"""


def write_smoke_dashboard(out_dir: pathlib.Path) -> pathlib.Path:
    """Write `dashboard.html` and `scale-telemetry.json`; return dashboard path."""
    report = json.loads((out_dir / "smoke-report.json").read_text(encoding="utf-8"))
    trajectory = json.loads((out_dir / "trajectory.json").read_text(encoding="utf-8"))
    telemetry = build_actual_dashboard_telemetry(out_dir, REPO_ROOT)
    out_path = out_dir / "dashboard.html"
    out_path.write_text(
        render_smoke_dashboard(report, trajectory, telemetry=telemetry, docs_root=REPO_ROOT),
        encoding="utf-8",
    )
    (out_dir / "scale-telemetry.json").write_text(
        json.dumps(telemetry, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return out_path


def write_site_dashboard(
    site_dir: pathlib.Path | None = None,
    smoke_dir: pathlib.Path | None = None,
) -> pathlib.Path:
    """Publish the dashboard as the project homepage while preserving the old page as docs.html."""
    root = pathlib.Path(__file__).resolve().parents[2]
    site = pathlib.Path(site_dir) if site_dir is not None else root / "site"
    smoke = pathlib.Path(smoke_dir) if smoke_dir is not None else root / "artifacts" / "smoke"
    site.mkdir(parents=True, exist_ok=True)
    index_path = site / "index.html"
    docs_path = site / "docs.html"
    if not docs_path.exists() and index_path.exists():
        docs_path.write_text(index_path.read_text(encoding="utf-8"), encoding="utf-8")
    report = json.loads((smoke / "smoke-report.json").read_text(encoding="utf-8"))
    trajectory = json.loads((smoke / "trajectory.json").read_text(encoding="utf-8"))
    telemetry = build_actual_dashboard_telemetry(smoke, root)
    html = render_smoke_dashboard(
        report,
        trajectory,
        telemetry=telemetry,
        docs_root=root,
    )
    (site / "dashboard.html").write_text(html, encoding="utf-8")
    index_path.write_text(html, encoding="utf-8")
    return index_path
