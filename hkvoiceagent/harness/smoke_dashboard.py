"""Self-contained bilingual HTML dashboard for a local smoke run.

Reads `artifacts/smoke/` (`smoke-report.json`, `trajectory.json`, reply WAVs)
and writes `dashboard.html` plus `scale-telemetry.json` next to them. The page
follows the eight-stage lifecycle layout (data / model / training / inference
/ harness / eval / safety / ops) plus ANNOTATION, FEEDBACK, PEOPLE and SMOKE
tabs. It switches between English and Chinese through a globe language menu,
signs demo users in and out through an account menu, manages roles in the PEOPLE
tab, and carries action buttons to copy rerun commands, play reply audio, open
artifact files, and show / hide trajectory JSON. Each lifecycle stage renders
the deterministic reference-scale telemetry snapshot.
"""

from __future__ import annotations

import json
import pathlib

from .dashboard_telemetry import build_dashboard_telemetry
from .dashboard_visual_components import (
    SCRIPT,
    STYLE,
    account_dialog,
    account_switcher,
    action_bar,
    annotation_platform,
    badge,
    bi,
    button,
    chart_grid,
    dashboard_config,
    dataset_browser,
    doc_link,
    esc,
    feedback_form,
    funnel_table,
    histogram_chart,
    kpi_grid,
    kv_table,
    language_switcher,
    line_chart,
    link,
    no_access_notice,
    personnel_management,
    render_table,
    scalar_grid,
    section,
    signed_out_notice,
    stage_panel,
    stage_tabs,
    subsection,
    theme_switcher,
)

ACCEPTANCE_LABELS = {
    "funnel_kept_every_clip": ("funnel kept every clip", "漏斗保留全部 clip"),
    "policy_mirrors_seed_language": (
        "reply policy mirrors seed language",
        "回答语言策略镜像种子语言",
    ),
    "asr_stage_ran": ("ASR stage ran", "ASR 阶段已执行"),
    "funnel_stage_ran": ("funnel VAD stage ran on every clip", "漏斗 VAD 阶段覆盖全部 clip"),
    "policy_decided_every_turn": (
        "reply-language policy decided every turn",
        "回答语言策略对每个轮次给出决策",
    ),
    "trajectory_written": ("trajectory JSON written", "轨迹 JSON 已写出"),
    "reply_audio_written": ("reply audio written", "回复音频已写出"),
}

STAGE_NAMES = {
    "data": ("DATA", "数据"),
    "annotation": ("ANNOTATION", "标注"),
    "model": ("MODEL", "模型"),
    "training": ("TRAINING", "训练"),
    "inference": ("INFERENCE", "推理"),
    "harness": ("HARNESS", "HARNESS"),
    "eval": ("EVAL", "评测"),
    "safety": ("SAFETY", "安全"),
    "ops": ("OPS", "运维"),
    "feedback": ("FEEDBACK", "反馈"),
    "people": ("PEOPLE", "人员"),
    "smoke": ("SMOKE", "SMOKE"),
}

STAGE_ORDER = (
    "data",
    "annotation",
    "model",
    "training",
    "inference",
    "harness",
    "eval",
    "safety",
    "ops",
    "feedback",
    "people",
    "smoke",
)

MODEL_LABELS = {
    "vad": ("VAD", "VAD"),
    "asr": ("ASR", "ASR"),
    "tts": ("TTS", "TTS"),
}

FUNNEL_STAGE_LABELS = {
    "validate": ("validate", "校验"),
    "license": ("license", "许可"),
    "decode": ("decode", "解码"),
    "vad": ("VAD", "VAD"),
    "align": ("align", "对齐"),
    "langid": ("language id", "语种识别"),
    "dedup": ("dedup", "去重"),
    "snr": ("SNR / QC", "信噪比 / 质检"),
}


def dashboard_link(out_dir: pathlib.Path) -> str:
    """`file://` link to the dashboard page, printed to the terminal by the CLI."""
    return (out_dir / "dashboard.html").resolve().as_uri()


def _bi_cell(en: str, zh: str) -> str:
    return bi("span", en, zh)


def _bar(value: float, peak: float) -> str:
    width = 0.0 if peak <= 0 else 200.0 * value / peak
    return f"<span class='bar' style='width:{width:.1f}px'></span>"


def _turn_text(decision: dict) -> str:
    segments = decision.get("turn", {}).get("segments", [])
    return " / ".join(f"{seg.get('lang', '')}: {seg.get('text', '')}" for seg in segments)


def _decision_row(decision: dict) -> str:
    plan = ", ".join(str(item) for item in decision.get("reply_plan", []))
    return (
        f"<tr><td>{esc(_turn_text(decision))}</td>"
        f"<td>{esc(decision.get('decided', ''))}</td>"
        f"<td>{esc(decision.get('replied', ''))}</td>"
        f"<td>{esc(plan)}</td></tr>"
    )


def _clip_row(clip: dict) -> str:
    clip_id = esc(clip.get("id", ""))
    play = button("play / stop", "播放 / 停止", f'data-audio="audio-{clip_id}"')
    return (
        f"<tr><td>{clip_id}</td>"
        f"<td>{esc(clip.get('lang', ''))}</td>"
        f"<td>{esc(clip.get('decided', ''))}</td>"
        f"<td><audio id='audio-{clip_id}' controls preload='none' "
        f"src='reply-{clip_id}.wav'></audio> {play}</td></tr>"
    )


def _data_body(tel: dict) -> str:
    data = tel["data"]
    subsets = render_table(data["subsets"])
    funnel = funnel_table(data["funnel"], "kept_clips", "dropped")
    mix = render_table(data["mix_rows"])
    profile = chart_grid(
        [
            histogram_chart(
                chart["title_en"],
                chart["title_zh"],
                chart["bins"],
                chart["color"],
            )
            for chart in data["profile_charts"]
        ]
    )
    browser = dataset_browser(data["dataset_browser"])
    return "\n".join(
        [
            section(
                "Corpus scale",
                "语料规模",
                kpi_grid(data["kpis"]) + subsets,
            ),
            section(
                "Dataset profile and distributions",
                "数据分布",
                profile,
            ),
            section(
                "Dataset sample browser",
                "样本浏览器",
                browser,
            ),
            section(
                "Audio funnel",
                "音频漏斗",
                funnel,
            ),
            section(
                "Mixing & gates",
                "配比与门禁",
                mix,
            ),
            action_bar(
                [
                    link("open manifest", "打开 manifest", "manifest-smoke.jsonl"),
                    link("open smoke counters", "打开 smoke counters", "counters-smoke.json"),
                    link(
                        "open reference telemetry",
                        "打开参考遥测",
                        "scale-telemetry.json",
                    ),
                    doc_link("open dataset budget doc", "打开数据预算文档", "dataset-budget"),
                ]
            ),
        ]
    )


def _annotation_body(tel: dict) -> str:
    annotation = tel["data"]["annotation_platform"]
    return section(
        "Data annotation platform",
        "数据标注平台",
        annotation_platform(annotation),
        annotation["note_en"],
        annotation["note_zh"],
    )


def _model_body(tel: dict) -> str:
    model = tel["model"]
    models = render_table(model["models"])
    tiers = render_table(model["tiers"])
    evidence = render_table(model["evidence_rows"])
    checkpoints = render_table(model["checkpoint_rows"])
    management = render_table(model["model_management"])
    return "\n".join(
        [
            section(
                "Models",
                "模型列表",
                kpi_grid(model["kpis"]) + models,
            ),
            section(
                "Serving tiers",
                "服务分层",
                tiers,
            ),
            section(
                "Tier evidence",
                "分层证据",
                evidence,
            ),
            section(
                "Checkpoint registry",
                "检查点管理",
                checkpoints,
            ),
            section(
                "Model management",
                "模型管理",
                management,
            ),
            action_bar(
                [
                    link("open profile", "打开 profile", "../../data/smoke/smoke_profile.yaml"),
                    button("copy model-tier command", "复制模型档命令", 'data-copy="make smoke"'),
                    doc_link("open model selection doc", "打开模型选型文档", "model-selection"),
                    doc_link("open inference serving doc", "打开推理服务文档", "inference-serving"),
                ]
            ),
        ]
    )


def _training_body(tel: dict) -> str:
    training = tel["training"]
    groups = []
    for group in training["scalar_groups"]:
        groups.append(
            section(
                group["title_en"],
                group["title_zh"],
                scalar_grid(group["scalars"]),
            )
        )
    checkpoints = render_table(training["checkpoints"])
    return "\n".join(
        [
            section(
                "Training overview",
                "训练概览",
                kpi_grid(training["kpis"]),
            ),
            section(
                "Run config",
                "训练配置",
                kv_table(training["run_rows"], ("Value", "数值")),
            ),
            *groups,
            section(
                "Reward diagnostics",
                "奖励诊断",
                render_table(training["diagnostic_rows"]),
            ),
            section(
                "Checkpoints",
                "检查点演进",
                checkpoints,
            ),
            action_bar(
                [
                    button(
                        "copy tensorboard command",
                        "复制 TensorBoard 命令",
                        'data-copy="tensorboard --logdir artifacts/train --port 6006"',
                    ),
                    doc_link("open training doc", "打开训练文档", "training-objectives"),
                    doc_link("open distributed doc", "打开分布式文档", "distributed"),
                ]
            ),
        ]
    )


def _inference_body(tel: dict) -> str:
    inference = tel["inference"]
    charts = (
        '<div class="chart-grid">\n'
        + "\n".join(
            line_chart(
                item["title_en"],
                item["title_zh"],
                item["series"],
                unit=str(item.get("unit", "")),
            )
            for item in inference["charts"]
        )
        + "\n</div>"
    )
    histograms = (
        '<div class="chart-grid">\n'
        + "\n".join(
            histogram_chart(
                item["title_en"],
                item["title_zh"],
                item["bins"],
                str(item.get("color", "#0969da")),
            )
            for item in inference["histograms"]
        )
        + "\n</div>"
    )
    routing = render_table(inference["routing_rows"])
    return "\n".join(
        [
            section(
                "Serving overview",
                "推理概览",
                kpi_grid(inference["kpis"]),
            ),
            section(
                "Latency percentiles",
                "延迟分位",
                render_table(inference["latency_rows"]),
            ),
            section(
                "Latency distributions",
                "延迟分布",
                histograms,
            ),
            section(
                "24h trends",
                "24 小时趋势",
                charts,
            ),
            section(
                "Tier routing",
                "服务路由",
                routing,
            ),
            section(
                "Serving guardrails",
                "服务护栏",
                render_table(inference["diagnostic_rows"]),
            ),
            action_bar(
                [
                    doc_link(
                        "open inference serving doc",
                        "打开推理服务文档",
                        "inference-serving",
                    ),
                    doc_link("open full duplex doc", "打开全双工文档", "full-duplex"),
                    link(
                        "open reference telemetry",
                        "打开参考遥测",
                        "scale-telemetry.json",
                    ),
                ]
            ),
        ]
    )


def _harness_body(tel: dict) -> str:
    harness = tel["harness"]
    memory = harness["memory"]
    tool_calls = harness["tool_calls"]
    mcp = harness["mcp"]
    skills = harness["skills"]
    scenarios = render_table(harness["scenario_rows"])
    duplex = kv_table(harness["duplex_rows"], ("Value", "数值"))
    language = render_table(harness["language_rows"])
    static_memory = subsection(
        "Static memory",
        "静态记忆",
        kpi_grid(memory["knowledge_base"]["kpis"])
        + render_table(memory["knowledge_base"]["spec_rows"])
        + render_table(memory["knowledge_base"]["checklist_rows"]),
    )
    dynamic_memory = subsection(
        "Dynamic memory",
        "动态记忆",
        kpi_grid(memory["kpis"]) + render_table(memory["layer_rows"]),
    )
    return "\n".join(
        [
            section(
                "Orchestration",
                "编排",
                kpi_grid(harness["kpis"]) + scenarios,
            ),
            section("Duplex & endpointing", "全双工与判停", duplex),
            section("Language policy", "语言策略", language),
            section(
                "Tools",
                "工具",
                kpi_grid(tool_calls["kpis"]) + render_table(tool_calls["contract_rows"]),
            ),
            section("Memory", "记忆", static_memory + dynamic_memory),
            section(
                "MCP",
                "MCP",
                kpi_grid(mcp["kpis"])
                + render_table(mcp["servers"])
                + render_table(mcp["policy_rows"]),
            ),
            section(
                "Skill",
                "Skill",
                kpi_grid(skills["kpis"]) + render_table(skills["skill_rows"]),
                skills["note_en"],
                skills["note_zh"],
            ),
            action_bar(
                [
                    doc_link("open full duplex doc", "打开全双工文档", "full-duplex"),
                    doc_link("open trajectory schema doc", "打开轨迹文档", "trajectory-schema"),
                ]
            ),
        ]
    )


def _eval_body(tel: dict) -> str:
    evaluation = tel["eval"]
    recognition = render_table(evaluation["recognition_rows"])
    vad = render_table(evaluation["vad_rows"])
    synthesis = render_table(evaluation["synthesis_rows"])
    interaction = render_table(evaluation["interaction_rows"])
    human = render_table(evaluation["human_rows"])
    charts = (
        '<div class="chart-grid">\n'
        + "\n".join(
            line_chart(
                item["title_en"],
                item["title_zh"],
                item["series"],
                unit=str(item.get("unit", "")),
            )
            for item in evaluation["charts"]
        )
        + "\n</div>"
    )
    return "\n".join(
        [
            section(
                "Eval summary",
                "评测摘要",
                kpi_grid(evaluation["kpis"]) + charts,
            ),
            section("Speech recognition", "语音识别", recognition),
            section("VAD & endpointing", "VAD 与判停", vad),
            section("Speech synthesis", "语音合成", synthesis),
            section("Task & interaction", "任务与交互", interaction),
            section("Human rubric & DPO", "人工评分与 DPO", human),
            section(
                "Automated failure analysis",
                "自动失败分析",
                kpi_grid(evaluation["failure_kpis"]) + render_table(evaluation["failure_rows"]),
            ),
            section(
                "Failure detector quality",
                "失败检测器质量",
                render_table(evaluation["detector_rows"]),
            ),
            section(
                "Eval discipline",
                "评测规范",
                render_table(evaluation["discipline_rows"]),
            ),
            action_bar(
                [
                    doc_link("open eval metrics doc", "打开评测指标文档", "eval-metrics"),
                    link("open smoke report", "打开 smoke report", "smoke-report.json"),
                ]
            ),
        ]
    )


def _safety_body(tel: dict) -> str:
    safety = tel["safety"]
    gates = render_table(safety["gates"])
    redteam = render_table(safety["redteam_rows"])
    notes = kv_table(safety["notes"], ("Policy", "策略"))
    return "\n".join(
        [
            section(
                "Safety gates",
                "安全门禁",
                kpi_grid(safety["kpis"]) + gates,
            ),
            section("Red-team suite", "红队套件", redteam),
            section("Policy & boundary", "策略与边界", notes),
            action_bar(
                [
                    doc_link("open safety playbook", "打开安全手册", "safety-playbook"),
                    link("open smoke counters", "打开 smoke counters", "counters-smoke.json"),
                ]
            ),
        ]
    )


def _ops_body(tel: dict) -> str:
    ops = tel["ops"]
    slos = render_table(ops["slos"])
    alerts = render_table(ops["alerts"])
    services = render_table(ops["services"])
    resources = render_table(ops["resources"])
    slices = render_table(ops["slice_rows"])
    kanban = render_table(ops["kanban_rows"])
    charts = (
        '<div class="chart-grid">\n'
        + "\n".join(
            line_chart(
                item["title_en"],
                item["title_zh"],
                item["series"],
                unit=str(item.get("unit", "")),
            )
            for item in ops["charts"]
        )
        + "\n</div>"
    )
    retention = render_table(ops["retention"])
    rollback = kv_table(ops["rollback"], ("State", "状态"))
    feedback = render_table(ops["feedback_rows"])
    return "\n".join(
        [
            section(
                "SLOs",
                "SLO 指标",
                kpi_grid(ops["kpis"]) + slos,
            ),
            section("Alerts", "告警状态", alerts),
            section("Service health", "服务健康", services),
            section(
                "Cluster placement and Docker/Kubernetes allocation",
                "集群与容器分配",
                render_table(ops["cluster_rows"]),
            ),
            section("Resource utilization", "资源利用率", resources),
            section(
                "Slice tails",
                "分片尾部指标",
                slices,
            ),
            section("24h ops trends", "24 小时趋势", charts),
            section(
                "Bad-case kanban",
                "坏例看板",
                kanban,
            ),
            section("Feedback dashboard", "反馈看板", feedback),
            section("Retention & rollback", "保留与回滚", retention + rollback),
            action_bar(
                [
                    link("open smoke report", "打开 smoke report", "smoke-report.json"),
                    link(
                        "open reference telemetry",
                        "打开参考遥测",
                        "scale-telemetry.json",
                    ),
                    link(
                        "open Prometheus config",
                        "打开 Prometheus 配置",
                        "../../hkvoiceagent/telemetry/prometheus.yml",
                    ),
                    link(
                        "open alert rules",
                        "打开告警规则",
                        "../../hkvoiceagent/telemetry/alerts.yml",
                    ),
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
                    doc_link("open ops runbook", "打开运维手册", "ops-runbook"),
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
        "Dashboard submissions POST to the local collector automatically, retry from "
        "browser storage when offline, and are verified or rejected by an engineer "
        "before export as augmentation candidates. Audio and credentials are never "
        "requested."
    )
    note_zh = (
        "看板提交会自动 POST 到本地采集服务，离线时保存在浏览器存储中重试，经工程师核验或拒绝后再导出为数据增强候选。"
        "表单不收集音频与凭据。"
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
                f"run {stage_en} smoke",
                f"运行{stage_zh} smoke",
                f'data-copy="{esc(command)}"',
            )
        ]
    )


def _smoke_body(report: dict, trajectory: dict) -> str:
    tier = str(report.get("tier", ""))
    models: dict[str, str] = report.get("models", {})
    stage_ms: dict[str, float] = report.get("stage_ms", {})
    profile = str(report.get("profile", ""))
    wall_s = report.get("wall_s", "?")
    clips = report.get("clips", [])
    counters: dict[str, dict] = report.get("funnel_counters", {})
    funnel_rows = []
    for stage, entry in counters.items():
        stage_en, stage_zh = FUNNEL_STAGE_LABELS.get(stage, (stage, stage))
        funnel_rows.append(
            {
                "stage_en": stage_en,
                "stage_zh": stage_zh,
                "kept": f"{int(entry.get('kept', 0)):,}",
                "dropped": f"{int(entry.get('dropped', 0)):,}",
            }
        )
    smoke_funnel = funnel_table(
        {
            "columns": [
                {"key": "stage", "label_en": "stage", "label_zh": "阶段", "format": "bilingual"},
                {"key": "kept", "label_en": "kept", "label_zh": "保留"},
                {"key": "dropped", "label_en": "dropped", "label_zh": "丢弃"},
            ],
            "rows": funnel_rows,
        },
        "kept",
        "dropped",
    )
    smoke_models = "\n".join(
        f"<tr><td>{_bi_cell(*MODEL_LABELS.get(component, (str(component), str(component))))}</td>"
        f"<td><code>{esc(value)}</code></td></tr>"
        for component, value in models.items()
    )
    infer_timings = "\n".join(
        f"<tr><td>{esc(name)}</td><td>{float(stage_ms[name]):g} ms</td></tr>"
        for name in ("asr", "tts")
        if name in stage_ms
    )
    clip_rows = "\n".join(_clip_row(clip) for clip in clips)
    decision_rows = "\n".join(
        _decision_row(decision) for decision in trajectory.get("language_decisions", [])
    )
    outcome = trajectory.get("outcome", {})
    trajectory_json = json.dumps(trajectory, ensure_ascii=False, indent=2)
    acceptance_rows = "\n".join(
        f"<tr><td>{bi('span', *ACCEPTANCE_LABELS.get(name, (str(name), str(name))))}</td>"
        f"<td>{badge(bool(passed))}</td></tr>"
        for name, passed in report.get("acceptance", {}).items()
    )
    license_entry = counters.get("license", {})
    peak_stage = max(stage_ms.values(), default=0.0)
    stage_rows = "\n".join(
        f'<tr><td>{esc(name)}</td><td class="num">{_bar(float(ms), peak_stage)} {float(ms):g} ms</td></tr>'
        for name, ms in stage_ms.items()
    )

    stage_smokes = report.get("stage_smokes", {})
    model_smoke = stage_smokes.get("model", {})
    smoke_model_table = f"""<table>
<tr>{bi("th", "component", "组件")}{bi("th", "adapter / model", "适配器 / 模型")}</tr>
<tr><td>{bi("span", "tier", "档位")}</td><td><code>{esc(tier)}</code></td></tr>
{smoke_models}
<tr><td>{bi("span", "config check", "配置校验")}</td><td><code>{esc(model_smoke.get("summary", "-"))}</code></td></tr>
</table>"""
    train_smoke = stage_smokes.get("training", {})
    smoke_training = f"""<table>
<tr>{bi("th", "mode", "模式")}<td><code>{esc(train_smoke.get("mode", "-"))}</code></td></tr>
<tr>{bi("th", "SFT rows", "SFT 样本数")}<td>{esc(train_smoke.get("sft_rows", "-"))}</td></tr>
<tr>{bi("th", "outcome reward", "结果奖励")}<td>{esc(train_smoke.get("outcome_reward", "-"))}</td></tr>
<tr>{bi("th", "gate", "门")}<td><code>{esc(train_smoke.get("gate", "-"))}</code></td></tr>
<tr>{bi("th", "status", "状态")}<td>{badge(bool(train_smoke.get("ok")))}</td></tr>
</table>"""
    smoke_timings = f"""<table>
<tr>{bi("th", "stage", "阶段")}{bi("th", "ms", "毫秒")}</tr>
{infer_timings}
</table>
<table>
<tr>{bi("th", "clip", "音频")}{bi("th", "seed lang", "种子语言")}{bi("th", "decided", "决策语言")}{bi("th", "reply audio", "回复音频")}</tr>
{clip_rows}
</table>"""
    smoke_harness = f"""<table>
<tr>{bi("th", "user turn", "用户轮次")}{bi("th", "decided", "决策")}{bi("th", "replied", "回复")}{bi("th", "reply plan", "回复计划")}</tr>
{decision_rows}
<tr><td>{bi("span", "outcome success", "结果成功")}</td><td colspan="3">{badge(bool(outcome.get("success")))}</td></tr>
<tr><td>{bi("span", "tasks completed", "完成任务数")}</td><td colspan="3">{esc(outcome.get("tasks_completed", ""))}</td></tr>
</table>
<div class="actions">
{link("open trajectory", "打开 trajectory", "trajectory.json")}
{button("show / hide trajectory JSON", "展开 / 收起 trajectory JSON", 'data-toggle="trajectory-json"')}
</div>
<pre id="trajectory-json" hidden>{esc(trajectory_json)}</pre>"""
    eval_smoke = stage_smokes.get("eval", {})
    smoke_acceptance = f"""<table>
<tr>{bi("th", "check", "检查项")}{bi("th", "result", "结果")}</tr>
{acceptance_rows}
</table>
<table>
<tr>{bi("th", "suites", "评测套件")}<td>{esc(eval_smoke.get("suites", "-"))}</td></tr>
<tr>{bi("th", "mean CER", "平均 CER")}<td>{esc(eval_smoke.get("mean_cer", "-"))}</td></tr>
<tr>{bi("th", "eval gate", "评测门禁")}<td><code>{esc(eval_smoke.get("gate", "-"))}</code></td></tr>
</table>"""
    safety_smoke = stage_smokes.get("safety", {})
    smoke_safety = f"""<table>
<tr>{bi("th", "license kept", "授权保留")}<td>{esc(safety_smoke.get("license_kept", int(license_entry.get("kept", 0))))}</td></tr>
<tr>{bi("th", "license dropped", "授权丢弃")}<td>{esc(safety_smoke.get("license_dropped", int(license_entry.get("dropped", 0))))}</td></tr>
<tr>{bi("th", "status", "状态")}<td>{badge(bool(safety_smoke.get("ok", True)))}</td></tr>
</table>"""
    ops_smoke = stage_smokes.get("ops", {})
    smoke_ops = f"""<table>
<tr>{bi("th", "stage", "阶段")}{bi("th", "ms", "毫秒", 'class="num"')}</tr>
{stage_rows}
<tr>{bi("th", "feedback verified", "已核验反馈")}<td>{esc(ops_smoke.get("feedback_verified", "-"))}</td></tr>
<tr>{bi("th", "aug exported", "导出增强数")}<td>{esc(ops_smoke.get("aug_exported", "-"))}</td></tr>
<tr>{bi("th", "total wall", "总墙钟")}<td>{esc(wall_s)} s</td></tr>
<tr>{bi("th", "profile", "profile")}<td><code>{esc(profile)}</code></td></tr>
</table>"""
    return "\n".join(
        [
            section(
                "Data funnel",
                "数据漏斗",
                smoke_funnel + _smoke_run_button("data", "数据", "make smoke-deterministic"),
            ),
            section(
                "Model configuration",
                "模型配置",
                smoke_model_table + _smoke_run_button("model", "模型", "make smoke"),
            ),
            section(
                "Training",
                "训练",
                smoke_training
                + _smoke_run_button("training", "训练", "make smoke-deterministic"),
            ),
            section(
                "Inference",
                "推理",
                smoke_timings + _smoke_run_button("inference", "推理", "make smoke"),
            ),
            section(
                "Harness",
                "Harness",
                smoke_harness + _smoke_run_button("harness", "harness", "make smoke"),
            ),
            section(
                "Eval acceptance",
                "评测验收",
                smoke_acceptance
                + _smoke_run_button("eval", "评测", "make smoke-deterministic"),
            ),
            section(
                "Safety gates",
                "安全门禁",
                smoke_safety
                + _smoke_run_button("safety", "安全", "make smoke-deterministic"),
            ),
            section(
                "Ops timing",
                "运维耗时",
                smoke_ops + _smoke_run_button("ops", "运维", "make smoke-deterministic"),
            ),
        ]
    )


def render_smoke_dashboard(report: dict, trajectory: dict, telemetry: dict | None = None) -> str:
    tel = telemetry if telemetry is not None else build_dashboard_telemetry()
    bodies = {
        "data": _data_body(tel),
        "annotation": _annotation_body(tel),
        "model": _model_body(tel),
        "training": _training_body(tel),
        "inference": _inference_body(tel),
        "harness": _harness_body(tel),
        "eval": _eval_body(tel),
        "safety": _safety_body(tel),
        "ops": _ops_body(tel),
        "feedback": _feedback_body(),
        "people": _people_body(),
        "smoke": _smoke_body(report, trajectory),
    }
    sections = "\n".join(
        stage_panel(key, bodies[key], active=key == STAGE_ORDER[0]) for key in STAGE_ORDER
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>HK Voice Agent Dashboard</title>
<style>{STYLE}</style>
</head>
<body>
<header class="top">
<h1 data-en="HK Voice Agent Dashboard" data-zh="HK Voice Agent Dashboard">HK Voice Agent Dashboard</h1>
<div class="header-controls">
{theme_switcher()}
{language_switcher()}
{account_switcher()}
</div>
</header>
{signed_out_notice()}
{no_access_notice()}
{stage_tabs(STAGE_ORDER, STAGE_NAMES)}
{sections}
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
    telemetry = build_dashboard_telemetry()
    out_path = out_dir / "dashboard.html"
    out_path.write_text(
        render_smoke_dashboard(report, trajectory, telemetry=telemetry),
        encoding="utf-8",
    )
    (out_dir / "scale-telemetry.json").write_text(
        json.dumps(telemetry, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return out_path
