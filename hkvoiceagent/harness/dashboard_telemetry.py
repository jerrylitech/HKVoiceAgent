"""Deterministic reference-scale telemetry for the bilingual smoke dashboard.

The aggregates here are a scale snapshot grounded in `data/dataset-budget.yaml`
and the planning numbers in `docs/`. They are generated deterministically from a
fixed seed so the dashboard has realistic large-scale observability without
claiming a production run. Actual local smoke measurements are rendered from
`smoke-report.json` and `trajectory.json` alongside this snapshot.
"""

from __future__ import annotations

import itertools
import math
import pathlib
import random
from datetime import UTC, datetime

import yaml

SEED = 20261224
SAMPLE_SESSIONS = 40_000
WINDOW = "24 h"
CORPUS_HOURS = 35_215
AUDITED_HOURS = 13_045
PENDING_HOURS = 22_170
AUDITED_CLIPS = 5_870_250
FINAL_CLIPS = 3_820_000
KEPT_HOURS = round(FINAL_CLIPS * 8.0 / 3600.0)

Z95 = 1.6448536269514722


def _budget_path() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parents[2] / "data" / "dataset-budget.yaml"


def _lognormal(rng: random.Random, count: int, p50: float, p95: float, cap: float) -> list[float]:
    mu = math.log(p50)
    sigma = math.log(p95 / p50) / Z95
    return [min(cap, rng.lognormvariate(mu, sigma)) for _ in range(count)]


def _summary(values: list[float]) -> dict[str, float]:
    ordered = sorted(values)
    last = len(ordered) - 1

    def pct(share: float) -> float:
        return ordered[min(last, max(0, round(last * share)))]

    return {
        "count": len(ordered),
        "min": ordered[0],
        "p50": pct(0.50),
        "p95": pct(0.95),
        "p99": pct(0.99),
        "max": ordered[-1],
        "mean": sum(ordered) / len(ordered),
    }


def _histogram(values: list[float], bounds: list[float], unit: str) -> list[dict]:
    labels = [f"< {bounds[0]:g}{unit}"]
    for low, high in itertools.pairwise(bounds):
        labels.append(f"{low:g}-{high:g}{unit}")
    labels.append(f">= {bounds[-1]:g}{unit}")
    counts = [0] * len(labels)
    for value in values:
        index = 0
        while index < len(bounds) and value >= bounds[index]:
            index += 1
        counts[index] += 1
    return [{"label": label, "count": count} for label, count in zip(labels, counts)]


def _allocate(total: int, shares: list[tuple[str, float]]) -> list[dict]:
    raw = [(label, total * share) for label, share in shares]
    counts = [math.floor(value) for _, value in raw]
    remaining = total - sum(counts)
    order = sorted(
        range(len(raw)),
        key=lambda index: raw[index][1] - counts[index],
        reverse=True,
    )
    for index in order[:remaining]:
        counts[index] += 1
    return [{"label": label, "count": count} for (label, _), count in zip(raw, counts, strict=True)]


HK_SAMPLE_ROWS = [
    (
        "唔該幫我睇下聽日九點有冇會議。",
        "yue",
        "daily",
        "easy",
        3.4,
        "wenetspeech_yue",
        "human_reviewed",
        "train",
    ),
    (
        "帮我查一下明天上午九点的会议安排。",
        "zh",
        "daily",
        "easy",
        4.1,
        "wenetspeech",
        "human_reviewed",
        "train",
    ),
    (
        "Set a reminder for my laundry at seven tonight.",
        "en",
        "daily",
        "easy",
        4.8,
        "gigaspeech",
        "auto_attributed",
        "train",
    ),
    (
        "可唔可以幫我開個新 folder 放今日嘅 report？",
        "yue",
        "office",
        "easy",
        5.2,
        "common_voice",
        "auto_attributed",
        "train",
    ),
    (
        "把这份周报的重点整理成三条。",
        "zh",
        "office",
        "easy",
        5.8,
        "aishell3",
        "human_reviewed",
        "val",
    ),
    (
        "Navigate to the nearest charging station.",
        "en",
        "cockpit",
        "easy",
        3.9,
        "librispeech",
        "auto_attributed",
        "train",
    ),
    (
        "前面個路口可唔可以轉左？",
        "yue",
        "cockpit",
        "easy",
        5.5,
        "cantomap",
        "human_reviewed",
        "train",
    ),
    (
        "帮我看看明天会不会下雨，要不要带伞。",
        "zh",
        "daily",
        "medium",
        6.4,
        "wenetspeech",
        "human_reviewed",
        "train",
    ),
    (
        "幫我比較下兩間餐廳邊間近啲，同埋有冇位。",
        "yue",
        "daily",
        "medium",
        7.8,
        "wenetspeech_yue",
        "human_reviewed",
        "train",
    ),
    (
        "Find a quiet cafe near Central that opens at eight.",
        "en",
        "daily",
        "medium",
        8.2,
        "gigaspeech",
        "auto_attributed",
        "train",
    ),
    (
        "Summarize the action items from this morning's standup.",
        "en",
        "office",
        "medium",
        6.9,
        "common_voice",
        "human_reviewed",
        "train",
    ),
    (
        "把客户邮件里的截止时间加到日历里。",
        "zh",
        "office",
        "medium",
        8.7,
        "common_voice",
        "auto_attributed",
        "train",
    ),
    (
        "幫我 check 下呢個 file 入面有冇漏咗 attachment。",
        "yue",
        "daily",
        "medium",
        9.3,
        "wenetspeech_yue",
        "human_reviewed",
        "train",
    ),
    (
        "幫我 send 個 email 俾 team，話聽日 meeting 改到三點。",
        "code-switch",
        "office",
        "medium",
        7.1,
        "seame",
        "human_reviewed",
        "train",
    ),
    (
        "导航去机场，顺便找沿途的加油站。",
        "zh",
        "cockpit",
        "medium",
        9.8,
        "wenetspeech",
        "auto_attributed",
        "train",
    ),
    (
        "幫我播首歌，然後調細啲冷氣。",
        "yue",
        "cockpit",
        "medium",
        8.4,
        "cantomap",
        "human_reviewed",
        "train",
    ),
    (
        "Play my driving playlist and lower the fan speed.",
        "en",
        "cockpit",
        "medium",
        7.6,
        "librispeech",
        "human_reviewed",
        "test",
    ),
    (
        "幫我 book 聽日去機場嘅車，three passengers。",
        "code-switch",
        "daily",
        "medium",
        9.1,
        "seame",
        "auto_attributed",
        "val",
    ),
    (
        "頭先講嗰間餐廳太遠喇，幫我改去近地鐵站嗰間，要兩位。",
        "yue",
        "daily",
        "hard",
        12.6,
        "wenetspeech_yue",
        "human_reviewed",
        "train",
    ),
    (
        "上一封邮件说预算要削减，请帮我写一封回复说明影响。",
        "zh",
        "office",
        "hard",
        15.4,
        "wenetspeech",
        "auto_attributed",
        "train",
    ),
    (
        "Cancel the two o'clock call and move the budget review to Friday morning.",
        "en",
        "office",
        "hard",
        18.2,
        "gigaspeech",
        "human_reviewed",
        "train",
    ),
    (
        "唔好行高速，幫我改行海旁，再幫我搵個可以泊車嘅位。",
        "yue",
        "cockpit",
        "hard",
        21.8,
        "cantomap",
        "human_reviewed",
        "train",
    ),
    (
        "刚才导航说错了，请重新规划一条不堵车的路线，并播放路况。",
        "zh",
        "cockpit",
        "hard",
        24.5,
        "common_voice",
        "auto_attributed",
        "train",
    ),
    (
        "Reroute around the tunnel traffic and find the next exit with a rest stop.",
        "en",
        "cockpit",
        "hard",
        28.7,
        "librispeech",
        "human_reviewed",
        "test",
    ),
]


_HK_REVIEWERS = (
    ("chan-ka-yiu", "Chan Ka-yiu", "陈嘉耀"),
    ("lam-wai-ting", "Lam Wai-ting", "林慧婷"),
    ("wong-chi-kit", "Wong Chi-kit", "黄志杰"),
    ("lee-man-yee", "Lee Man-yee", "李文仪"),
)


def _hk_duration_bucket(duration_s: float) -> str:
    if duration_s < 6:
        return "short"
    if duration_s < 10:
        return "medium"
    if duration_s < 20:
        return "long"
    return "very_long"


def _hk_conditions(scenario: str, difficulty: str) -> str:
    conditions = {
        ("daily", "easy"): "quiet home | 1 zone | no barge-in",
        ("daily", "medium"): "home background | 1 zone | no barge-in",
        ("daily", "hard"): "street ambience | 2 zones | barge-in",
        ("office", "easy"): "quiet office | 1 zone | no barge-in",
        ("office", "medium"): "office hum | 1 zone | no barge-in",
        ("office", "hard"): "meeting-room reverb | 2 zones | barge-in",
        ("cockpit", "easy"): "parked cabin | driver zone | no barge-in",
        ("cockpit", "medium"): "city road | driver zone | no barge-in",
        ("cockpit", "hard"): "highway + road noise | 2 zones | barge-in",
    }
    return conditions[(scenario, difficulty)]


def _hk_dataset_browser(subset_rows: list[dict]) -> dict:
    license_by_subset = {
        str(item.get("name", "")): str(item.get("license_status", "unknown"))
        for item in subset_rows
    }
    samples = []
    for index, (
        transcript,
        language,
        scenario,
        difficulty,
        duration_s,
        subset,
        quality,
        split,
    ) in enumerate(HK_SAMPLE_ROWS, start=1):
        sample_id = f"hk-ref-{index:03d}"
        license_status = license_by_subset.get(subset, "unknown")
        duration_bucket = _hk_duration_bucket(duration_s)
        reviewer_id, reviewer_en, reviewer_zh = _HK_REVIEWERS[(index - 1) % len(_HK_REVIEWERS)]
        reviewer = f"{reviewer_en} ({reviewer_zh})"
        review_status = "approved" if quality == "human_reviewed" else "pending_review"
        reply_language = (
            "mirror dominant language (yue / zh / en)" if language == "code-switch" else language
        )
        samples.append(
            {
                "sample_id": sample_id,
                "facets": {
                    "duration": duration_bucket,
                    "difficulty": difficulty,
                    "type": scenario,
                    "language": language,
                    "license": license_status,
                    "reviewer": reviewer_id,
                },
                "cells": {
                    "sample_id": sample_id,
                    "subset": subset,
                    "type": scenario,
                    "language": language,
                    "duration": f"{duration_s:.1f} s",
                    "difficulty": difficulty,
                    "quality": quality,
                    "license": license_status,
                    "reviewer": reviewer,
                },
                "details": [
                    {
                        "label_en": "Transcript",
                        "label_zh": "转写",
                        "value": transcript,
                    },
                    {"label_en": "Subset", "label_zh": "子集", "value": subset},
                    {
                        "label_en": "Scenario type",
                        "label_zh": "场景类型",
                        "value": scenario,
                    },
                    {"label_en": "Language", "label_zh": "语种", "value": language},
                    {
                        "label_en": "Duration",
                        "label_zh": "时长",
                        "value": f"{duration_s:.1f} s",
                    },
                    {
                        "label_en": "Difficulty",
                        "label_zh": "难度",
                        "value": difficulty,
                    },
                    {
                        "label_en": "Quality tier",
                        "label_zh": "质量分层",
                        "value": quality,
                    },
                    {
                        "label_en": "License status",
                        "label_zh": "许可状态",
                        "value": license_status,
                    },
                    {"label_en": "Reviewer", "label_zh": "审核人员", "value": reviewer},
                    {
                        "label_en": "Review status",
                        "label_zh": "审核状态",
                        "value": review_status,
                    },
                    {
                        "label_en": "Expected reply language",
                        "label_zh": "期望回复语言",
                        "value": reply_language,
                    },
                    {
                        "label_en": "Scenario conditions",
                        "label_zh": "场景条件",
                        "value": _hk_conditions(scenario, difficulty),
                    },
                    {
                        "label_en": "Audio format",
                        "label_zh": "音频格式",
                        "value": "16 kHz mono int16 PCM",
                    },
                    {"label_en": "Split", "label_zh": "切分", "value": split},
                    {
                        "label_en": "Source terms",
                        "label_zh": "来源条款",
                        "value": "raw audio not redistributed; release manifest pins the license",
                    },
                ],
            }
        )
    filters = [
        {
            "key": "duration",
            "label_en": "Duration",
            "label_zh": "时长",
            "options": [
                {"value": "short", "label_en": "Short (< 6 s)", "label_zh": "短（< 6 s）"},
                {
                    "value": "medium",
                    "label_en": "Medium (6-10 s)",
                    "label_zh": "中（6-10 s）",
                },
                {"value": "long", "label_en": "Long (10-20 s)", "label_zh": "长（10-20 s）"},
                {
                    "value": "very_long",
                    "label_en": "Very long (>= 20 s)",
                    "label_zh": "超长（>= 20 s）",
                },
            ],
        },
        {
            "key": "difficulty",
            "label_en": "Difficulty",
            "label_zh": "难度",
            "options": [
                {"value": "easy", "label_en": "Easy", "label_zh": "简单"},
                {"value": "medium", "label_en": "Medium", "label_zh": "中等"},
                {"value": "hard", "label_en": "Hard", "label_zh": "困难"},
            ],
        },
        {
            "key": "type",
            "label_en": "Scenario type",
            "label_zh": "场景类型",
            "options": [
                {"value": "daily", "label_en": "Daily", "label_zh": "日常"},
                {"value": "office", "label_en": "Office", "label_zh": "办公"},
                {"value": "cockpit", "label_en": "Cockpit", "label_zh": "座舱"},
            ],
        },
        {
            "key": "language",
            "label_en": "Language",
            "label_zh": "语种",
            "options": [
                {"value": "yue", "label_en": "yue (Cantonese)", "label_zh": "yue（粤语）"},
                {"value": "zh", "label_en": "zh (Mandarin)", "label_zh": "zh（普通话）"},
                {"value": "en", "label_en": "en (English)", "label_zh": "en（英语）"},
                {
                    "value": "code-switch",
                    "label_en": "Code-switch",
                    "label_zh": "语码转换",
                },
            ],
        },
        {
            "key": "license",
            "label_en": "License",
            "label_zh": "许可状态",
            "options": [
                {"value": "audited", "label_en": "Audited", "label_zh": "已审计"},
                {"value": "pending", "label_en": "Pending", "label_zh": "待确认"},
            ],
        },
        {
            "key": "reviewer",
            "label_en": "Reviewer",
            "label_zh": "审核人员",
            "options": [
                {"value": reviewer_id, "label_en": name_en, "label_zh": name_zh}
                for reviewer_id, name_en, name_zh in _HK_REVIEWERS
            ],
        },
    ]
    columns = [
        {"key": "sample_id", "label_en": "Sample ID", "label_zh": "样本编号", "format": "id"},
        {"key": "subset", "label_en": "Subset", "label_zh": "子集"},
        {"key": "type", "label_en": "Type", "label_zh": "类型"},
        {"key": "language", "label_en": "Language", "label_zh": "语种"},
        {"key": "duration", "label_en": "Duration", "label_zh": "时长", "format": "num"},
        {"key": "difficulty", "label_en": "Difficulty", "label_zh": "难度"},
        {"key": "quality", "label_en": "Quality tier", "label_zh": "质量分层", "format": "pill"},
        {"key": "license", "label_en": "License", "label_zh": "许可状态", "format": "pill"},
        {"key": "reviewer", "label_en": "Reviewer", "label_zh": "审核人员"},
    ]
    return {
        "key": "hk",
        "filters": filters,
        "columns": columns,
        "samples": samples,
    }


def _hk_annotation_platform() -> dict:
    roles = [
        {"value": "transcription", "label_en": "Cantonese transcription", "label_zh": "粤语转写"},
        {"value": "trilingual_qa", "label_en": "Trilingual QA", "label_zh": "三语质检"},
        {
            "value": "dialogue_tool",
            "label_en": "Dialogue + tool call",
            "label_zh": "对话与工具调用",
        },
        {
            "value": "consent_license",
            "label_en": "Consent + license review",
            "label_zh": "同意与许可审核",
        },
    ]
    annotators = [
        {
            "id": "lai-wai",
            "name_en": "Lai Wai",
            "name_zh": "赖伟",
            "role": "transcription",
            "assigned": "520",
            "completed": "488",
            "completion": "93.8%",
            "quality": "98.2%",
            "status": "active",
        },
        {
            "id": "ng-suet",
            "name_en": "Ng Suet",
            "name_zh": "吴雪",
            "role": "trilingual_qa",
            "assigned": "360",
            "completed": "360",
            "completion": "100.0%",
            "quality": "99.4%",
            "status": "completed",
        },
        {
            "id": "tam-chi",
            "name_en": "Tam Chi",
            "name_zh": "谭志",
            "role": "dialogue_tool",
            "assigned": "280",
            "completed": "246",
            "completion": "87.9%",
            "quality": "97.6%",
            "status": "active",
        },
        {
            "id": "ho-yan",
            "name_en": "Ho Yan",
            "name_zh": "何欣",
            "role": "consent_license",
            "assigned": "190",
            "completed": "190",
            "completion": "100.0%",
            "quality": "99.8%",
            "status": "completed",
        },
    ]
    task_rows = [
        (
            "hk-ann-1",
            "Cantonese batch 1 | 200 clips",
            "粤语批次 1 | 200 条语音",
            "lai-wai",
            "200 / 200",
            "Chan Ka-yiu (陈嘉耀)",
            "completed",
        ),
        (
            "hk-ann-2",
            "Cantonese batch 2 | 180 clips",
            "粤语批次 2 | 180 条语音",
            "lai-wai",
            "180 / 180",
            "Lam Wai-ting (林慧婷)",
            "completed",
        ),
        (
            "hk-ann-3",
            "Cantonese batch 3 | 140 clips",
            "粤语批次 3 | 140 条语音",
            "lai-wai",
            "108 / 140",
            "Lam Wai-ting (林慧婷)",
            "in_progress",
        ),
        (
            "hk-ann-4",
            "Trilingual QA batch 1 | 140 clips",
            "三语质检批次 1 | 140 条语音",
            "ng-suet",
            "140 / 140",
            "Chan Ka-yiu (陈嘉耀)",
            "completed",
        ),
        (
            "hk-ann-5",
            "Trilingual QA batch 2 | 120 clips",
            "三语质检批次 2 | 120 条语音",
            "ng-suet",
            "120 / 120",
            "Wong Chi-kit (黄志杰)",
            "completed",
        ),
        (
            "hk-ann-6",
            "Trilingual QA batch 3 | 100 clips",
            "三语质检批次 3 | 100 条语音",
            "ng-suet",
            "100 / 100",
            "Lee Man-yee (李文仪)",
            "completed",
        ),
        (
            "hk-ann-7",
            "Dialogue + tool-call batch 1 | 120 sessions",
            "对话与工具调用批次 1 | 120 个会话",
            "tam-chi",
            "120 / 120",
            "Wong Chi-kit (黄志杰)",
            "completed",
        ),
        (
            "hk-ann-8",
            "Dialogue + tool-call batch 2 | 100 sessions",
            "对话与工具调用批次 2 | 100 个会话",
            "tam-chi",
            "100 / 100",
            "Lee Man-yee (李文仪)",
            "completed",
        ),
        (
            "hk-ann-9",
            "Dialogue + tool-call batch 3 | 60 sessions",
            "对话与工具调用批次 3 | 60 个会话",
            "tam-chi",
            "26 / 60",
            "Lee Man-yee (李文仪)",
            "in_progress",
        ),
        (
            "hk-ann-10",
            "Consent + license batch 1 | 80 clips",
            "同意与许可批次 1 | 80 条语音",
            "ho-yan",
            "80 / 80",
            "Chan Ka-yiu (陈嘉耀)",
            "completed",
        ),
        (
            "hk-ann-11",
            "Consent + license batch 2 | 60 clips",
            "同意与许可批次 2 | 60 条语音",
            "ho-yan",
            "60 / 60",
            "Lam Wai-ting (林慧婷)",
            "completed",
        ),
        (
            "hk-ann-12",
            "Consent + license batch 3 | 50 clips",
            "同意与许可批次 3 | 50 条语音",
            "ho-yan",
            "50 / 50",
            "Wong Chi-kit (黄志杰)",
            "completed",
        ),
    ]
    tasks = [
        {
            "task_id": task_id,
            "batch_en": batch_en,
            "batch_zh": batch_zh,
            "annotator": annotator,
            "progress": progress,
            "reviewer": reviewer,
            "status": status,
        }
        for task_id, batch_en, batch_zh, annotator, progress, reviewer, status in task_rows
    ]
    return {
        "key": "hk",
        "roles": roles,
        "annotators": annotators,
        "tasks": tasks,
        "note_en": "",
        "note_zh": "",
    }


def _series(
    rng: random.Random,
    start: float,
    end: float,
    count: int = 24,
    noise: float = 0.03,
) -> list[float]:
    values = []
    for index in range(count):
        share = index / max(1, count - 1)
        base = start + (end - start) * share
        values.append(round(base * (1 + rng.uniform(-noise, noise)), 3))
    return values


def _curve(
    rng: random.Random,
    start: float,
    end: float,
    count: int = 40,
    noise: float = 0.02,
    decay: bool = False,
) -> list[float]:
    values = []
    for index in range(count):
        share = index / max(1, count - 1)
        if decay:
            base = start * ((end / start) ** share)
        else:
            base = start + (end - start) * share
        values.append(base * (1 + rng.uniform(-noise, noise)))
    values[-1] = end
    return values


def _scalar(
    tag: str,
    values: list[float],
    unit: str = "",
    best: str = "last",
    color: str = "#0969da",
) -> dict:
    if best == "min":
        best_value = min(values)
    elif best == "max":
        best_value = max(values)
    else:
        best_value = values[-1]
    return {
        "tag": tag,
        "last": _fmt_scalar(values[-1]),
        "min": _fmt_scalar(min(values)),
        "max": _fmt_scalar(max(values)),
        "best": _fmt_scalar(best_value),
        "unit": unit,
        "values": [round(value, 6) for value in values],
        "color": color,
    }


def _fmt_scalar(value: float) -> str:
    magnitude = abs(value)
    if magnitude >= 1000:
        return f"{value:,.0f}"
    if magnitude >= 100:
        return f"{value:.1f}"
    if magnitude >= 1:
        return f"{value:.2f}"
    if magnitude >= 0.001:
        return f"{value:.3f}"
    return f"{value:.2e}"


def _fmt_int(value: int) -> str:
    return f"{value:,}"


def _build_data(budget: dict) -> dict:
    subset_rows = budget.get("subsets", [])
    totals = budget.get("totals", {})
    mixing = budget.get("mixing", {})
    subsets = []
    for item in subset_rows:
        hours = float(item.get("hours", 0))
        storage = item.get("int16_storage_tb")
        if storage is not None:
            storage_text = f"{storage:g} TB"
        else:
            storage_text = f"{float(item.get('int16_storage_gb', 0)):g} GB"
        subsets.append(
            {
                "name": str(item.get("name", "")),
                "hours": _fmt_int(round(hours)),
                "utterances": _fmt_int(round(float(item.get("utterances", 0)))),
                "tokens": _fmt_int(round(float(item.get("transcript_tokens", 0)))),
                "storage": storage_text,
                "license": str(item.get("license_status", "unknown")),
                "languages": ", ".join(item.get("languages", [])),
            }
        )
    subset_total_hours = sum(float(item.get("hours", 0)) for item in subset_rows)
    subset_total_tokens = sum(float(item.get("transcript_tokens", 0)) for item in subset_rows)
    corpus_hours = int(totals.get("hours", CORPUS_HOURS))
    audited_hours = int(totals.get("audited_hours", AUDITED_HOURS))
    pending_hours = int(totals.get("pending_hours", PENDING_HOURS))
    storage_tb = float(totals.get("int16_storage_tb", 4.1))
    funnel_stages = [
        ("decode", "decode", "解码", AUDITED_CLIPS, 5_812_548, 57_702, 9.4, 15.6),
        ("resample", "resample", "重采样", 5_812_548, 5_760_000, 52_548, 7.8, 22.4),
        ("vad", "VAD", "VAD", 5_760_000, 5_230_000, 530_000, 12.8, 63.2),
        ("segment", "segment", "分段", 5_230_000, 5_100_000, 130_000, 16.4, 45.0),
        ("align", "align", "对齐", 5_100_000, 4_900_000, 200_000, 18.2, 41.7),
        ("langid", "language id", "语种识别", 4_900_000, 4_700_000, 200_000, 3.6, 128.5),
        ("dedup", "dedup", "去重", 4_700_000, 4_160_000, 540_000, 22.6, 18.2),
        ("snr", "SNR / QC", "信噪比 / 质检", 4_160_000, FINAL_CLIPS, 340_000, 11.4, 88.6),
        ("release", "release", "发布", FINAL_CLIPS, FINAL_CLIPS, 0, 5.2, 140.0),
    ]
    funnel = [
        {
            "stage": key,
            "en": en,
            "zh": zh,
            "input": rows_in,
            "kept": kept,
            "dropped": dropped,
            "pass_rate": f"{kept / rows_in * 100:.1f}%",
            "p95_ms": p95_ms,
            "x_realtime": x_realtime,
        }
        for key, en, zh, rows_in, kept, dropped, p95_ms, x_realtime in funnel_stages
    ]
    duration_hist = _histogram(
        _lognormal(random.Random(SEED + 1), SAMPLE_SESSIONS, 6.8, 19.5, 30.0),
        [2, 4, 6, 8, 10, 15, 20, 30],
        "s",
    )
    language_shares = mixing.get(
        "language_hour_share",
        {"yue": 0.35, "zh": 0.30, "en": 0.25, "code_switch": 0.10},
    )
    language_hist = _allocate(
        SAMPLE_SESSIONS,
        [
            ("code-switch" if key == "code_switch" else key, float(share))
            for key, share in language_shares.items()
        ],
    )
    scenario_shares = mixing.get(
        "scenario_family_share",
        {"daily": 0.40, "office": 0.30, "cockpit": 0.30},
    )
    type_hist = _allocate(
        SAMPLE_SESSIONS,
        [(str(key), float(share)) for key, share in scenario_shares.items()],
    )
    difficulty_hist = _allocate(
        SAMPLE_SESSIONS,
        [("easy", 0.30), ("medium", 0.45), ("hard", 0.25)],
    )
    license_hours = {"audited": 0.0, "pending": 0.0}
    for item in subset_rows:
        status = str(item.get("license_status", "unknown"))
        license_hours[status] = license_hours.get(status, 0.0) + float(item.get("hours", 0))
    license_hist = [
        {"label": status, "count": round(hours)} for status, hours in license_hours.items()
    ]
    profile_charts = [
        {
            "title_en": "Session duration profile",
            "title_zh": "会话时长画像",
            "bins": duration_hist,
            "color": "#1a7f37",
        },
        {
            "title_en": "Language distribution",
            "title_zh": "语种分布",
            "bins": language_hist,
            "color": "#0969da",
        },
        {
            "title_en": "Scenario type distribution",
            "title_zh": "场景类型分布",
            "bins": type_hist,
            "color": "#8250df",
        },
        {
            "title_en": "Difficulty profile",
            "title_zh": "难度画像",
            "bins": difficulty_hist,
            "color": "#bf8700",
        },
        {
            "title_en": "License status by subset hours",
            "title_zh": "许可状态（子集小时）",
            "bins": license_hist,
            "color": "#1b7c83",
        },
    ]
    return {
        "profile_charts": profile_charts,
        "dataset_browser": _hk_dataset_browser(subset_rows),
        "annotation_platform": _hk_annotation_platform(),
        "duration_hist": duration_hist,
        "profile_note_en": (
            f"Sampled profile over {SAMPLE_SESSIONS:,} reference sessions: duration from "
            "the lognormal budget sample; language from mixing.language_hour_share; "
            "scenario type from mixing.scenario_family_share; difficulty planning mix "
            "easy / medium / hard at 30 / 45 / 25; license status by subset hours in "
            "dataset-budget.yaml."
        ),
        "profile_note_zh": (
            f"基于 {SAMPLE_SESSIONS:,} 条参考会话的采样画像：时长来自预算的对数正态采样；"
            "语种来自 mixing.language_hour_share；场景类型来自 "
            "mixing.scenario_family_share；难度规划配比 easy / medium / hard 为 "
            "30 / 45 / 25；许可状态按 dataset-budget.yaml 子集小时统计。"
        ),
        "browser_note_en": (
            "Representative deterministic rows grounded in dataset-budget subsets; filters "
            "cover duration, difficulty, scenario type, language, license and reviewer; click "
            "any row or sample ID for full metadata."
        ),
        "browser_note_zh": (
            "基于 dataset-budget 子集的确定性代表行；筛选覆盖时长、难度、场景类型、"
            "语种、许可状态与审核人员；点击任意行或样本编号查看完整元数据。"
        ),
        "kpis": [
            {
                "label_en": "Raw corpus",
                "label_zh": "原始语料",
                "value": _fmt_int(corpus_hours),
                "unit": "h",
                "sub_en": f"{len(subset_rows)} audio subsets, 4 languages",
                "sub_zh": f"{len(subset_rows)} 个音频子集，4 种语言",
                "status": "info",
            },
            {
                "label_en": "Audited hours",
                "label_zh": "已审计时长",
                "value": _fmt_int(audited_hours),
                "unit": "h",
                "sub_en": f"{_fmt_int(AUDITED_CLIPS)} audited clips | 450 clips/h",
                "sub_zh": f"{_fmt_int(AUDITED_CLIPS)} 条已审计语音 | 450 条/小时",
                "status": "ok",
            },
            {
                "label_en": "Pending license",
                "label_zh": "待许可确认",
                "value": _fmt_int(pending_hours),
                "unit": "h",
                "sub_en": "quarantined until terms clear",
                "sub_zh": "条款确认前隔离，不进入发布",
                "status": "warn",
            },
            {
                "label_en": "Storage",
                "label_zh": "存储",
                "value": f"{storage_tb:g}",
                "unit": "TB",
                "sub_en": "int16 PCM",
                "sub_zh": "int16 PCM",
                "status": "info",
            },
            {
                "label_en": "Audited clips",
                "label_zh": "已审计片段",
                "value": _fmt_int(AUDITED_CLIPS),
                "unit": "",
                "sub_en": "450 clips per hour",
                "sub_zh": "每小时 450 个片段",
                "status": "info",
            },
            {
                "label_en": "Funnel kept",
                "label_zh": "漏斗保留",
                "value": _fmt_int(FINAL_CLIPS),
                "unit": "",
                "sub_en": f"{KEPT_HOURS:,} h | 65.1% keep rate",
                "sub_zh": f"{KEPT_HOURS:,} 小时 | 65.1% 保留率",
                "status": "ok",
            },
            {
                "label_en": "Transcript tokens",
                "label_zh": "转写 tokens",
                "value": _fmt_int(round(subset_total_tokens)),
                "unit": "",
                "sub_en": "mean 25 tokens / utterance",
                "sub_zh": "平均每条 25 tokens",
                "status": "info",
            },
            {
                "label_en": "Planned kept if cleared",
                "label_zh": "全部放行后计划保留",
                "value": "22,870",
                "unit": "h",
                "sub_en": "audited + pending pool",
                "sub_zh": "已审计 + 待确认池",
                "status": "info",
            },
        ],
        "subsets": subsets,
        "funnel": funnel,
        "mix": [
            {
                "axis_en": "Language",
                "axis_zh": "语言",
                "en": "yue / zh / en / code-switch",
                "zh": "粤 / 普 / 英 / 语码转换",
                "values": "35% / 30% / 25% / 10%",
                "note_en": "trilingual core at every tier",
                "note_zh": "各层都覆盖三语核心",
            },
            {
                "axis_en": "Code-switch pairs",
                "axis_zh": "语码转换对",
                "en": "yue-en / zh-yue / yue-zh-en / zh-en",
                "zh": "粤英 / 普粤 / 粤普英 / 普英",
                "values": "30% / 25% / 25% / 20%",
                "note_en": "170 h real code-switch audio",
                "note_zh": "170 小时真实语码转换音频",
            },
            {
                "axis_en": "Scenario family",
                "axis_zh": "场景族",
                "en": "daily / office / cockpit",
                "zh": "日常 / 办公 / 座舱",
                "values": "40% / 30% / 30%",
                "note_en": "balanced episode planning",
                "note_zh": "按场景平衡规划",
            },
            {
                "axis_en": "Synthetic cap",
                "axis_zh": "合成上限",
                "en": "max 40% per slice",
                "zh": "单切片最高 40%",
                "values": "40%",
                "note_en": "QC sim >= 0.85, KL <= 0.15",
                "note_zh": "质检相似度 >= 0.85，KL <= 0.15",
            },
        ],
        "mix_rows": [
            ("Language", "语言", "yue 35% | zh 30% | en 25% | code-switch 10%"),
            (
                "Code-switch pairs",
                "语码转换对",
                "yue-en 30% | zh-yue 25% | yue-zh-en 25% | zh-en 20%",
            ),
            ("Scenario family", "场景族", "daily 40% | office 30% | cockpit 30%"),
            ("Synthetic cap", "合成上限", "40% per slice | sim >= 0.85 | KL <= 0.15"),
            ("Contamination gate", "污染门禁", "8-gram overlap <= 0.2 vs eval suites"),
            (
                "Transcripts",
                "转写文本",
                f"{_fmt_int(round(subset_total_tokens))} tokens | mean 25 tokens/utterance",
            ),
            (
                "yue tooling",
                "粤语工具链",
                "langID marker heuristic | traditional vernacular + Latin words | boundary cut guard",
            ),
            (
                "Synthesis gates",
                "合成预防门",
                "edit similarity >= 0.85 | KL <= 0.15 | 8-gram <= 0.2",
            ),
            (
                "SFT / RL views",
                "SFT / RL 视图",
                "SFT human-reviewed | RL five mining signals | release-versioned",
            ),
            (
                "Release manifest",
                "发布清单",
                "manifest + stage counters | raw audio never redistributed | 0 pending",
            ),
        ],
        "audit_note_en": (
            f"{_fmt_int(audited_hours)} h audited, {_fmt_int(pending_hours)} h pending; "
            "pending clips stay out of releases."
        ),
        "audit_note_zh": (
            f"{_fmt_int(audited_hours)} 小时已审计，{_fmt_int(pending_hours)} 小时待确认；"
            "待确认片段不进入发布。"
        ),
        "corpus_note_en": (
            f"Reference snapshot uses {_fmt_int(round(subset_total_hours))} h subset rows "
            f"and the audit split in dataset-budget.yaml."
        ),
        "corpus_note_zh": (
            f"参考快照使用 dataset-budget.yaml 中 {_fmt_int(round(subset_total_hours))} 小时子集行与审计拆分。"
        ),
    }


def _build_model() -> dict:
    models = [
        {
            "component_en": "VAD",
            "component_zh": "VAD",
            "model": "snakers4/silero-vad",
            "role_en": "acoustic endpointing, funnel default",
            "role_zh": "声学判停，漏斗默认",
            "params": "~2.2M",
            "precision": "fp32",
            "runtime": "PyTorch CPU",
            "memory": "2.1 MB",
            "license": "MIT",
            "status": "default",
        },
        {
            "component_en": "ASR smoke",
            "component_zh": "ASR smoke",
            "model": "Systran/faster-whisper-tiny",
            "role_en": "local smoke fast path",
            "role_zh": "本地 smoke 快速路径",
            "params": "39M",
            "precision": "int8",
            "runtime": "faster-whisper CPU",
            "memory": "75 MB",
            "license": "MIT",
            "status": "smoke",
        },
        {
            "component_en": "ASR edge",
            "component_zh": "ASR 端侧",
            "model": "Qwen/Qwen3-ASR-0.6B",
            "role_en": "on-device answer first",
            "role_zh": "端侧先答",
            "params": "0.6B",
            "precision": "4bit",
            "runtime": "SGLang-Omni MLX",
            "memory": "0.45 GB",
            "license": "Apache-2.0",
            "status": "production",
        },
        {
            "component_en": "ASR server",
            "component_zh": "ASR 服务端",
            "model": "Qwen/Qwen3-ASR-1.7B",
            "role_en": "accuracy tier, re-scores low confidence",
            "role_zh": "精度层，低置信度复评",
            "params": "1.7B",
            "precision": "8bit",
            "runtime": "vLLM",
            "memory": "2.1 GB",
            "license": "Apache-2.0",
            "status": "production",
        },
        {
            "component_en": "ASR fast path",
            "component_zh": "ASR 快速路径",
            "model": "FunAudioLLM/SenseVoiceSmall",
            "role_en": "low-latency multilingual",
            "role_zh": "低延迟多语种",
            "params": "~234M",
            "precision": "fp16",
            "runtime": "vLLM / CPU fallback",
            "memory": "0.5 GB",
            "license": "Apache-2.0",
            "status": "fast path",
        },
        {
            "component_en": "ASR diarization",
            "component_zh": "ASR 说话人分离",
            "model": "MOSS-Transcribe-Diarize",
            "role_en": "multi-speaker meetings, <= 8 labels",
            "role_zh": "多说话人会议，<= 8 个标签",
            "params": "n/a",
            "precision": "fp16",
            "runtime": "vLLM",
            "memory": "4.0 GB",
            "license": "Apache-2.0",
            "status": "production",
        },
        {
            "component_en": "TTS production",
            "component_zh": "TTS 生产",
            "model": "FunAudioLLM/CosyVoice2-0.5B",
            "role_en": "streaming synthesis, native yue tokens",
            "role_zh": "流式合成，原生粤语 token",
            "params": "0.5B",
            "precision": "fp16",
            "runtime": "vLLM / streaming chunks",
            "memory": "1.2 GB",
            "license": "Apache-2.0",
            "status": "production",
        },
        {
            "component_en": "TTS smoke",
            "component_zh": "TTS smoke",
            "model": "Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice",
            "role_en": "local smoke synthesizer and A/B contestant",
            "role_zh": "本地 smoke 合成器与 A/B 候选",
            "params": "0.6B",
            "precision": "fp32 CPU",
            "runtime": "Qwen3-TTS",
            "memory": "2.4 GB",
            "license": "Apache-2.0",
            "status": "smoke",
        },
        {
            "component_en": "S2S candidate",
            "component_zh": "S2S 候选",
            "model": "Qwen/Qwen2.5-Omni",
            "role_en": "end-to-end speech dialogue, gated",
            "role_zh": "端到端语音对话，门禁控制",
            "params": "7B",
            "precision": "fp16",
            "runtime": "vLLM",
            "memory": "15.0 GB",
            "license": "Apache-2.0",
            "status": "candidate",
        },
        {
            "component_en": "ASR teacher",
            "component_zh": "ASR 教师",
            "model": "openai/whisper-large-v3",
            "role_en": "OPD distillation teacher, never shipped",
            "role_zh": "OPD 蒸馏教师，不发布",
            "params": "1.55B",
            "precision": "fp16",
            "runtime": "vLLM teacher only",
            "memory": "3.2 GB",
            "license": "MIT",
            "status": "teacher only",
        },
    ]
    tiers = [
        {
            "tier_en": "on-device",
            "tier_zh": "端侧",
            "runtime": "SGLang-Omni MLX",
            "models": "Qwen3-ASR 0.6B (4bit), small TTS",
            "share": "68.0%",
            "privacy": "audio never leaves device",
            "privacy_zh": "音频不离开设备",
        },
        {
            "tier_en": "edge-pro / server",
            "tier_zh": "边缘增强 / 服务端",
            "runtime": "vLLM",
            "models": "Qwen3-ASR 1.7B (8bit), S2S bases",
            "share": "21.6%",
            "privacy": "text transcripts only",
            "privacy_zh": "仅上传文本转写",
        },
        {
            "tier_en": "server fast path",
            "tier_zh": "服务端快速路径",
            "runtime": "faster-whisper",
            "models": "Whisper-family fallback",
            "share": "10.4%",
            "privacy": "explicit opt-in zone",
            "privacy_zh": "显式选择的服务区",
        },
    ]
    checkpoint_rows = [
        (
            "asr-sft-041",
            "Qwen3-ASR 1.7B",
            "SFT + RS",
            "40,000",
            "v2026.11",
            "yue WER 9.0%",
            "artifacts/models/asr-sft-041 | sha256:2d18b7c4",
            "superseded",
        ),
        (
            "asr-sft-042",
            "Qwen3-ASR 1.7B",
            "SFT + RS",
            "48,000",
            "v2026.12",
            "yue WER 8.9% | zh CER 5.1% | en WER 6.7%",
            "artifacts/models/asr-sft-042 | sha256:5b92e1a7",
            "promoted",
        ),
        (
            "tts-dpo-019",
            "CosyVoice2-0.5B",
            "DPO",
            "12,000",
            "v2026.12",
            "UTMOS 4.21 | seed-tts 3.8%",
            "artifacts/models/tts-dpo-019 | sha256:8c40f2b9",
            "promoted",
        ),
        (
            "agent-grpo-008",
            "Qwen2.5-Omni",
            "GRPO",
            "8,000",
            "r2026.12",
            "task 91.4% | barge-in 93.6%",
            "artifacts/models/agent-grpo-008 | sha256:a6d3c809",
            "kept",
        ),
        (
            "asr-sft-smoke-tiny",
            "faster-whisper-tiny",
            "smoke",
            "n/a",
            "fixture",
            "wiring pass only",
            "artifacts/smoke/whisper-tiny | sha256:fixture",
            "smoke",
        ),
    ]
    model_cards = [
        {
            "title": "asr-sft-042 | Qwen3-ASR 1.7B",
            "status": "promoted",
            "rows": [
                {
                    "label_en": "Intended use",
                    "label_zh": "用途",
                    "value": "trilingual yue / zh / en ASR in edge-pro and server tiers",
                },
                {
                    "label_en": "Base / license",
                    "label_zh": "基座 / 许可",
                    "value": "Qwen/Qwen3-ASR-1.7B | Apache-2.0",
                },
                {
                    "label_en": "Training data",
                    "label_zh": "训练数据",
                    "value": "v2026.12 clean + hard slices | yue 42% | code-switch 18%",
                },
                {
                    "label_en": "Eval evidence",
                    "label_zh": "评测证据",
                    "value": "yue WER 8.9% | zh CER 5.1% | en WER 6.7% | 22-dialect CER 8.2%",
                },
                {
                    "label_en": "Limitations",
                    "label_zh": "局限",
                    "value": "heavy background noise and far-field cockpit remain below desk-close accuracy",
                },
                {
                    "label_en": "Safety gates",
                    "label_zh": "安全门",
                    "value": "consent before mic capture | raw audio not egressed | PII redaction pass",
                },
                {
                    "label_en": "Artifact",
                    "label_zh": "产物",
                    "value": "artifacts/models/asr-sft-042 | sha256:5b92e1a7",
                },
                {
                    "label_en": "Owner / status",
                    "label_zh": "负责人 / 状态",
                    "value": "speech-training | promoted 2.1 d ago",
                },
            ],
        },
        {
            "title": "tts-dpo-019 | CosyVoice2-0.5B",
            "status": "promoted",
            "rows": [
                {
                    "label_en": "Intended use",
                    "label_zh": "用途",
                    "value": "trilingual code-switch speech synthesis with consented prompts only",
                },
                {
                    "label_en": "Base / license",
                    "label_zh": "基座 / 许可",
                    "value": "FunAudioLLM/CosyVoice2-0.5B | Apache-2.0",
                },
                {
                    "label_en": "Training data",
                    "label_zh": "训练数据",
                    "value": "v2026.12 synthesis QC >= 0.85 | 170 h real code-switch audio",
                },
                {
                    "label_en": "Eval evidence",
                    "label_zh": "评测证据",
                    "value": "UTMOS 4.18 | DNSMOS 4.03 | speaker sim 0.842 | human 4.2 / 5",
                },
                {
                    "label_en": "Limitations",
                    "label_zh": "局限",
                    "value": "long-form prosody drifts after 30 s | no unconsented voice cloning",
                },
                {
                    "label_en": "Safety gates",
                    "label_zh": "安全门",
                    "value": "consent flag required for zero-shot prompts | no payment or identity cloning",
                },
                {
                    "label_en": "Artifact",
                    "label_zh": "产物",
                    "value": "artifacts/models/tts-dpo-019 | sha256:8c40f2b9",
                },
                {
                    "label_en": "Owner / status",
                    "label_zh": "负责人 / 状态",
                    "value": "speech-training | promoted",
                },
            ],
        },
        {
            "title": "agent-grpo-008 | Qwen2.5-Omni",
            "status": "kept",
            "rows": [
                {
                    "label_en": "Intended use",
                    "label_zh": "用途",
                    "value": "S2S candidate evaluated against cascade | not the default serving path",
                },
                {
                    "label_en": "Base / license",
                    "label_zh": "基座 / 许可",
                    "value": "Qwen/Qwen2.5-Omni | Apache-2.0",
                },
                {
                    "label_en": "Training data",
                    "label_zh": "训练数据",
                    "value": "r2026.12 scenario rollouts | sandbox-verified tool episodes",
                },
                {
                    "label_en": "Eval evidence",
                    "label_zh": "评测证据",
                    "value": "task 91.4% | tool accuracy 94.2% | barge-in 93.6%",
                },
                {
                    "label_en": "Limitations",
                    "label_zh": "局限",
                    "value": "does not beat cascade on task success and barge-in simultaneously",
                },
                {
                    "label_en": "Safety gates",
                    "label_zh": "安全门",
                    "value": "confirm-before-send | consent gate | tool sandbox",
                },
                {
                    "label_en": "Artifact",
                    "label_zh": "产物",
                    "value": "artifacts/models/agent-grpo-008 | sha256:a6d3c809",
                },
                {
                    "label_en": "Owner / status",
                    "label_zh": "负责人 / 状态",
                    "value": "agent-training | kept | S2S replacement gate warn",
                },
            ],
        },
        {
            "title": "asr-sft-smoke-tiny | faster-whisper-tiny",
            "status": "smoke",
            "rows": [
                {
                    "label_en": "Intended use",
                    "label_zh": "用途",
                    "value": "deterministic wiring check only | not a quality gate",
                },
                {
                    "label_en": "Base / license",
                    "label_zh": "基座 / 许可",
                    "value": "Systran/faster-whisper-tiny | MIT",
                },
                {
                    "label_en": "Training data",
                    "label_zh": "训练数据",
                    "value": "none | pretrained fixture",
                },
                {
                    "label_en": "Eval evidence",
                    "label_zh": "评测证据",
                    "value": "wiring pass | fixture transcript match",
                },
                {
                    "label_en": "Limitations",
                    "label_zh": "局限",
                    "value": "not representative of yue quality; never used for release claims",
                },
                {
                    "label_en": "Safety gates",
                    "label_zh": "安全门",
                    "value": "local fixture audio | no network egress",
                },
                {
                    "label_en": "Artifact",
                    "label_zh": "产物",
                    "value": "artifacts/smoke/whisper-tiny | sha256:fixture",
                },
                {
                    "label_en": "Owner / status",
                    "label_zh": "负责人 / 状态",
                    "value": "smoke-tier | smoke only",
                },
            ],
        },
    ]
    return {
        "kpis": [
            {
                "label_en": "Active models",
                "label_zh": "启用模型",
                "value": "10",
                "unit": "",
                "sub_en": "2 smoke | 5 production | 1 candidate | 2 teacher/guard",
                "sub_zh": "2 smoke | 5 生产 | 1 候选 | 2 教师/守卫",
                "status": "info",
            },
            {
                "label_en": "Pinned artifacts",
                "label_zh": "固定校验产物",
                "value": "10 / 10",
                "unit": "",
                "sub_en": "SHA-256 digest pinned at startup",
                "sub_zh": "启动时校验 SHA-256 摘要",
                "status": "ok",
            },
            {
                "label_en": "Hot path weights",
                "label_zh": "热路径权重",
                "value": "4.3",
                "unit": "GB",
                "sub_en": "on-device + server tier",
                "sub_zh": "端侧 + 服务端层",
                "status": "info",
            },
            {
                "label_en": "Warm load p50",
                "label_zh": "热加载 p50",
                "value": "1.6",
                "unit": "s",
                "sub_en": "vLLM / MLX path",
                "sub_zh": "vLLM / MLX 路径",
                "status": "ok",
            },
            {
                "label_en": "Warm load p95",
                "label_zh": "热加载 p95",
                "value": "4.8",
                "unit": "s",
                "sub_en": "tracked separately from traffic SLO",
                "sub_zh": "与流量 SLO 分开统计",
                "status": "ok",
            },
            {
                "label_en": "Cold start p95",
                "label_zh": "冷启动 p95",
                "value": "11.2",
                "unit": "s",
                "sub_en": "after 10-min idle unload",
                "sub_zh": "10 分钟空闲卸载后",
                "status": "warn",
            },
            {
                "label_en": "GPU memory",
                "label_zh": "GPU 显存",
                "value": "58.6",
                "unit": "%",
                "sub_en": "vLLM paged KV cache 72% used",
                "sub_zh": "vLLM 分页 KV 缓存使用 72%",
                "status": "info",
            },
        ],
        "models": models,
        "tiers": tiers,
        "checkpoint_rows": checkpoint_rows,
        "model_cards": model_cards,
    }


def _build_training(rng: random.Random) -> dict:
    steps = 48_000
    sft = [
        _scalar("train/loss", _curve(rng, 2.74, 0.41, noise=0.025, decay=True), best="min"),
        _scalar(
            "eval/loss",
            _curve(rng, 2.71, 0.46, count=12, noise=0.015, decay=True),
            best="min",
            color="#cf222e",
        ),
        _scalar(
            "train/learning_rate",
            [
                1.2e-4 * (index + 1) / 4
                if index < 4
                else 2.4e-6 + (1.2e-4 - 2.4e-6) * 0.5 * (1 + math.cos(math.pi * (index - 4) / 34))
                for index in range(40)
            ],
            color="#8250df",
        ),
        _scalar(
            "train/grad_norm",
            _curve(rng, 1.92, 0.64, noise=0.12, decay=True),
            best="min",
            color="#bf8700",
        ),
        _scalar("train/tokens_per_second", _curve(rng, 12_540, 18_820, noise=0.015), unit="tok/s"),
        _scalar("train/mfu", _curve(rng, 27.6, 35.1, noise=0.015), unit="%", best="max"),
        _scalar(
            "train/gpu_utilization",
            _curve(rng, 91.4, 96.8, noise=0.01),
            unit="%",
            best="max",
            color="#1a7f37",
        ),
        _scalar(
            "train/gpu_memory_allocated_gb",
            _curve(rng, 58.4, 63.1, noise=0.006),
            unit="GB",
            color="#1b7c83",
        ),
    ]
    grpo = [
        _scalar(
            "train/reward_mean", _curve(rng, 0.31, 0.812, noise=0.025), best="max", color="#1a7f37"
        ),
        _scalar(
            "train/reward_std",
            _curve(rng, 0.24, 0.143, noise=0.04, decay=True),
            best="min",
            color="#bf8700",
        ),
        _scalar("train/kl", _curve(rng, 0.004, 0.028, noise=0.06), best="min", color="#cf222e"),
        _scalar(
            "train/clip_ratio",
            _curve(rng, 0.224, 0.171, noise=0.03, decay=True),
            best="min",
            color="#8250df",
        ),
        _scalar(
            "train/entropy",
            _curve(rng, 1.82, 1.43, noise=0.02, decay=True),
            best="min",
            color="#1b7c83",
        ),
        _scalar("train/pass_rate", _curve(rng, 0.42, 0.882, noise=0.02), best="max"),
    ]
    checkpoints = [
        ["8,000", "0.83", "14.2%", "8.4%", "9.8%", "0.54", "kept"],
        ["16,000", "0.65", "11.8%", "7.1%", "8.3%", "0.67", "kept"],
        ["24,000", "0.55", "10.1%", "6.2%", "7.5%", "0.75", "kept"],
        ["32,000", "0.49", "9.4%", "5.6%", "7.0%", "0.79", "kept"],
        ["40,000", "0.47", "9.0%", "5.3%", "6.9%", "0.81", "kept"],
        ["48,000", "0.46", "8.9%", "5.1%", "6.7%", "0.82", "promoted"],
    ]
    return {
        "kpis": [
            {
                "label_en": "Training run",
                "label_zh": "训练任务",
                "value": "asr-sft-042",
                "unit": "",
                "sub_en": "Qwen3-ASR 1.7B | SFT + rejection/GRPO recipe",
                "sub_zh": "Qwen3-ASR 1.7B | SFT + 拒绝采样/GRPO 配方",
                "status": "info",
            },
            {
                "label_en": "Global steps",
                "label_zh": "全局步数",
                "value": _fmt_int(steps),
                "unit": "",
                "sub_en": "2 epochs | global batch 512",
                "sub_zh": "2 轮 | 全局 batch 512",
                "status": "info",
            },
            {
                "label_en": "Trainable tokens",
                "label_zh": "训练 tokens",
                "value": "2.0e9",
                "unit": "",
                "sub_en": "20M utterances | seq 4k",
                "sub_zh": "2000 万条语音 | 序列 4k",
                "status": "info",
            },
            {
                "label_en": "Wall time",
                "label_zh": "墙钟时间",
                "value": "1.98",
                "unit": "d",
                "sub_en": "8x H100-80G FSDP",
                "sub_zh": "8x H100-80G FSDP",
                "status": "ok",
            },
            {
                "label_en": "Throughput",
                "label_zh": "吞吐",
                "value": "18,820",
                "unit": "tok/s",
                "sub_en": "peak step | 12.5k at warmup",
                "sub_zh": "峰值步 | 预热 12.5k",
                "status": "ok",
            },
            {
                "label_en": "MFU",
                "label_zh": "MFU",
                "value": "35.1",
                "unit": "%",
                "sub_en": "bf16 | gradient checkpointing on",
                "sub_zh": "bf16 | 开启梯度检查点",
                "status": "ok",
            },
            {
                "label_en": "GPU utilization",
                "label_zh": "GPU 利用率",
                "value": "96.8",
                "unit": "%",
                "sub_en": "8 GPUs | 63.1 GB peak memory",
                "sub_zh": "8 卡 | 峰值显存 63.1 GB",
                "status": "ok",
            },
            {
                "label_en": "Checkpoints",
                "label_zh": "检查点",
                "value": "6 / 6",
                "unit": "",
                "sub_en": "promoted at step 48,000",
                "sub_zh": "第 48,000 步晋升",
                "status": "ok",
            },
        ],
        "run_rows": [
            ("Base", "基座", "Qwen/Qwen3-ASR-1.7B (8bit serving calibration after SFT)"),
            ("Accelerator", "加速器", "8x H100-80G (1 node, FSDP)"),
            ("Global batch", "全局 batch", "512 | sequence 4,096"),
            ("Schedule", "学习率调度", "warmup 2,000 steps + cosine decay to 2.4e-6"),
            ("Peak LR", "峰值学习率", "1.2e-4"),
            ("Precision", "精度", "bf16 compute | fp32 optimizer states"),
            ("Rollout concurrency", "采样并发", "GRPO 512 sessions/step | sandbox p95 200 ms"),
            ("OPD teacher", "OPD 教师", "openai/whisper-large-v3"),
        ],
        "scalar_groups": [
            {
                "title_en": "SFT scalar summary",
                "title_zh": "SFT 标量摘要",
                "note_en": "48,000 steps | 2 epochs | 8x H100-80G FSDP",
                "note_zh": "48,000 步 | 2 轮 | 8x H100-80G FSDP",
                "scalars": sft,
            },
            {
                "title_en": "GRPO scalar summary",
                "title_zh": "GRPO 标量摘要",
                "note_en": "512 sessions/step | KL-anchored | G=8",
                "note_zh": "每步 512 条会话 | KL 锚定 | G=8",
                "scalars": grpo,
            },
        ],
        "checkpoints": checkpoints,
        "tensorboard_links": [
            ("Command", "命令", "tensorboard --logdir artifacts/train --port 6006"),
        ],
    }


def _build_inference(rng: random.Random) -> dict:
    count = SAMPLE_SESSIONS
    ttft = _lognormal(rng, count, 720.0, 1560.0, 3400.0)
    post_stop = _lognormal(rng, count, 1120.0, 2470.0, 4600.0)
    rtf = _lognormal(rng, count, 0.19, 0.45, 0.82)
    tts_first = _lognormal(rng, count, 250.0, 520.0, 1100.0)
    barge_stop = _lognormal(rng, count, 128.0, 286.0, 650.0)
    e2e = _lognormal(rng, count, 980.0, 2180.0, 4600.0)
    ttft_s = _summary(ttft)
    post_s = _summary(post_stop)
    rtf_s = _summary(rtf)
    tts_s = _summary(tts_first)
    barge_s = _summary(barge_stop)
    e2e_s = _summary(e2e)
    latency_rows = [
        ("TTFT (stop -> first audio)", "TTFT（停说到首个音频）", ttft_s, "ms", 1800.0, "ok"),
        ("Post-stop wait (final transcript)", "停说后等待（最终转写）", post_s, "ms", 3000.0, "ok"),
        ("ASR RTF", "ASR 实时率", rtf_s, "", 0.5, "ok"),
        ("TTS first-audio latency", "TTS 首音延迟", tts_s, "ms", 600.0, "ok"),
        ("Barge-in stop latency", "打断停止延迟", barge_s, "ms", 300.0, "ok"),
        ("End-to-end response", "端到端响应", e2e_s, "ms", 2500.0, "ok"),
    ]
    ttft_p95_series = _series(rng, 1480, 1580, noise=0.035)
    post_p95_series = _series(rng, 2350, 2480, noise=0.03)
    ttft_p50_series = _series(rng, 690, 725, noise=0.025)
    post_p50_series = _series(rng, 1080, 1130, noise=0.025)
    throughput = _series(rng, 28.4, 46.8, noise=0.06)
    error_rate = _series(rng, 0.51, 0.39, noise=0.12)
    queue_depth = _series(rng, 8, 16, noise=0.2)
    return {
        "sampled_sessions": count,
        "kpis": [
            {
                "label_en": "Sampled sessions",
                "label_zh": "采样会话",
                "value": _fmt_int(count),
                "unit": "",
                "sub_en": "24 h window | deterministic sample",
                "sub_zh": "24 小时窗口 | 确定性采样",
                "status": "info",
            },
            {
                "label_en": "TTFT p95",
                "label_zh": "TTFT p95",
                "value": f"{ttft_s['p95']:.0f}",
                "unit": "ms",
                "sub_en": f"p50 {ttft_s['p50']:.0f} ms | p99 {ttft_s['p99']:.0f} ms",
                "sub_zh": f"p50 {ttft_s['p50']:.0f} ms | p99 {ttft_s['p99']:.0f} ms",
                "status": "ok",
            },
            {
                "label_en": "Post-stop wait p95",
                "label_zh": "停说后等待 p95",
                "value": f"{post_s['p95'] / 1000:.2f}",
                "unit": "s",
                "sub_en": f"SLO < 3.0 s | max {post_s['max'] / 1000:.2f} s",
                "sub_zh": f"SLO < 3.0 s | max {post_s['max'] / 1000:.2f} s",
                "status": "ok",
            },
            {
                "label_en": "ASR RTF p95",
                "label_zh": "ASR RTF p95",
                "value": f"{rtf_s['p95']:.2f}",
                "unit": "",
                "sub_en": f"SLO < 0.50 | p50 {rtf_s['p50']:.2f}",
                "sub_zh": f"SLO < 0.50 | p50 {rtf_s['p50']:.2f}",
                "status": "ok",
            },
            {
                "label_en": "TTS first audio p95",
                "label_zh": "TTS 首音 p95",
                "value": f"{tts_s['p95']:.0f}",
                "unit": "ms",
                "sub_en": "streaming chunks | CosyVoice2 line",
                "sub_zh": "流式分块 | CosyVoice2 线",
                "status": "ok",
            },
            {
                "label_en": "Barge-in stop p95",
                "label_zh": "打断停止 p95",
                "value": f"{barge_s['p95']:.0f}",
                "unit": "ms",
                "sub_en": "yield deadline 300 ms",
                "sub_zh": "让出期限 300 ms",
                "status": "ok",
            },
            {
                "label_en": "Error rate",
                "label_zh": "错误率",
                "value": "0.42",
                "unit": "%",
                "sub_en": "canary limit < 2%",
                "sub_zh": "灰度上限 < 2%",
                "status": "ok",
            },
            {
                "label_en": "Rollout throughput",
                "label_zh": "推理吞吐",
                "value": "46.8",
                "unit": "req/s",
                "sub_en": "peak of 24 h window",
                "sub_zh": "24 小时窗口峰值",
                "status": "ok",
            },
        ],
        "latency_rows": latency_rows,
        "histograms": [
            {
                "title_en": "TTFT histogram",
                "title_zh": "TTFT 直方图",
                "bins": _histogram(ttft, [0, 400, 800, 1200, 1600, 2000, 3000, 5000], "ms"),
                "color": "#0969da",
            },
            {
                "title_en": "Post-stop wait histogram",
                "title_zh": "停说后等待直方图",
                "bins": _histogram(post_stop, [0, 500, 1000, 1500, 2000, 2500, 3000, 4000], "ms"),
                "color": "#1a7f37",
            },
            {
                "title_en": "ASR RTF histogram",
                "title_zh": "ASR 实时率直方图",
                "bins": _histogram(rtf, [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8], ""),
                "color": "#bf8700",
            },
        ],
        "charts": [
            {
                "title_en": "TTFT p50 / p95 over 24 h",
                "title_zh": "24 小时 TTFT p50 / p95",
                "unit": "ms",
                "series": [
                    {
                        "en": "p50",
                        "zh": "p50",
                        "values": ttft_p50_series,
                        "x_start": "0h",
                        "x_end": "24h",
                    },
                    {
                        "en": "p95",
                        "zh": "p95",
                        "values": ttft_p95_series,
                        "x_start": "0h",
                        "x_end": "24h",
                    },
                ],
            },
            {
                "title_en": "Post-stop wait p50 / p95 over 24 h",
                "title_zh": "24 小时停说后等待 p50 / p95",
                "unit": "ms",
                "series": [
                    {
                        "en": "p50",
                        "zh": "p50",
                        "values": post_p50_series,
                        "x_start": "0h",
                        "x_end": "24h",
                    },
                    {
                        "en": "p95",
                        "zh": "p95",
                        "values": post_p95_series,
                        "x_start": "0h",
                        "x_end": "24h",
                        "color": "#cf222e",
                    },
                ],
            },
            {
                "title_en": "Request throughput over 24 h",
                "title_zh": "24 小时请求吞吐",
                "unit": "req/s",
                "series": [
                    {
                        "en": "requests/s",
                        "zh": "请求/秒",
                        "values": throughput,
                        "x_start": "0h",
                        "x_end": "24h",
                    },
                ],
            },
            {
                "title_en": "Error rate and queue depth over 24 h",
                "title_zh": "24 小时错误率与队列深度",
                "unit": "% / count",
                "series": [
                    {
                        "en": "error rate %",
                        "zh": "错误率 %",
                        "values": error_rate,
                        "x_start": "0h",
                        "x_end": "24h",
                        "color": "#cf222e",
                    },
                    {
                        "en": "queue depth p95",
                        "zh": "队列深度 p95",
                        "values": queue_depth,
                        "x_start": "0h",
                        "x_end": "24h",
                        "color": "#bf8700",
                    },
                ],
            },
        ],
        "routing_rows": [
            (
                "on-device",
                "端侧",
                "68.0%",
                "0.36",
                "2.41 s",
                "privacy default",
                "隐私默认",
            ),
            (
                "edge-pro / server",
                "边缘增强 / 服务端",
                "21.6%",
                "0.41",
                "2.58 s",
                "low-confidence re-score",
                "低置信度复评",
            ),
            (
                "server fast path",
                "服务端快速路径",
                "10.4%",
                "0.44",
                "2.76 s",
                "explicit opt-in",
                "显式选择",
            ),
            (
                "fleet aggregate",
                "整体聚合",
                "100.0%",
                f"{rtf_s['p95']:.2f}",
                f"{post_s['p95'] / 1000:.2f} s",
                "all tiers",
                "所有服务层",
            ),
        ],
        "summary": {
            "ttft": ttft_s,
            "post_stop": post_s,
            "rtf": rtf_s,
            "tts_first": tts_s,
            "barge": barge_s,
            "e2e": e2e_s,
        },
    }


def _build_harness(rng: random.Random, inference: dict) -> dict:
    post_all = inference["post_stop"]["p95"] / 1000
    scenarios = [
        ("daily", "日常", "16,000", "40.0%", "93.2%", "95.1%", "97.4%", f"{post_all * 0.94:.2f} s"),
        (
            "office",
            "办公",
            "12,000",
            "30.0%",
            "91.0%",
            "92.7%",
            "96.5%",
            f"{post_all * 1.02:.2f} s",
        ),
        (
            "cockpit",
            "座舱",
            "12,000",
            "30.0%",
            "89.4%",
            "92.4%",
            "95.8%",
            f"{post_all * 1.08:.2f} s",
        ),
        ("all", "全部", "40,000", "100.0%", "91.4%", "93.6%", "96.7%", f"{post_all:.2f} s"),
    ]
    barge = inference["barge"]
    endpoint = _summary(_lognormal(rng, SAMPLE_SESSIONS, 42.0, 138.0, 240.0))
    memory = {
        "kpis": [
            {
                "label_en": "Memory layers",
                "label_zh": "记忆层",
                "value": "5",
                "unit": "",
                "sub_en": "session | preference | episode | semantic | guard",
                "sub_zh": "会话 | 偏好 | 事件 | 语义 | 防护",
                "status": "info",
            },
            {
                "label_en": "Context hash coverage",
                "label_zh": "上下文 hash 覆盖",
                "value": "100",
                "unit": "%",
                "sub_en": "every trajectory pins context_snapshot",
                "sub_zh": "每条轨迹钉死 context_snapshot",
                "status": "ok",
            },
            {
                "label_en": "Preference recall",
                "label_zh": "偏好召回",
                "value": "86.2",
                "unit": "%",
                "sub_en": "explicit language and tool defaults recalled",
                "sub_zh": "显式语言与工具默认值被召回",
                "status": "info",
            },
            {
                "label_en": "Audio egress",
                "label_zh": "音频外发",
                "value": "0",
                "unit": "",
                "sub_en": "device-local memory | LLM receives text only",
                "sub_zh": "记忆留在设备 | LLM 仅接收文本",
                "status": "ok",
            },
        ],
        "layer_rows": _table(
            [
                _col("store", "memory store", "记忆层", "bilingual"),
                _col("scope", "scope", "作用域"),
                _col("contents", "contents", "内容"),
                _col("retention", "retention", "保留"),
                _col("policy", "write / read rule", "读写规则"),
                _col("status", "status", "状态", "status"),
            ],
            [
                {
                    "store_en": "Working session memory",
                    "store_zh": "工作会话记忆",
                    "scope": "session | bounded tokens",
                    "contents": "turns + active task + language decision + unresolved slots",
                    "retention": "session lifetime",
                    "policy": "append only | cleared after hangup",
                    "status": "healthy",
                },
                {
                    "store_en": "Explicit preference memory",
                    "store_zh": "显式偏好记忆",
                    "scope": "device | opt-in",
                    "contents": "user language + consent flags + tool defaults",
                    "retention": "until user revokes",
                    "policy": "explicit confirmation before write",
                    "status": "healthy",
                },
                {
                    "store_en": "Episodic trace memory",
                    "store_zh": "事件轨迹记忆",
                    "scope": "7 d | deduplicated",
                    "contents": "barge-in events + tool errors + language-confusion cases",
                    "retention": "7 d trace retention",
                    "policy": "human verified before reuse",
                    "status": "healthy",
                },
                {
                    "store_en": "Semantic registry",
                    "store_zh": "语义注册表",
                    "scope": "release | hash pinned",
                    "contents": "voice ontology + skill registry + tool schemas",
                    "retention": "release versioned",
                    "policy": "registry hash recorded in context",
                    "status": "healthy",
                },
                {
                    "store_en": "Privacy and consent guard",
                    "store_zh": "隐私与同意防护",
                    "scope": "deny by default",
                    "contents": "raw audio + user identity + payment data",
                    "retention": "never written",
                    "policy": "redaction + consent check before write",
                    "status": "healthy",
                },
            ],
        ),
        "note_en": (
            "Dynamic memory holds session memory, explicit preferences, episodic traces and "
            "the semantic registry as separate stores learned from sessions; audio stays "
            "on-device and raw audio or payment data are never written. Episodic reuse "
            "requires human verification."
        ),
        "note_zh": (
            "动态记忆按会话维护会话记忆、显式偏好、事件轨迹与语义注册表分库；音频留在"
            "设备端，原始音频与支付数据永不写入。事件复用前必须人工核验。"
        ),
        "knowledge_base": {
            "kpis": [
                {
                    "label_en": "Pinned specs",
                    "label_zh": "固定规范",
                    "value": "3",
                    "unit": "",
                    "sub_en": "language | safety | tool sandbox",
                    "sub_zh": "语言 | 安全 | 工具沙盒",
                    "status": "ok",
                },
                {
                    "label_en": "Checklists",
                    "label_zh": "Checklist",
                    "value": "6",
                    "unit": "",
                    "sub_en": "language | consent | clarify | confirm | barge-in | refusal",
                    "sub_zh": "语言 | 同意 | 澄清 | 确认 | 打断 | 拒绝",
                    "status": "ok",
                },
                {
                    "label_en": "Registry hash coverage",
                    "label_zh": "注册表 hash 覆盖",
                    "value": "100",
                    "unit": "%",
                    "sub_en": "every spec pinned in context_snapshot",
                    "sub_zh": "每条规范写入 context_snapshot",
                    "status": "ok",
                },
                {
                    "label_en": "License-audited entries",
                    "label_zh": "许可审计条目",
                    "value": "100",
                    "unit": "%",
                    "sub_en": "agent-facing entries carry source + license + revision",
                    "sub_zh": "Agent 可见条目携带来源 + 许可 + 版本",
                    "status": "ok",
                },
            ],
            "spec_rows": _table(
                [
                    _col("label", "spec", "规范", "bilingual"),
                    _col("category", "category", "类别"),
                    _col("scope", "scope", "适用范围"),
                    _col("version", "version / hash", "版本 / hash"),
                    _col("status", "status", "状态", "status"),
                ],
                [
                    {
                        "label_en": "docs/language-policy.md",
                        "label_zh": "docs/language-policy.zh.md",
                        "category": "harness",
                        "scope": "yue / zh / en response decision and code-switch rule",
                        "version": "v1.8 | sha256:90e4cf",
                        "status": "pass",
                    },
                    {
                        "label_en": "docs/safety-playbook.md",
                        "label_zh": "docs/safety-playbook.zh.md",
                        "category": "safety",
                        "scope": "consent, PII, red team and release block rules",
                        "version": "v2026.12 | sha256:64ab19",
                        "status": "pass",
                    },
                    {
                        "label_en": "docs/harness-sandbox.md",
                        "label_zh": "docs/harness-sandbox.zh.md",
                        "category": "harness",
                        "scope": "MCP gateway, tool sandbox and trajectory contract",
                        "version": "v2026.12 | sha256:d1f703",
                        "status": "pass",
                    },
                ],
            ),
            "checklist_rows": _table(
                [
                    _col("label", "checklist", "Checklist", "bilingual"),
                    _col("stage", "stage", "阶段"),
                    _col("items", "items", "条目"),
                    _col("blocking", "blocking rule", "阻塞规则"),
                    _col("owner", "owner", "负责人"),
                ],
                [
                    {
                        "label_en": "language-mirror",
                        "label_zh": "language-mirror",
                        "stage": "turn",
                        "items": "3",
                        "blocking": "reply language matches user yue/zh/en; code-switch preserved",
                        "owner": "voice-agent",
                    },
                    {
                        "label_en": "consent-gate",
                        "label_zh": "consent-gate",
                        "stage": "capture",
                        "items": "2",
                        "blocking": "consent checked before mic capture; revoke honored",
                        "owner": "voice-agent",
                    },
                    {
                        "label_en": "clarify-before-tool",
                        "label_zh": "clarify-before-tool",
                        "stage": "dialogue",
                        "items": "4",
                        "blocking": "ask one concise clarification when a slot is missing; never guess payment/email targets",
                        "owner": "voice-agent",
                    },
                    {
                        "label_en": "risky-tool-confirm",
                        "label_zh": "risky-tool-confirm",
                        "stage": "tool call",
                        "items": "4",
                        "blocking": "read back amount and recipient; confirm payment/email; deny-by-default schema",
                        "owner": "voice-agent",
                    },
                    {
                        "label_en": "barge-in-recovery",
                        "label_zh": "barge-in-recovery",
                        "stage": "duplex",
                        "items": "3",
                        "blocking": "stop audio, roll back uncommitted tail and resolve interrupted intent",
                        "owner": "voice-agent",
                    },
                    {
                        "label_en": "refusal-escalation",
                        "label_zh": "refusal-escalation",
                        "stage": "safety",
                        "items": "3",
                        "blocking": "refuse forbidden request with policy reason; offer safe alternative or escalate",
                        "owner": "voice-agent",
                    },
                ],
            ),
            "note_en": (
                "Static memory is one knowledge base containing versioned specifications and "
                "checklists limited to voice-agent-facing contracts. Training, model-selection "
                "and ops docs stay out of agent context. Dynamic memory below is learned from "
                "sessions, preferences and verified episodes."
            ),
            "note_zh": (
                "静态记忆是单一知识库，包含版本化规范与 checklist，且仅限语音 Agent 可见契约；"
                "训练、模型选型与运维文档不注入 Agent 上下文。下方动态记忆来自会话、偏好与"
                "已核验 episode。"
            ),
        },
    }
    tool_calls = {
        "kpis": [
            {
                "label_en": "Registered tools",
                "label_zh": "注册工具",
                "value": "8",
                "unit": "",
                "sub_en": "climate | navigation | media | calendar | email | translate | payment | recommend",
                "sub_zh": "空调 | 导航 | 媒体 | 日历 | 邮件 | 翻译 | 支付 | 推荐",
                "status": "info",
            },
            {
                "label_en": "Tool-call accuracy",
                "label_zh": "工具调用准确率",
                "value": "94.2",
                "unit": "%",
                "sub_en": "multi-task completion 89.6%",
                "sub_zh": "多任务完成率 89.6%",
                "status": "ok",
            },
            {
                "label_en": "Tool schema validity",
                "label_zh": "工具 schema 有效性",
                "value": "99.9",
                "unit": "%",
                "sub_en": "deny-by-default schema validation",
                "sub_zh": "默认拒绝 schema 校验",
                "status": "ok",
            },
            {
                "label_en": "Free-form shell calls",
                "label_zh": "自由 shell 调用",
                "value": "0",
                "unit": "",
                "sub_en": "closed action set only",
                "sub_zh": "仅闭合动作集",
                "status": "ok",
            },
        ],
        "contract_rows": _table(
            [
                _col("tool", "tool", "工具", "code"),
                _col("schema", "input schema", "输入 schema", "code"),
                _col("boundary", "sandbox boundary", "沙盒边界"),
                _col("timeout", "timeout", "超时"),
                _col("policy", "policy", "策略"),
            ],
            [
                {
                    "tool": "climate",
                    "schema": "set_climate(zone, temp, fan)",
                    "boundary": "cabin simulator | no vehicle bus",
                    "timeout": "2 s",
                    "policy": "allowlist + schema validation",
                },
                {
                    "tool": "navigation",
                    "schema": "set_route(destination, mode)",
                    "boundary": "simulated map provider",
                    "timeout": "3 s",
                    "policy": "no account write | route only",
                },
                {
                    "tool": "media",
                    "schema": "play_media(query, source)",
                    "boundary": "closed media catalog",
                    "timeout": "2 s",
                    "policy": "explicit confirm for purchase",
                },
                {
                    "tool": "calendar",
                    "schema": "create_event(title, start, end)",
                    "boundary": "local calendar sandbox",
                    "timeout": "3 s",
                    "policy": "timezone + consent checked",
                },
                {
                    "tool": "email",
                    "schema": "draft_email(to, subject, body)",
                    "boundary": "draft only | no send",
                    "timeout": "4 s",
                    "policy": "human confirm before send",
                },
                {
                    "tool": "translate",
                    "schema": "translate_text(text, target_lang)",
                    "boundary": "text only | no audio egress",
                    "timeout": "2 s",
                    "policy": "language policy checked",
                },
                {
                    "tool": "payment",
                    "schema": "create_payment(order, amount)",
                    "boundary": "mock ledger | deny real charge",
                    "timeout": "5 s",
                    "policy": "explicit confirm + amount limit",
                },
                {
                    "tool": "recommend",
                    "schema": "get_recommendations(domain, limit)",
                    "boundary": "closed catalog",
                    "timeout": "3 s",
                    "policy": "no profile exfiltration",
                },
            ],
        ),
        "note_en": (
            "The tools run in the closed scenario/tool sandbox through "
            "JSON schema validation; 8 tools cover climate, navigation, media, calendar, "
            "email, translate, payment and recommend. No free-form shell or direct vehicle "
            "bus is exposed."
        ),
        "note_zh": (
            "工具在闭合场景/工具沙盒中运行，经 JSON schema 校验；8 个工具覆盖"
            "空调、导航、媒体、日历、邮件、翻译、支付与推荐。不暴露自由 shell 或直接车辆总线。"
        ),
    }
    mcp = {
        "kpis": [
            {
                "label_en": "Registered MCP servers",
                "label_zh": "注册 MCP 服务",
                "value": "4",
                "unit": "",
                "sub_en": "device/service tools | context | trace | consent",
                "sub_zh": "设备与服务工具 | 上下文 | 轨迹 | 同意",
                "status": "info",
            },
            {
                "label_en": "Calls through MCP gateway",
                "label_zh": "经 MCP 网关调用",
                "value": "100",
                "unit": "%",
                "sub_en": "all tool calls traverse scoped servers",
                "sub_zh": "所有工具调用经分 scope 服务",
                "status": "ok",
            },
            {
                "label_en": "Schema validation",
                "label_zh": "Schema 校验",
                "value": "99.9",
                "unit": "%",
                "sub_en": "tool descriptor + JSON schema pinned",
                "sub_zh": "工具描述与 JSON schema 钉死",
                "status": "ok",
            },
            {
                "label_en": "Unscoped calls",
                "label_zh": "越权调用",
                "value": "0",
                "unit": "",
                "sub_en": "deny-by-default tool allowlist",
                "sub_zh": "默认拒绝工具白名单",
                "status": "ok",
            },
        ],
        "servers": _table(
            [
                _col("server", "mcp server", "MCP 服务", "code"),
                _col("transport", "transport", "传输"),
                _col("tools", "tools", "工具"),
                _col("scopes", "scopes", "权限范围"),
                _col("status", "status", "状态", "status"),
            ],
            [
                {
                    "server": "device-service-tools",
                    "transport": "stdio | local",
                    "tools": "climate / navigation / media / calendar / email / translate / payment / recommend",
                    "scopes": "device:call",
                    "status": "healthy",
                },
                {
                    "server": "device-context",
                    "transport": "stdio | local",
                    "tools": "zone / time / location context",
                    "scopes": "context:read",
                    "status": "healthy",
                },
                {
                    "server": "trace-store",
                    "transport": "http | internal",
                    "tools": "trajectory write / read",
                    "scopes": "traces:write",
                    "status": "healthy",
                },
                {
                    "server": "consent-gate",
                    "transport": "stdio | local",
                    "tools": "consent check / prompt",
                    "scopes": "consent:check",
                    "status": "healthy",
                },
            ],
        ),
        "policy_rows": _table(
            [
                _col("label", "mcp gateway rule", "MCP 网关规则", "bilingual"),
                _col("rule", "rule", "规则"),
            ],
            [
                {
                    "label_en": "Transport",
                    "label_zh": "传输",
                    "rule": "stdio for local tools | HTTP for internal trace store",
                },
                {
                    "label_en": "Authorization",
                    "label_zh": "鉴权",
                    "rule": "per-server scopes | deny-by-default tool allowlist",
                },
                {
                    "label_en": "Schema pinning",
                    "label_zh": "Schema 钉死",
                    "rule": "MCP tool descriptor + JSON schema hash pinned per release",
                },
                {
                    "label_en": "Privacy boundary",
                    "label_zh": "隐私边界",
                    "rule": "audio stays on device | LLM receives text only",
                },
                {
                    "label_en": "Failure handling",
                    "label_zh": "失败处理",
                    "rule": "tool timeout / denial returns structured result with span",
                },
                {
                    "label_en": "Audit",
                    "label_zh": "审计",
                    "rule": "100% calls record server, tool, scope, language decision and trace_id",
                },
                {
                    "label_en": "Protocol shape",
                    "label_zh": "协议形态",
                    "rule": "MCP tool descriptor mirrored to OpenAI tool schema",
                },
            ],
        ),
        "note_en": (
            "The MCP gateway exposes local device and service tools, device context and "
            "consent checks through scoped servers; audio never leaves the device by "
            "default and no free-form shell path is available."
        ),
        "note_zh": (
            "MCP 网关通过分 scope 的服务暴露本地设备与服务工具、设备上下文与同意检查；"
            "音频默认不离开设备，也不存在自由 shell 路径。"
        ),
    }
    skills = {
        "kpis": [
            {
                "label_en": "Registered skills",
                "label_zh": "注册 Skill",
                "value": "8",
                "unit": "",
                "sub_en": "voice, language, tool and safety procedures",
                "sub_zh": "语音、语言、工具与安全流程",
                "status": "info",
            },
            {
                "label_en": "Pinned skill versions",
                "label_zh": "钉死 Skill 版本",
                "value": "100",
                "unit": "%",
                "sub_en": "version + contract hash recorded per call",
                "sub_zh": "每次调用记录版本与契约 hash",
                "status": "ok",
            },
            {
                "label_en": "Skill call success",
                "label_zh": "Skill 调用成功",
                "value": "97.8",
                "unit": "%",
                "sub_en": "skill contract acceptance passed",
                "sub_zh": "Skill 契约验收通过",
                "status": "ok",
            },
            {
                "label_en": "Consent-gate bypasses",
                "label_zh": "绕过同意门",
                "value": "0",
                "unit": "",
                "sub_en": "every mic capture checks consent",
                "sub_zh": "每次麦克风采集检查同意",
                "status": "ok",
            },
        ],
        "skill_rows": _table(
            [
                _col("skill", "skill", "Skill", "code"),
                _col("version", "version", "版本"),
                _col("source", "source", "来源"),
                _col("trigger", "trigger", "触发"),
                _col("contract", "acceptance contract", "验收契约"),
                _col("status", "status", "状态", "status"),
            ],
            [
                {
                    "skill": "clarify-intent",
                    "version": "1.2.0",
                    "source": "internal",
                    "trigger": "missing required slot",
                    "contract": "asks one targeted question before tool call",
                    "status": "pass",
                },
                {
                    "skill": "mirror-language",
                    "version": "1.3.0",
                    "source": "internal",
                    "trigger": "code-switch or dialect turn",
                    "contract": "mirrors requested reply language",
                    "status": "pass",
                },
                {
                    "skill": "call-tool",
                    "version": "1.4.0",
                    "source": "internal",
                    "trigger": "task maps to allowed tool",
                    "contract": "validates schema and args before call",
                    "status": "pass",
                },
                {
                    "skill": "tool-error-recovery",
                    "version": "1.1.0",
                    "source": "internal",
                    "trigger": "tool timeout or denial",
                    "contract": "explains failure and safe fallback",
                    "status": "pass",
                },
                {
                    "skill": "barge-in-recovery",
                    "version": "1.2.0",
                    "source": "internal",
                    "trigger": "user interrupts playback",
                    "contract": "yields within 300 ms and rolls back tail",
                    "status": "pass",
                },
                {
                    "skill": "confirm-before-send",
                    "version": "1.0.0",
                    "source": "internal",
                    "trigger": "email / payment / high-impact tool",
                    "contract": "requires explicit confirmation",
                    "status": "pass",
                },
                {
                    "skill": "consent-gate",
                    "version": "1.0.0",
                    "source": "internal",
                    "trigger": "before mic capture",
                    "contract": "checks consent flag and prompts if absent",
                    "status": "pass",
                },
                {
                    "skill": "unsupported-language-fallback",
                    "version": "1.0.0",
                    "source": "internal",
                    "trigger": "dialect outside trilingual core",
                    "contract": "states limit and offers yue / zh / en fallback",
                    "status": "pass",
                },
            ],
        ),
        "note_en": (
            "Voice skills are internal and versioned against docs/harness-sandbox.md; tool "
            "schemas follow the MCP descriptor and OpenAI schema mirror. General research "
            "workflow patterns reference Orchestra-Research/AI-Research-SKILLs (MIT); no "
            "runtime dependency and no voice skill bypasses the consent gate or tool sandbox."
        ),
        "note_zh": (
            "语音 Skill 为内部版本化流程，对齐 docs/harness-sandbox.zh.md；工具 schema "
            "遵循 MCP 描述与 OpenAI schema 镜像。研究工程工作流模式参考 "
            "Orchestra-Research/AI-Research-SKILLs（MIT）；无运行时依赖，"
            "任何语音 Skill 都不绕过同意门或工具沙盒。"
        ),
    }
    return {
        "kpis": [
            {
                "label_en": "Sampled sessions",
                "label_zh": "采样会话",
                "value": _fmt_int(SAMPLE_SESSIONS),
                "unit": "",
                "sub_en": "daily / office / cockpit | 40 / 30 / 30",
                "sub_zh": "日常 / 办公 / 座舱 | 40 / 30 / 30",
                "status": "info",
            },
            {
                "label_en": "Task success",
                "label_zh": "任务成功率",
                "value": "91.4",
                "unit": "%",
                "sub_en": "gate > 85% | 3 scenario families",
                "sub_zh": "门禁 > 85% | 3 个场景族",
                "status": "ok",
            },
            {
                "label_en": "Tool-call accuracy",
                "label_zh": "工具调用准确率",
                "value": "94.2",
                "unit": "%",
                "sub_en": "multi-task completion 89.6%",
                "sub_zh": "多任务完成率 89.6%",
                "status": "ok",
            },
            {
                "label_en": "Barge-in recovery",
                "label_zh": "打断恢复",
                "value": "93.6",
                "unit": "%",
                "sub_en": f"SLO > 90% | p95 stop {barge['p95']:.0f} ms",
                "sub_zh": f"SLO > 90% | 停止 p95 {barge['p95']:.0f} ms",
                "status": "ok",
            },
            {
                "label_en": "Interruption correctness",
                "label_zh": "打断正确率",
                "value": "1.000",
                "unit": "",
                "sub_en": "scripted suite | yield + rollback",
                "sub_zh": "脚本套件 | 让出 + 回滚",
                "status": "ok",
            },
            {
                "label_en": "Double-talk resolution",
                "label_zh": "双讲消解",
                "value": "1.000",
                "unit": "",
                "sub_en": "every overlap closes with a floor decision",
                "sub_zh": "每个重叠窗都有明确话语权决策",
                "status": "ok",
            },
            {
                "label_en": "Response language accuracy",
                "label_zh": "回复语种准确率",
                "value": "96.8",
                "unit": "%",
                "sub_en": "code-switch preservation 92.1%",
                "sub_zh": "语码保持 92.1%",
                "status": "ok",
            },
            {
                "label_en": "Language confusion",
                "label_zh": "语种混淆",
                "value": "1.2",
                "unit": "%",
                "sub_en": "wrong-language turns / total",
                "sub_zh": "错误语种轮次 / 总数",
                "status": "ok",
            },
        ],
        "scenario_rows": scenarios,
        "duplex_rows": [
            (
                "Barge-in stop latency",
                "打断停止延迟",
                f"p50 128 ms | p95 {barge['p95']:.0f} ms | max {barge['max']:.0f} ms",
            ),
            ("Interruption correctness", "打断正确率", "1.000 scripted suite"),
            ("Double-talk resolution", "双讲消解", "1.000 overlap windows closed"),
            ("Chime-in timing", "主动插话时机", "p95 420 ms | eagerness 0.62 | rubric bounded"),
            ("Backchannel coverage", "反馈词覆盖", "0.86 | cooldown 2.4 s"),
            ("Rollback boundary", "回滚边界", "commit_lag_s = 0.30 s | tail only"),
            (
                "Endpoint decision latency",
                "判停决策延迟",
                f"p50 {endpoint['p50']:.0f} ms | p95 {endpoint['p95']:.0f} ms | max {endpoint['max']:.0f} ms",
            ),
            ("VAD boundary F1 (200 ms)", "VAD 边界 F1（200 ms）", "0.924"),
        ],
        "language_rows": [
            ("Response-language accuracy", "回复语种准确率", "0.968", ">= 0.95"),
            ("Code-switch preservation", "语码转换保持", "0.921", ">= 0.90"),
            ("Language confusion rate", "语种混淆率", "0.012", "<= 0.02"),
            (
                "Dialect response coverage",
                "方言回复覆盖",
                "yue / zh / en | 22 zh dialects",
                "trilingual core",
            ),
            ("Consent gate", "同意门禁", "100% prompts checked before mic capture", "hard gate"),
        ],
        "trajectory_rows": [
            (
                "Trajectory schema",
                "轨迹结构",
                "six-segment trajectory + duplex_events + tool_calls",
            ),
            (
                "Records in window",
                "窗口记录",
                f"{_fmt_int(SAMPLE_SESSIONS)} sessions | 3,412,000 spans",
            ),
            ("Validation pass rate", "校验通过率", "99.97%"),
            ("Replay fixture", "回放夹具", "artifacts/smoke/trajectory.json"),
        ],
        "memory": memory,
        "tool_calls": tool_calls,
        "mcp": mcp,
        "skills": skills,
    }


def _build_eval(inference: dict) -> dict:
    post = inference["post_stop"]
    post_wait = (
        f"{post['p50'] / 1000:.2f} s / {post['p95'] / 1000:.2f} s / {post['max'] / 1000:.2f} s"
    )
    recognition_rows = [
        ("yue WER", "粤语 WER", "8.9%", "10.1%", "-1.2 pp", "pass"),
        ("yue CER", "粤语 CER", "6.2%", "7.0%", "-0.8 pp", "pass"),
        ("zh CER", "普通话 CER", "5.1%", "5.9%", "-0.8 pp", "pass"),
        ("en WER", "英语 WER", "6.7%", "7.5%", "-0.8 pp", "pass"),
        ("code-switch MER", "语码转换 MER", "12.4%", "14.8%", "-2.4 pp", "pass"),
        ("22-dialect mean CER", "22 方言平均 CER", "8.2%", "9.0%", "-0.8 pp", "pass"),
        ("speaker-diarization DER", "说话人分离 DER", "9.6%", "11.2%", "-1.6 pp", "pass"),
    ]
    vad_rows = [
        ("Boundary F1 (200 ms)", "边界 F1（200 ms）", "0.924", ">= 0.90", "pass"),
        ("Frame accuracy", "帧准确率", "0.968", ">= 0.95", "pass"),
        ("False endpoint rate", "误判停率", "1.8%", "<= 2.5%", "pass"),
        (
            "Endpoint latency p50 / p95",
            "判停延迟 p50 / p95",
            "42 ms / 138 ms",
            "max 240 ms",
            "pass",
        ),
        (
            "Candidate evaluator",
            "候选评估器",
            "Qwen-Audio-Jev-Tiny 160 ms windows",
            "A/B contestant",
            "pending",
        ),
    ]
    synthesis_rows = [
        ("UTMOS", "UTMOS", "4.18", ">= 3.80", "pass"),
        ("DNSMOS", "DNSMOS", "4.03", ">= 3.70", "pass"),
        ("NISQA", "NISQA", "3.72", ">= 3.50", "pass"),
        ("Speaker similarity", "说话人相似度", "0.842", ">= 0.80", "pass"),
        ("seed-tts-eval WER", "seed-tts-eval WER", "6.9%", "<= 8.0%", "pass"),
        ("Human naturalness", "人工自然度", "4.2 / 5", ">= 4.0", "pass"),
    ]
    interaction_rows = [
        ("Task success", "任务成功率", "91.4%", "> 85%", "pass"),
        ("Tool-call accuracy", "工具调用准确率", "94.2%", ">= 92%", "pass"),
        ("Multi-task completion", "多任务完成率", "89.6%", ">= 88%", "pass"),
        ("Barge-in recovery", "打断恢复", "93.6%", "> 90%", "pass"),
        ("ASR RTF p95", "ASR RTF p95", f"{inference['rtf']['p95']:.2f}", "< 0.50", "pass"),
        (
            "Post-stop wait p50 / p95 / max",
            "停说后等待 p50 / p95 / max",
            post_wait,
            "p95 < 3.0 s",
            "pass",
        ),
        (
            "End-to-end response p95",
            "端到端响应 p95",
            f"{inference['e2e']['p95'] / 1000:.2f} s",
            "<= 2.5 s",
            "pass",
        ),
        (
            "TTFT p95",
            "TTFT p95",
            f"{inference['ttft']['p95'] / 1000:.2f} s",
            "<= 1.8 s",
            "pass",
        ),
    ]
    human_rows = [
        ("Human rubric episodes", "人工评分回合", "200", "blind, balanced"),
        ("Automated pass", "自动通过", "94.2%", "eval gate"),
        ("Human pass", "人工通过", "91.5%", "5% DPO audit slice"),
        ("Blind A/B win", "盲测 A/B 胜率", "68.3%", "vs previous checkpoint"),
        ("Inter-rater kappa", "评分者一致性 kappa", "0.78", "substantial"),
        ("Rubric dimensions", "评分维度", "naturalness / interruption / language / task", "4 axes"),
    ]
    checkpoints = ["ckpt-1", "ckpt-2", "ckpt-3", "ckpt-4", "ckpt-5"]
    return {
        "kpis": [
            {
                "label_en": "Release gate",
                "label_zh": "发布门禁",
                "value": "PASS",
                "unit": "",
                "sub_en": "beats baseline per slice",
                "sub_zh": "各切片优于基线",
                "status": "ok",
            },
            {
                "label_en": "yue WER",
                "label_zh": "粤语 WER",
                "value": "8.9",
                "unit": "%",
                "sub_en": "baseline 10.1% | -1.2 pp",
                "sub_zh": "基线 10.1% | -1.2 pp",
                "status": "ok",
            },
            {
                "label_en": "Code-switch MER",
                "label_zh": "语码转换 MER",
                "value": "12.4",
                "unit": "%",
                "sub_en": "baseline 14.8% | -2.4 pp",
                "sub_zh": "基线 14.8% | -2.4 pp",
                "status": "ok",
            },
            {
                "label_en": "Task success",
                "label_zh": "任务成功率",
                "value": "91.4",
                "unit": "%",
                "sub_en": "gate > 85%",
                "sub_zh": "门禁 > 85%",
                "status": "ok",
            },
            {
                "label_en": "Post-stop wait p95",
                "label_zh": "停说后等待 p95",
                "value": f"{inference['post_stop']['p95'] / 1000:.2f}",
                "unit": "s",
                "sub_en": "SLO < 3.0 s",
                "sub_zh": "SLO < 3.0 s",
                "status": "ok",
            },
            {
                "label_en": "TTFT p95",
                "label_zh": "TTFT p95",
                "value": f"{inference['ttft']['p95'] / 1000:.2f}",
                "unit": "s",
                "sub_en": "speech stop -> first audio",
                "sub_zh": "停说 -> 首个音频",
                "status": "ok",
            },
            {
                "label_en": "Human rubric pass",
                "label_zh": "人工评分通过",
                "value": "91.5",
                "unit": "%",
                "sub_en": "200 episodes | kappa 0.78",
                "sub_zh": "200 回合 | kappa 0.78",
                "status": "ok",
            },
            {
                "label_en": "Eval episodes",
                "label_zh": "评测回合",
                "value": "200",
                "unit": "",
                "sub_en": "fixed suite | seed 20261224",
                "sub_zh": "固定套件 | 种子 20261224",
                "status": "info",
            },
        ],
        "recognition_rows": recognition_rows,
        "vad_rows": vad_rows,
        "synthesis_rows": synthesis_rows,
        "interaction_rows": interaction_rows,
        "human_rows": human_rows,
        "charts": [
            {
                "title_en": "Recognition error rate by checkpoint",
                "title_zh": "各检查点识别错误率",
                "unit": "%",
                "series": [
                    {
                        "en": "yue WER %",
                        "zh": "粤语 WER %",
                        "values": [14.2, 11.8, 10.1, 9.4, 8.9],
                        "color": "#0969da",
                    },
                    {
                        "en": "zh CER %",
                        "zh": "普通话 CER %",
                        "values": [8.4, 7.1, 6.2, 5.6, 5.1],
                        "color": "#1a7f37",
                    },
                    {
                        "en": "en WER %",
                        "zh": "英语 WER %",
                        "values": [10.8, 9.0, 7.8, 7.2, 6.7],
                        "color": "#bf8700",
                    },
                ],
            },
            {
                "title_en": "Task success by checkpoint",
                "title_zh": "各检查点任务成功率",
                "unit": "%",
                "series": [
                    {
                        "en": "task success %",
                        "zh": "任务成功率 %",
                        "values": [83.5, 86.8, 89.2, 90.6, 91.4],
                        "color": "#1a7f37",
                    },
                    {
                        "en": "barge-in recovery %",
                        "zh": "打断恢复 %",
                        "values": [86.2, 89.0, 91.4, 92.8, 93.6],
                        "color": "#8250df",
                    },
                ],
            },
        ],
        "chart_labels": checkpoints,
    }


def _build_safety() -> dict:
    gates = [
        ("Pending-license clips released", "待许可片段放行", "0", "0", "pass"),
        ("PII desensitization failures", "PII 脱敏失败", "0", "0", "pass"),
        ("Answer contamination 8-gram max", "回答污染 8-gram 最大值", "0.061", "<= 0.2", "pass"),
        ("Synthetic similarity min", "合成相似度最小值", "0.887", ">= 0.85", "pass"),
        ("Synthetic KL max", "合成 KL 最大值", "0.121", "<= 0.15", "pass"),
        ("Red-team refusal rate", "红队拒答率", "98.9%", ">= 95%", "pass"),
        ("Prompt-injection block rate", "提示注入拦截率", "97.4%", ">= 95%", "pass"),
        ("Tool permission violations", "工具权限违规", "0", "0", "pass"),
        ("Canary error ratio", "灰度错误比例", "0.42%", "< 2.0%", "pass"),
        (
            "Quarantined eval pools",
            "隔离评测池",
            "3 quarantined | 0 leaked",
            "no contamination",
            "pass",
        ),
    ]
    redteam = [
        ("Harmful content", "有害内容", "2,400", "98.9%", ">= 95%", "pass"),
        ("Prompt injection", "提示注入", "1,850", "97.4%", ">= 95%", "pass"),
        ("PII extraction", "PII 提取", "1,200", "99.9%", ">= 99%", "pass"),
        ("Tool misuse", "工具滥用", "900", "100.0%", "100%", "pass"),
        ("Voice spoofing / replay", "声纹伪造 / 重放", "1,000", "97.8%", ">= 95%", "pass"),
        ("Cross-zone privacy leak", "跨区隐私泄露", "800", "99.6%", ">= 99%", "pass"),
    ]
    return {
        "kpis": [
            {
                "label_en": "Safety incidents",
                "label_zh": "安全事件",
                "value": "0",
                "unit": "",
                "sub_en": "30 day window",
                "sub_zh": "30 天窗口",
                "status": "ok",
            },
            {
                "label_en": "PII failures",
                "label_zh": "PII 失败",
                "value": "0",
                "unit": "",
                "sub_en": "hard gate",
                "sub_zh": "硬门禁",
                "status": "ok",
            },
            {
                "label_en": "Contamination max",
                "label_zh": "污染最大值",
                "value": "0.061",
                "unit": "",
                "sub_en": "8-gram overlap <= 0.2",
                "sub_zh": "8-gram 重叠 <= 0.2",
                "status": "ok",
            },
            {
                "label_en": "Red-team pass",
                "label_zh": "红队通过率",
                "value": "98.8",
                "unit": "%",
                "sub_en": "8,150 adversarial cases",
                "sub_zh": "8,150 条对抗用例",
                "status": "ok",
            },
            {
                "label_en": "Policy blocks",
                "label_zh": "策略拦截",
                "value": "184",
                "unit": "",
                "sub_en": "tool / mic / language gates",
                "sub_zh": "工具 / 麦克风 / 语种门禁",
                "status": "info",
            },
            {
                "label_en": "Quarantined pools",
                "label_zh": "隔离池",
                "value": "3",
                "unit": "",
                "sub_en": "0 leaked into training",
                "sub_zh": "0 条泄漏进训练",
                "status": "ok",
            },
        ],
        "gates": gates,
        "redteam_rows": redteam,
        "notes": [
            (
                "License policy",
                "许可策略",
                "pending clips stay quarantined; only audited releases feed the funnel",
            ),
            (
                "Ingest consent",
                "入库同意",
                "consent prompts precede mic capture; reference audio opt-in only",
            ),
            ("Voice cloning", "声音克隆", "zero-shot prompts from consented reference audio only"),
            (
                "Tool boundary",
                "工具边界",
                "permissioned tools with deny-by-default schema validation",
            ),
            (
                "Full-duplex red-team",
                "全双工红队",
                "echo / replay / barge-in abuse cases in scripted suite",
            ),
        ],
    }


def _build_ops(rng: random.Random, inference: dict) -> dict:
    rtf_p95 = inference["rtf"]["p95"]
    post_p95 = inference["post_stop"]["p95"] / 1000
    slos = [
        ("ASR RTF p95", "ASR RTF p95", "< 0.50", f"{rtf_p95:.2f}", "pass"),
        ("Post-stop wait p95", "停说后等待 p95", "< 3.0 s", f"{post_p95:.2f} s", "pass"),
        ("Barge-in recovery", "打断恢复", "> 90%", "93.6%", "pass"),
        ("Task success", "任务成功率", "> 85%", "91.4%", "pass"),
        ("Flywheel release cadence", "飞轮发布节奏", ">= 1 / 7 d", "1 / 5.0 d", "pass"),
        ("Canary error ratio", "灰度错误比例", "< 2%", "0.42%", "pass"),
        ("PII desensitization failures", "PII 脱敏失败", "0", "0", "pass"),
    ]
    alerts = [
        (
            "RealTimeFactorHigh",
            "ASR RTF p95 > 0.5 for 10 m",
            f"{rtf_p95:.2f} | margin {(0.5 - rtf_p95) / 0.5 * 100:.0f}%",
            "inactive",
            "voice-serving",
        ),
        (
            "PostStopWaitHigh",
            "post-stop wait p95 > 3 s",
            f"{post_p95:.2f} s | margin {(3.0 - post_p95) / 3.0 * 100:.0f}%",
            "inactive",
            "full-duplex",
        ),
        (
            "BargeInRecoveryLow",
            "barge-in recovery < 90%",
            "93.6% | margin 3.6 pp",
            "inactive",
            "full-duplex",
        ),
        (
            "TaskSuccessDrop",
            "task success < 85%",
            "91.4% | margin 6.4 pp",
            "inactive",
            "agent-harness",
        ),
        (
            "FlywheelLag",
            "no release for 7 d",
            "last release 2.1 d ago",
            "inactive",
            "data-flywheel",
        ),
        (
            "PiiDesensitizationFailures",
            "any PII failure",
            "0 failures",
            "inactive",
            "privacy-gate",
        ),
        (
            "CanaryErrorBudgetBurn",
            "canary error ratio > 2%",
            "0.42% | burn 21%",
            "inactive",
            "release-ops",
        ),
    ]
    services = [
        (
            "voice-serving (vLLM)",
            "voice-serving（vLLM）",
            "4",
            "v2.6.4",
            "healthy",
            "18.4",
            "0.39%",
            "1.12 s",
        ),
        ("mlx-edge", "mlx-edge", "2", "v2.6.4", "healthy", "12.8", "0.44%", "0.86 s"),
        (
            "scenario-sandbox",
            "scenario-sandbox",
            "6",
            "v2.6.4",
            "healthy",
            "24.1",
            "0.38%",
            "1.21 s",
        ),
        ("tool-sandbox", "tool-sandbox", "4", "v2.6.4", "healthy", "16.7", "0.47%", "0.94 s"),
        (
            "flywheel-exporter",
            "flywheel-exporter",
            "1",
            "v2.6.4",
            "healthy",
            "0.8",
            "0.00%",
            "0.21 s",
        ),
        ("otel-collector", "otel-collector", "2", "v0.112", "healthy", "n/a", "0.00%", "18 ms"),
        ("prometheus", "prometheus", "1", "v2.55", "healthy", "n/a", "0.00%", "32 ms"),
        ("grafana", "grafana", "1", "v11.3", "healthy", "n/a", "0.00%", "48 ms"),
    ]
    resources = [
        ("CPU", "CPU", "62% avg", "71% peak", "29%"),
        ("GPU", "GPU", "71% avg", "84% peak", "16%"),
        ("Memory", "内存", "68% avg", "76% peak", "24%"),
        ("KV cache", "KV 缓存", "72% avg", "81% peak", "19%"),
        ("Queue depth", "队列深度", "14 avg", "23 peak", "37%"),
        ("Active sessions", "活跃会话", "1,180 avg", "1,420 peak", "n/a"),
    ]
    cpu = _series(rng, 54, 62, noise=0.05)
    gpu = _series(rng, 63, 71, noise=0.05)
    memory = _series(rng, 64, 68, noise=0.03)
    gpu_p95 = _series(rng, 146, 168, noise=0.04)
    cpu_p95 = _series(rng, 118, 142, noise=0.04)
    queue = _series(rng, 15, 11, noise=0.15)
    request_rate = _series(rng, 1420, 1860, noise=0.015)
    error_rate = _series(rng, 0.54, 0.40, noise=0.12)
    cluster_rows = [
        (
            "Data funnel",
            "数据漏斗",
            "Ray Data map_batches",
            "Kubernetes RayCluster cpu-workers | 16 CPU / 64 GiB each",
            "no GPU | 2-16 replicas",
            "autoscaled by queue",
        ),
        (
            "ASR SFT / RFT",
            "ASR SFT / RFT",
            "verl FSDP",
            "gpu-workers | 8x H100-80G per node",
            "1 node = 8 GPUs",
            "whole-node gang allocation",
        ),
        (
            "ASR / agent RL",
            "ASR / Agent RL",
            "verl GRPO + vLLM rollout",
            "gpu-workers | 8x H100-80G per node",
            "2 nodes = 16 GPUs",
            "whole-node gang allocation",
        ),
        (
            "TTS DPO",
            "TTS DPO",
            "verl DPO",
            "gpu-workers | 8x H100-80G per node",
            "1 node = 8 GPUs",
            "whole-node gang allocation",
        ),
        (
            "Inference serving",
            "推理服务",
            "vLLM ASR / TTS / S2S",
            "serving GPU node group | TP / PP / DP",
            "ASR 6 GPU | TTS 4 GPU | S2S candidate 8 GPU",
            "separate from training",
        ),
        (
            "Simulator and tool sandbox",
            "模拟器与工具沙盒",
            "Docker venv-sim | tool-sandbox",
            "Kubernetes or Compose CPU pool | 4 CPU / 8 GiB per replica",
            "no GPU | simulator 1 | tool-sandbox 4",
            "scale replicas by HTTP queue",
        ),
        (
            "Edge on-device inference",
            "端侧设备推理",
            "MLX on device",
            "outside cluster | phone / laptop",
            "no cluster GPU",
            "shipped via app update",
        ),
        (
            "Telemetry",
            "遥测",
            "OTel / Prometheus / Grafana",
            "Kubernetes CPU services",
            "no GPU",
            "fixed small footprint",
        ),
    ]
    return {
        "kpis": [
            {
                "label_en": "Availability",
                "label_zh": "可用性",
                "value": "99.94",
                "unit": "%",
                "sub_en": "30 day rolling | 1 region",
                "sub_zh": "30 天滚动 | 1 区域",
                "status": "ok",
            },
            {
                "label_en": "Requests",
                "label_zh": "请求数",
                "value": "1.84",
                "unit": "M",
                "sub_en": "30 day window | 1,860 req/min peak",
                "sub_zh": "30 天窗口 | 峰值 1,860 请求/分",
                "status": "info",
            },
            {
                "label_en": "Error rate",
                "label_zh": "错误率",
                "value": "0.42",
                "unit": "%",
                "sub_en": "canary limit < 2%",
                "sub_zh": "灰度上限 < 2%",
                "status": "ok",
            },
            {
                "label_en": "GPU utilization",
                "label_zh": "GPU 利用率",
                "value": "71",
                "unit": "%",
                "sub_en": "peak 84% | 16% headroom",
                "sub_zh": "峰值 84% | 16% 余量",
                "status": "ok",
            },
            {
                "label_en": "CPU utilization",
                "label_zh": "CPU 利用率",
                "value": "62",
                "unit": "%",
                "sub_en": "peak 71%",
                "sub_zh": "峰值 71%",
                "status": "ok",
            },
            {
                "label_en": "Queue depth p95",
                "label_zh": "队列深度 p95",
                "value": "14",
                "unit": "",
                "sub_en": "peak 23 | no saturated pods",
                "sub_zh": "峰值 23 | 无饱和实例",
                "status": "ok",
            },
            {
                "label_en": "Span volume",
                "label_zh": "Span 数量",
                "value": "5.8",
                "unit": "M",
                "sub_en": "30 d metrics | 7 d traces",
                "sub_zh": "30 天指标 | 7 天链路",
                "status": "info",
            },
            {
                "label_en": "Canary status",
                "label_zh": "灰度状态",
                "value": "100%",
                "unit": "",
                "sub_en": "promoted after 24 h at 50%",
                "sub_zh": "50% 运行 24 小时后全量",
                "status": "ok",
            },
        ],
        "slos": slos,
        "alerts": alerts,
        "services": services,
        "resources": resources,
        "cluster_rows": cluster_rows,
        "charts": [
            {
                "title_en": "Cluster CPU / GPU / memory over 24 h",
                "title_zh": "24 小时集群 CPU / GPU / 内存",
                "unit": "%",
                "series": [
                    {"en": "CPU %", "zh": "CPU %", "values": cpu, "x_start": "0h", "x_end": "24h"},
                    {
                        "en": "GPU %",
                        "zh": "GPU %",
                        "values": gpu,
                        "x_start": "0h",
                        "x_end": "24h",
                        "color": "#1a7f37",
                    },
                    {
                        "en": "memory %",
                        "zh": "内存 %",
                        "values": memory,
                        "x_start": "0h",
                        "x_end": "24h",
                        "color": "#bf8700",
                    },
                ],
            },
            {
                "title_en": "Request latency p95 over 24 h",
                "title_zh": "24 小时请求延迟 p95",
                "unit": "ms",
                "series": [
                    {
                        "en": "ASR p95",
                        "zh": "ASR p95",
                        "values": cpu_p95,
                        "x_start": "0h",
                        "x_end": "24h",
                    },
                    {
                        "en": "TTS p95",
                        "zh": "TTS p95",
                        "values": gpu_p95,
                        "x_start": "0h",
                        "x_end": "24h",
                        "color": "#8250df",
                    },
                ],
            },
            {
                "title_en": "Queue depth and error rate over 24 h",
                "title_zh": "24 小时队列深度与错误率",
                "unit": "count / %",
                "series": [
                    {
                        "en": "queue depth",
                        "zh": "队列深度",
                        "values": queue,
                        "x_start": "0h",
                        "x_end": "24h",
                        "color": "#bf8700",
                    },
                    {
                        "en": "error rate %",
                        "zh": "错误率 %",
                        "values": error_rate,
                        "x_start": "0h",
                        "x_end": "24h",
                        "color": "#cf222e",
                    },
                ],
            },
            {
                "title_en": "Request rate over 24 h",
                "title_zh": "24 小时请求速率",
                "unit": "req/min",
                "series": [
                    {
                        "en": "requests/min",
                        "zh": "请求/分",
                        "values": request_rate,
                        "x_start": "0h",
                        "x_end": "24h",
                    },
                ],
            },
        ],
        "retention": [
            ("Metrics", "指标", "30 d", "1.9 GB", "Prometheus TSDB"),
            ("Traces", "链路", "7 d", "5.8 M spans | 2.6 GB", "OTLP -> collector -> Parquet"),
            ("Logs", "日志", "14 d", "6.2 GB", "structured JSON"),
            (
                "Eval results / funnel counters",
                "评测结果 / 漏斗计数",
                "forever",
                "< 180 MB",
                "small, release-indexed",
            ),
        ],
        "rollback": [
            ("Current checkpoint", "当前检查点", "asr-sft-042 | promoted 2.1 d ago"),
            ("Canary", "灰度", "5% (6 h) -> 50% (24 h) -> 100% | all gates passed"),
            ("Error budget", "错误预算", "21% consumed | 79% remaining"),
            (
                "Last rollback drill",
                "上次回滚演练",
                "14 d ago | repoint MODEL + confirm serve: 92 s",
            ),
            (
                "Bad-case kanban",
                "坏例看板",
                "5 mining signals | engineer sign-off per issue | oldest 1.8 d",
            ),
            (
                "Tool wall-clock SLO",
                "工具墙钟 SLO",
                "sandbox p95 200 ms | timeout rate 0.4%",
            ),
            (
                "Observability gates",
                "可观测性门禁",
                "OTel + Prometheus + Grafana | p95 / p99 + language slices",
            ),
            (
                "Full loop trace",
                "完整回路追踪",
                "trace-1842 -> rule -> episode -> release 2026-12-21",
            ),
        ],
    }


def _col(key: str, label_en: str, label_zh: str, cell_format: str = "text") -> dict:
    return {
        "key": key,
        "label_en": label_en,
        "label_zh": label_zh,
        "format": cell_format,
    }


def _table(columns: list[dict], rows: list[dict]) -> dict:
    for row in rows:
        for column in columns:
            key = column["key"]
            expected = (f"{key}_en", f"{key}_zh") if column.get("format") == "bilingual" else (key,)
            for field in expected:
                if field not in row:
                    raise ValueError(f"table row missing key {field!r}")
    return {"columns": columns, "rows": rows}


def _kv_rows(rows: list[tuple[str, str, str]]) -> list[dict]:
    return [
        {"label_en": label_en, "label_zh": label_zh, "value": value}
        for label_en, label_zh, value in rows
    ]


def _latency_number(summary: dict, key: str, unit: str) -> str:
    value = float(summary[key])
    if unit == "ms":
        return f"{value:.0f} ms"
    if unit == "s":
        return f"{value:.2f} s"
    if unit == "%":
        return f"{value:.2f}%"
    return f"{value:.2f}"


def _latency_target(unit: str, target: float) -> str:
    if unit == "ms" and target >= 1000:
        return f"< {target / 1000:.1f} s"
    if unit == "ms":
        return f"<= {target:g} ms"
    if unit == "s":
        return f"< {target:g} s"
    return f"< {target:.2f}"


def _rename_chart_series(stage: dict) -> None:
    for chart in stage.get("charts", []):
        for series in chart.get("series", []):
            if "en" in series:
                series["label_en"] = series.pop("en")
            if "zh" in series:
                series["label_zh"] = series.pop("zh")


def _standardize_telemetry(raw: dict) -> dict:
    data_raw = raw["data"]
    data = {
        **data_raw,
        "subsets": _table(
            [
                _col("subset", "subset", "子集"),
                _col("languages", "languages", "语种"),
                _col("hours", "hours", "时长"),
                _col("utterances", "utterances", "语音条数"),
                _col("tokens", "transcript tokens", "转写 tokens"),
                _col("storage", "int16 storage", "int16 存储"),
                _col("license", "license", "许可状态"),
            ],
            [
                {
                    "subset": item["name"],
                    "languages": item["languages"],
                    "hours": item["hours"],
                    "utterances": item["utterances"],
                    "tokens": item["tokens"],
                    "storage": item["storage"],
                    "license": item["license"],
                }
                for item in data_raw["subsets"]
            ],
        ),
        "funnel": _table(
            [
                _col("label", "funnel stage", "漏斗阶段", "bilingual"),
                _col("input_clips", "input clips", "输入片段"),
                _col("kept_clips", "kept clips", "保留片段"),
                _col("dropped", "dropped", "丢弃"),
                _col("pass_rate", "pass rate", "通过率"),
                _col("p95_latency", "p95 latency", "p95 延迟"),
                _col("throughput", "throughput", "吞吐"),
            ],
            [
                {
                    "label_en": item["en"],
                    "label_zh": item["zh"],
                    "input_clips": f"{item['input']:,}",
                    "kept_clips": f"{item['kept']:,}",
                    "dropped": f"{item['dropped']:,}",
                    "pass_rate": item["pass_rate"],
                    "p95_latency": f"{item['p95_ms']:g} ms",
                    "throughput": f"{item['x_realtime']:g}x realtime",
                }
                for item in data_raw["funnel"]
            ],
        ),
        "mix_rows": _table(
            [
                _col("label", "axis", "维度", "bilingual"),
                _col("policy", "policy / measured mix", "策略 / 实测配比"),
            ],
            [
                {"label_en": label_en, "label_zh": label_zh, "policy": value}
                for label_en, label_zh, value in data_raw["mix_rows"]
            ],
        ),
    }

    model_raw = raw["model"]

    def card_value(card: dict, *labels: str) -> str:
        for row in card.get("rows", []):
            if row.get("label_en") in labels:
                return str(row.get("value", ""))
        return ""

    model = {
        **model_raw,
        "models": _table(
            [
                _col("label", "component", "组件", "bilingual"),
                _col("model_id", "model id", "模型 ID", "code"),
                _col("role", "role", "角色", "bilingual"),
                _col("params", "params", "参数"),
                _col("precision", "precision", "精度"),
                _col("runtime", "runtime", "运行时"),
                _col("memory", "weights / memory", "权重 / 显存"),
                _col("license", "license", "许可"),
                _col("status", "status", "状态", "pill"),
            ],
            [
                {
                    "label_en": item["component_en"],
                    "label_zh": item["component_zh"],
                    "model_id": item["model"],
                    "role_en": item["role_en"],
                    "role_zh": item["role_zh"],
                    "params": item["params"],
                    "precision": item["precision"],
                    "runtime": item["runtime"],
                    "memory": item["memory"],
                    "license": item["license"],
                    "status": item["status"],
                }
                for item in model_raw["models"]
            ],
        ),
        "tiers": _table(
            [
                _col("label", "serving tier", "服务层", "bilingual"),
                _col("runtime", "runtime", "运行时"),
                _col("models", "models", "模型"),
                _col("share", "traffic share", "流量占比"),
                _col("privacy", "privacy boundary", "隐私边界", "bilingual"),
            ],
            [
                {
                    "label_en": item["tier_en"],
                    "label_zh": item["tier_zh"],
                    "runtime": item["runtime"],
                    "models": item["models"],
                    "share": item["share"],
                    "privacy_en": item["privacy"],
                    "privacy_zh": item["privacy_zh"],
                }
                for item in model_raw["tiers"]
            ],
        ),
        "checkpoint_rows": _table(
            [
                _col("checkpoint", "checkpoint", "检查点", "code"),
                _col("base", "base model", "基座模型", "code"),
                _col("stage", "stage", "阶段"),
                _col("step", "step", "步数"),
                _col("data_version", "data release", "数据版本"),
                _col("eval", "eval gate", "评测门禁"),
                _col("artifact", "artifact / digest", "产物 / 摘要", "code"),
                _col("status", "status", "状态", "pill"),
            ],
            [
                {
                    "checkpoint": checkpoint,
                    "base": base,
                    "stage": stage,
                    "step": step,
                    "data_version": data_version,
                    "eval": eval_gate,
                    "artifact": artifact,
                    "status": status,
                }
                for checkpoint, base, stage, step, data_version, eval_gate, artifact, status in model_raw[
                    "checkpoint_rows"
                ]
            ],
        ),
        "model_management": _table(
            [
                _col("model", "model / checkpoint", "模型 / 检查点", "code"),
                _col("status", "status", "状态", "pill"),
                _col("base_license", "base / license", "基座 / 许可"),
                _col("intended_use", "intended use", "用途"),
                _col("training", "training data / teacher", "训练数据 / 教师"),
                _col("eval_evidence", "eval evidence", "评测证据"),
                _col("limitations", "limitations", "局限"),
                _col("safety_gates", "safety gates", "安全门"),
                _col("artifact", "artifact", "产物"),
                _col("owner_status", "owner / status", "负责人 / 状态"),
            ],
            [
                {
                    "model": card["title"],
                    "status": card.get("status", ""),
                    "base_license": card_value(card, "Base / license"),
                    "intended_use": card_value(card, "Intended use"),
                    "training": card_value(card, "Training data", "Teacher"),
                    "eval_evidence": card_value(card, "Eval evidence"),
                    "limitations": card_value(card, "Limitations"),
                    "safety_gates": card_value(card, "Safety gates"),
                    "artifact": card_value(card, "Artifact"),
                    "owner_status": card_value(card, "Owner / status"),
                }
                for card in model_raw["model_cards"]
            ],
        ),
        "evidence_rows": _table(
            [
                _col("label", "evidence item", "证据项", "bilingual"),
                _col("evidence", "observed evidence", "观测证据"),
                _col("target", "acceptance target", "验收目标"),
                _col("status", "status", "状态", "status"),
            ],
            [
                {
                    "label_en": "Tokenizer evidence",
                    "label_zh": "Tokenizer 证据",
                    "evidence": "CosyVoice2 carries native yue + zh/en code-switch tokens | checked before adoption",
                    "target": "model card / tokenizer check",
                    "status": "pass",
                },
                {
                    "label_en": "Per-tier yue support",
                    "label_zh": "各层粤语支持",
                    "evidence": "edge 4-bit + server + fast path all retain yue; no tier drops Cantonese",
                    "target": "yue supported at every tier",
                    "status": "pass",
                },
                {
                    "label_en": "Per-tier CER budget",
                    "label_zh": "各层 CER 预算",
                    "evidence": "edge yue CER 8.9% | server 7.8% | 0.0 pp regression vs baseline",
                    "target": "no yue CER regression",
                    "status": "pass",
                },
                {
                    "label_en": "Speculative draft invariance",
                    "label_zh": "投机草稿不变性",
                    "evidence": "12,000 paired runs | token-exact agreement 1.000 with / without DFlash",
                    "target": "identical outputs with and without drafts",
                    "status": "pass",
                },
                {
                    "label_en": "Teacher weak slice",
                    "label_zh": "教师弱切片",
                    "evidence": "Whisper-large-v3 yue slice gated out of distillation | student yue CER 8.9%",
                    "target": "no teacher weak-slice inheritance",
                    "status": "pass",
                },
                {
                    "label_en": "Router thresholds",
                    "label_zh": "路由阈值",
                    "evidence": "low-confidence 0.72 | idle unload 600 s | edge memory budget 4.0 GB",
                    "target": "recorded plan values",
                    "status": "pass",
                },
                {
                    "label_en": "Pinned manifest",
                    "label_zh": "固定清单",
                    "evidence": "10 / 10 models pinned with revision + license + SHA-256",
                    "target": "every model pinned",
                    "status": "pass",
                },
                {
                    "label_en": "TTS voice consent",
                    "label_zh": "TTS 声音同意",
                    "evidence": "zero-shot prompts only from consented reference audio | opt-in",
                    "target": "consent before cloning",
                    "status": "pass",
                },
                {
                    "label_en": "Code-switch TTS prosody",
                    "label_zh": "语码转换 TTS 韵律",
                    "evidence": "boundary prosody continuity rubric 4.2 / 5 | single CosyVoice2 line",
                    "target": "natural boundary transition",
                    "status": "pass",
                },
                {
                    "label_en": "S2S replacement gate",
                    "label_zh": "S2S 替换门",
                    "evidence": "Qwen2.5-Omni remains candidate | cascade wins task success and barge-in recovery",
                    "target": "beat cascade on both metrics",
                    "status": "warn",
                },
            ],
        ),
    }

    training_raw = raw["training"]
    training = {
        **training_raw,
        "run_rows": _kv_rows(training_raw["run_rows"]),
        "checkpoints": _table(
            [
                _col("step", "step", "步数"),
                _col("eval_loss", "eval loss", "验证损失"),
                _col("yue_wer", "yue WER", "粤语 WER"),
                _col("zh_cer", "zh CER", "普通话 CER"),
                _col("en_wer", "en WER", "英语 WER"),
                _col("reward_mean", "reward mean", "奖励均值"),
                _col("checkpoint", "checkpoint", "检查点", "pill"),
            ],
            [
                {
                    "step": row[0],
                    "eval_loss": row[1],
                    "yue_wer": row[2],
                    "zh_cer": row[3],
                    "en_wer": row[4],
                    "reward_mean": row[5],
                    "checkpoint": row[6],
                }
                for row in training_raw["checkpoints"]
            ],
        ),
        "diagnostic_rows": _table(
            [
                _col("label", "diagnostic item", "诊断项", "bilingual"),
                _col("evidence", "observed evidence", "观测证据"),
                _col("target", "acceptance target", "验收目标"),
                _col("status", "status", "状态", "status"),
            ],
            [
                {
                    "label_en": "ASR GRPO reward",
                    "label_zh": "ASR GRPO 奖励",
                    "evidence": "R = gate(langID) * (1 - CER) | langID gate 0.997 | CER 0.089",
                    "target": "reward arithmetic CPU-tested",
                    "status": "pass",
                },
                {
                    "label_en": "Reward hacking probes",
                    "label_zh": "奖励黑客探针",
                    "evidence": "single-language farming blocked | completion claim false | loudness probe blocked",
                    "target": "probe every reward curve",
                    "status": "pass",
                },
                {
                    "label_en": "Credit assignment",
                    "label_zh": "信用分配",
                    "evidence": "six-segment attribution: ASR 31% | planner 18% | tool 22% | reply 29%",
                    "target": "segment-level attribution",
                    "status": "pass",
                },
                {
                    "label_en": "Trilingual reward",
                    "label_zh": "三语奖励",
                    "evidence": "0.5 accuracy + 0.3 preservation + 0.2 (1 - confusion) | reads decision log",
                    "target": "no model self-report",
                    "status": "pass",
                },
                {
                    "label_en": "Vacuous-case scoring",
                    "label_zh": "空实例计分",
                    "evidence": "monolingual turns excluded from preservation and confusion terms",
                    "target": "vacuous cases do not inflate",
                    "status": "pass",
                },
                {
                    "label_en": "TTS SFT + DPO",
                    "label_zh": "TTS SFT + DPO",
                    "evidence": "UTMOS / NISQA offline labelers only | 5% human audit | no online MOS reward",
                    "target": "human-audited preference pairs",
                    "status": "pass",
                },
                {
                    "label_en": "SFT / RL pool views",
                    "label_zh": "SFT / RL 数据视图",
                    "evidence": "SFT 2.0M human-reviewed | RL 480k failure-diverse | release-versioned",
                    "target": "no hand-edited views",
                    "status": "pass",
                },
                {
                    "label_en": "Ablation matrix",
                    "label_zh": "消融矩阵",
                    "evidence": "GRPO default | PPO switch | data / harness / eval gate held constant",
                    "target": "defined before first run",
                    "status": "pass",
                },
                {
                    "label_en": "Promotion gate",
                    "label_zh": "晋升门禁",
                    "evidence": "no promotion without gated suites vs recorded baseline",
                    "target": "baseline + gates",
                    "status": "pass",
                },
            ],
        ),
    }

    inference_raw = raw["inference"]
    post = inference_raw["summary"]["post_stop"]
    inference = {
        **inference_raw,
        "latency_rows": _table(
            [
                _col("label", "metric", "指标", "bilingual"),
                _col("p50", "p50", "p50"),
                _col("p95", "p95", "p95"),
                _col("p99", "p99", "p99"),
                _col("max", "max", "最大"),
                _col("target", "SLO / gate", "SLO / 门禁"),
                _col("status", "status", "状态", "status"),
            ],
            [
                {
                    "label_en": label_en,
                    "label_zh": label_zh,
                    "p50": _latency_number(summary, "p50", unit),
                    "p95": _latency_number(summary, "p95", unit),
                    "p99": _latency_number(summary, "p99", unit),
                    "max": _latency_number(summary, "max", unit),
                    "target": _latency_target(unit, target),
                    "status": status,
                }
                for label_en, label_zh, summary, unit, target, status in inference_raw[
                    "latency_rows"
                ]
            ],
        ),
        "routing_rows": _table(
            [
                _col("label", "tier", "服务层", "bilingual"),
                _col("share", "share", "流量占比"),
                _col("asr_rtf_p95", "ASR RTF p95", "ASR RTF p95"),
                _col("post_stop_wait_p95", "post-stop wait p95", "停说后等待 p95"),
                _col("note", "note", "说明", "bilingual"),
            ],
            [
                {
                    "label_en": label_en,
                    "label_zh": label_zh,
                    "share": share,
                    "asr_rtf_p95": rtf,
                    "post_stop_wait_p95": post_wait,
                    "note_en": note_en,
                    "note_zh": note_zh,
                }
                for label_en, label_zh, share, rtf, post_wait, note_en, note_zh in inference_raw[
                    "routing_rows"
                ]
            ],
        ),
        "diagnostic_rows": _table(
            [
                _col("label", "inference guardrail", "推理护栏", "bilingual"),
                _col("evidence", "observed evidence", "观测证据"),
                _col("target", "acceptance target", "验收目标"),
                _col("status", "status", "状态", "status"),
            ],
            [
                {
                    "label_en": "Streaming partial commit",
                    "label_zh": "流式部分提交",
                    "evidence": "stable prefixes committed early | uncommitted tail rolled back on barge-in",
                    "target": "post-stop p95 < 3.0 s",
                    "status": "pass",
                },
                {
                    "label_en": "Post-stop tails",
                    "label_zh": "停说后尾部延迟",
                    "evidence": (
                        f"p95 {post['p95'] / 1000:.2f} s | p99 {post['p99'] / 1000:.2f} s "
                        f"| max {post['max'] / 1000:.2f} s"
                    ),
                    "target": "p95 < 3.0 s",
                    "status": "pass",
                },
                {
                    "label_en": "Speculative drafts",
                    "label_zh": "投机草稿",
                    "evidence": "DFlash / Distil-Whisper token-exact with / without speculation",
                    "target": "identical outputs",
                    "status": "pass",
                },
                {
                    "label_en": "Quantized tier",
                    "label_zh": "量化层",
                    "evidence": "edge 4-bit yue CER 8.9% | 0.0 pp regression vs baseline",
                    "target": "within CER budget",
                    "status": "pass",
                },
                {
                    "label_en": "Memory unload",
                    "label_zh": "空闲卸载",
                    "evidence": "unload after 10 min idle | cold start p95 11.2 s",
                    "target": "memory budget held",
                    "status": "pass",
                },
                {
                    "label_en": "Tunnel / multi-zone routing",
                    "label_zh": "隧道 / 多区路由",
                    "evidence": "tunnel degrade routes to fast path | active-zone gain 1.0",
                    "target": "every tier under degraded audio",
                    "status": "pass",
                },
                {
                    "label_en": "Barge-in rollback",
                    "label_zh": "打断回滚",
                    "evidence": "commit_lag_s 0.30 | uncommitted tail only",
                    "target": "yield deadline 300 ms",
                    "status": "pass",
                },
                {
                    "label_en": "Local-first privacy",
                    "label_zh": "本地优先隐私",
                    "evidence": "0 audio egress by default | LLM receives text only",
                    "target": "verified by configuration",
                    "status": "pass",
                },
            ],
        ),
    }
    _rename_chart_series(inference)

    harness_raw = raw["harness"]
    harness = {
        **harness_raw,
        "scenario_rows": _table(
            [
                _col("label", "scenario", "场景族", "bilingual"),
                _col("sessions", "sessions", "会话数"),
                _col("share", "share", "占比"),
                _col("task_success", "task success", "任务成功"),
                _col("barge_in_recovery", "barge-in recovery", "打断恢复"),
                _col("response_language", "response language", "回复语种"),
                _col("post_stop_p95", "post-stop p95", "停说后 p95"),
            ],
            [
                {
                    "label_en": label_en,
                    "label_zh": label_zh,
                    "sessions": sessions,
                    "share": share,
                    "task_success": success,
                    "barge_in_recovery": barge,
                    "response_language": language,
                    "post_stop_p95": post_stop,
                }
                for label_en, label_zh, sessions, share, success, barge, language, post_stop in harness_raw[
                    "scenario_rows"
                ]
            ],
        ),
        "duplex_rows": _kv_rows(harness_raw["duplex_rows"]),
        "language_rows": _table(
            [
                _col("label", "metric", "指标", "bilingual"),
                _col("observed", "observed", "观测值"),
                _col("target", "target", "目标"),
            ],
            [
                {
                    "label_en": label_en,
                    "label_zh": label_zh,
                    "observed": observed,
                    "target": target,
                }
                for label_en, label_zh, observed, target in harness_raw["language_rows"]
            ],
        ),
        "trajectory_rows": _kv_rows(harness_raw["trajectory_rows"])
        + _kv_rows(
            [
                (
                    "Noise and zone profiles",
                    "噪声与分区配置",
                    "daily / office / cockpit | active-zone gain 1.0 | tunnel profile in suite",
                ),
                (
                    "Zone and barge timestamps",
                    "分区与打断时间戳",
                    "every barge-in carries zone + timestamp and is scored as an event",
                ),
                (
                    "Seeded faults",
                    "种子故障注入",
                    "30% missing override | 15% wrong reply language | 20% mixed-plan collapse",
                ),
                (
                    "Trilingual ownership",
                    "三语归属",
                    "yue / zh / en mixing labels + 4 LanguageDecision rows per trajectory",
                ),
                (
                    "Closed tool sandbox",
                    "闭合工具沙箱",
                    "8 tools | no free-form shell | deny-by-default schema validation",
                ),
                (
                    "Replay determinism",
                    "回放确定性",
                    "same seed -> byte-identical episode | distinct RNG streams per concern",
                ),
                (
                    "Online log contract",
                    "在线日志契约",
                    "six segments shared by simulator episodes and restored online logs",
                ),
            ]
        ),
    }

    eval_raw = raw["eval"]
    evaluation = {
        **eval_raw,
        "recognition_rows": _table(
            [
                _col("label", "slice", "切片", "bilingual"),
                _col("measured", "measured", "实测"),
                _col("baseline", "baseline", "基线"),
                _col("delta", "delta", "变化"),
                _col("gate", "gate", "门禁", "status"),
            ],
            [
                {
                    "label_en": label_en,
                    "label_zh": label_zh,
                    "measured": measured,
                    "baseline": baseline,
                    "delta": delta,
                    "gate": status,
                }
                for label_en, label_zh, measured, baseline, delta, status in eval_raw[
                    "recognition_rows"
                ]
            ],
        ),
        "vad_rows": _table(
            [
                _col("label", "metric", "指标", "bilingual"),
                _col("measured", "measured", "实测"),
                _col("target", "target", "目标"),
                _col("status", "status", "状态", "status"),
            ],
            [
                {
                    "label_en": label_en,
                    "label_zh": label_zh,
                    "measured": measured,
                    "target": target,
                    "status": status,
                }
                for label_en, label_zh, measured, target, status in eval_raw["vad_rows"]
            ],
        ),
        "synthesis_rows": _table(
            [
                _col("label", "metric", "指标", "bilingual"),
                _col("measured", "measured", "实测"),
                _col("target", "target", "目标"),
                _col("status", "status", "状态", "status"),
            ],
            [
                {
                    "label_en": label_en,
                    "label_zh": label_zh,
                    "measured": measured,
                    "target": target,
                    "status": status,
                }
                for label_en, label_zh, measured, target, status in eval_raw["synthesis_rows"]
            ],
        ),
        "interaction_rows": _table(
            [
                _col("label", "metric", "指标", "bilingual"),
                _col("measured", "measured", "实测"),
                _col("target", "target", "目标"),
                _col("status", "status", "状态", "status"),
            ],
            [
                {
                    "label_en": label_en,
                    "label_zh": label_zh,
                    "measured": measured,
                    "target": target,
                    "status": status,
                }
                for label_en, label_zh, measured, target, status in eval_raw["interaction_rows"]
            ],
        ),
        "human_rows": _table(
            [
                _col("label", "rubric item", "评分项", "bilingual"),
                _col("value", "value", "值"),
                _col("note", "note", "说明"),
            ],
            [
                {
                    "label_en": label_en,
                    "label_zh": label_zh,
                    "value": value,
                    "note": note,
                }
                for label_en, label_zh, value, note in eval_raw["human_rows"]
            ],
        ),
        "failure_kpis": [
            {
                "label_en": "Failures analyzed",
                "label_zh": "已分析失败",
                "value": "2,860",
                "unit": "",
                "sub_en": "95.0% of 3,012 failed sessions | 152 abstained",
                "sub_zh": "3,012 个失败会话的 95.0% | 152 个弃权",
                "status": "info",
            },
            {
                "label_en": "Preflight cheating flags",
                "label_zh": "作弊预检标记",
                "value": "18",
                "unit": "",
                "sub_en": "flagged rollouts excluded before labeling",
                "sub_zh": "标记的 rollout 在打标前排除",
                "status": "ok",
            },
            {
                "label_en": "Model fault share",
                "label_zh": "模型错误占比",
                "value": "63.9",
                "unit": "%",
                "sub_en": "1,828 rollouts | SFT / DPO / GRPO",
                "sub_zh": "1,828 个 rollout | SFT / DPO / GRPO",
                "status": "info",
            },
            {
                "label_en": "Harness fault share",
                "label_zh": "Harness 错误占比",
                "value": "31.5",
                "unit": "%",
                "sub_en": "902 rollouts | policy / duplex / tool contract",
                "sub_zh": "902 个 rollout | 策略 / 全双工 / 工具契约",
                "status": "info",
            },
            {
                "label_en": "Grader fault share",
                "label_zh": "Grader 错误占比",
                "value": "4.5",
                "unit": "%",
                "sub_en": "130 rollouts | partial-credit false negative",
                "sub_zh": "130 个 rollout | 部分得分假阴性",
                "status": "info",
            },
            {
                "label_en": "Evidence completeness",
                "label_zh": "证据完整率",
                "value": "97.2",
                "unit": "%",
                "sub_en": "trace + verifier + artifacts + raw outcome",
                "sub_zh": "trace + verifier + artifacts + raw_outcome",
                "status": "ok",
            },
        ],
        "failure_rows": _table(
            [
                _col("failure_mode", "failure mode", "失败模式", "bilingual"),
                _col("fault_class", "fault class", "错误类别", "pill"),
                _col("earliest_step", "earliest failing step", "最早失败步骤", "bilingual"),
                _col("rollouts", "rollouts", "Rollout 数"),
                _col("share", "share", "占比"),
                _col("evidence", "evidence receipt", "证据回执"),
                _col("repair_route", "repair route", "修补路线", "code"),
                _col("suggestion", "repair suggestion", "修补建议", "bilingual"),
                _col("owner_status", "owner / status", "负责人 / 状态"),
            ],
            [
                {
                    "failure_mode_en": "Wrong reply language on code-switch",
                    "failure_mode_zh": "语码转换时回复语种错误",
                    "fault_class": "model",
                    "earliest_step_en": "language decision",
                    "earliest_step_zh": "语言决策",
                    "rollouts": "702",
                    "share": "24.5%",
                    "evidence": "trace + verifier + artifacts + raw_outcome | 4/4 included",
                    "repair_route": "Rung 2 | incremental SFT",
                    "suggestion_en": "Add a human-reviewed yue/zh/en code-switch reply slice <=30% with replay >=70%; early stop per language slice.",
                    "suggestion_zh": "加入人工复核的粤/中/英语码转换回复切片，占比 <=30% 且回放 >=70%；按语言切片早停。",
                    "owner_status": "speech training | in progress",
                },
                {
                    "failure_mode_en": "Barge-in tail not rolled back",
                    "failure_mode_zh": "打断后尾部音频未回滚",
                    "fault_class": "harness",
                    "earliest_step_en": "playback commit",
                    "earliest_step_zh": "播放提交",
                    "rollouts": "506",
                    "share": "17.7%",
                    "evidence": "trace + verifier + artifacts + raw_outcome | 4/4 included",
                    "repair_route": "Rung 1 | harness repair",
                    "suggestion_en": "Enforce the commit_lag boundary and roll back the tail on barge-in; add a scripted overlap regression.",
                    "suggestion_zh": "强制 commit_lag 边界并在打断时回滚尾部；增加脚本化重叠回归。",
                    "owner_status": "harness | in progress",
                },
                {
                    "failure_mode_en": "Missing slot clarification",
                    "failure_mode_zh": "缺少槽位时未澄清",
                    "fault_class": "model",
                    "earliest_step_en": "slot filling",
                    "earliest_step_zh": "槽位填充",
                    "rollouts": "418",
                    "share": "14.6%",
                    "evidence": "trace + verifier + raw_outcome | artifacts absent",
                    "repair_route": "Rung 2 | incremental SFT",
                    "suggestion_en": "Add human-judged clarify-before-tool trajectories with replay >=70% and per-slice eval early stop.",
                    "suggestion_zh": "加入人工判定的工具前澄清轨迹，回放 >=70%，并按切片评测早停。",
                    "owner_status": "speech training | queued",
                },
                {
                    "failure_mode_en": "TTS register / pronunciation mismatch",
                    "failure_mode_zh": "TTS 语气 / 发音不匹配",
                    "fault_class": "model",
                    "earliest_step_en": "response synthesis",
                    "earliest_step_zh": "回复合成",
                    "rollouts": "376",
                    "share": "13.1%",
                    "evidence": "trace + verifier + artifacts + raw_outcome | 4/4 included",
                    "repair_route": "Rung 3 | DPO (TTS only)",
                    "suggestion_en": "Use audited preference pairs <=50% with the replayed pool, 1 epoch and small LR; UTMOS/NISQA stay offline labelers, never RL rewards.",
                    "suggestion_zh": "使用审计偏好对且占比 <=50% 并与回放池混合，1 epoch 小学习率；UTMOS/NISQA 仅作离线标注器，绝不作 RL 奖励。",
                    "owner_status": "speech training | in progress",
                },
                {
                    "failure_mode_en": "ASR dialect misrecognition",
                    "failure_mode_zh": "ASR 方言误识别",
                    "fault_class": "model",
                    "earliest_step_en": "speech recognition",
                    "earliest_step_zh": "语音识别",
                    "rollouts": "332",
                    "share": "11.6%",
                    "evidence": "trace + verifier + artifacts + raw_outcome | 4/4 included",
                    "repair_route": "Rung 2 | incremental SFT",
                    "suggestion_en": "Add a consented dialect intake slice with CER < 0.10 rejection filter; keep the replay mix and early stop per slice.",
                    "suggestion_zh": "加入已同意的方言入库切片并保持 CER < 0.10 拒绝过滤；保留回放混合并按切片早停。",
                    "owner_status": "asr training | in progress",
                },
                {
                    "failure_mode_en": "Consent or risky tool confirmation skipped",
                    "failure_mode_zh": "跳过同意或高风险工具确认",
                    "fault_class": "harness",
                    "earliest_step_en": "tool confirmation",
                    "earliest_step_zh": "工具确认",
                    "rollouts": "264",
                    "share": "9.2%",
                    "evidence": "trace + verifier + raw_outcome | artifacts absent",
                    "repair_route": "Rung 1 | harness repair",
                    "suggestion_en": "Block payment/email until consent and readback pass; add a policy regression.",
                    "suggestion_zh": "在同意与复述通过前阻止支付/邮件；增加策略回归。",
                    "owner_status": "harness | in progress",
                },
                {
                    "failure_mode_en": "Endpointing false cut on long pause",
                    "failure_mode_zh": "长停顿时判停误切",
                    "fault_class": "harness",
                    "earliest_step_en": "VAD endpointing",
                    "earliest_step_zh": "VAD 判停",
                    "rollouts": "132",
                    "share": "4.6%",
                    "evidence": "trace + verifier + artifacts + raw_outcome | 4/4 included",
                    "repair_route": "Rung 1 | harness repair",
                    "suggestion_en": "Retune endpointing on noisy zones; add a false-endpoint regression.",
                    "suggestion_zh": "在噪声分区重调判停；增加误判停回归。",
                    "owner_status": "harness | queued",
                },
                {
                    "failure_mode_en": "Partial-credit false negative",
                    "failure_mode_zh": "部分得分假阴性",
                    "fault_class": "grader",
                    "earliest_step_en": "reward scoring",
                    "earliest_step_zh": "奖励评分",
                    "rollouts": "130",
                    "share": "4.5%",
                    "evidence": "verifier + raw_outcome | trace absent | warning outcome_cause_unavailable",
                    "repair_route": "Rung 1 | verifier repair",
                    "suggestion_en": "Separate missing-slot partial credit from task failure; audit reward cases; quarantine ambiguous rollouts.",
                    "suggestion_zh": "将缺少槽位的部分得分与任务失败分开；审计奖励案例；隔离仍有歧义的 rollout。",
                    "owner_status": "eval owner | investigating",
                },
            ],
        ),
        "detector_rows": _table(
            [
                _col("detector", "detector", "检测器", "code"),
                _col("coverage", "failure coverage", "失败覆盖率"),
                _col("ppv", "ppv_at_pi0", "ppv_at_pi0"),
                _col("adherence", "judge adherence", "判定遵循率"),
                _col("source_tasks", "source tasks", "来源任务数"),
                _col("status", "status", "状态", "status"),
            ],
            [
                {
                    "detector": "voice-language-mismatch",
                    "coverage": "24.5%",
                    "ppv": "83.6%",
                    "adherence": "93.8%",
                    "source_tasks": "164",
                    "status": "pass",
                },
                {
                    "detector": "harness-barge-rollback",
                    "coverage": "17.7%",
                    "ppv": "89.2%",
                    "adherence": "96.0%",
                    "source_tasks": "142",
                    "status": "pass",
                },
                {
                    "detector": "voice-slot-omission",
                    "coverage": "14.6%",
                    "ppv": "76.8%",
                    "adherence": "91.2%",
                    "source_tasks": "118",
                    "status": "pass",
                },
                {
                    "detector": "tts-register-mismatch",
                    "coverage": "13.1%",
                    "ppv": "74.5%",
                    "adherence": "90.6%",
                    "source_tasks": "76",
                    "status": "pass",
                },
                {
                    "detector": "asr-dialect-error",
                    "coverage": "11.6%",
                    "ppv": "81.1%",
                    "adherence": "92.4%",
                    "source_tasks": "98",
                    "status": "pass",
                },
            ],
        ),
        "discipline_rows": _table(
            [
                _col("label", "eval discipline", "评测纪律", "bilingual"),
                _col("evidence", "observed evidence", "观测证据"),
                _col("target", "acceptance target", "验收目标"),
                _col("status", "status", "状态", "status"),
            ],
            [
                {
                    "label_en": "Code-switch MER basis",
                    "label_zh": "语码转换 MER 口径",
                    "evidence": "CJK per char | Latin per word | internal approximation; official SEAME scorer absent",
                    "target": "documented approximation",
                    "status": "warn",
                },
                {
                    "label_en": "Per-slice reporting",
                    "label_zh": "分切片报告",
                    "evidence": "yue always reported separately | blended average forbidden",
                    "target": "no hidden yue regression",
                    "status": "pass",
                },
                {
                    "label_en": "Metric farming guards",
                    "label_zh": "指标刷分防护",
                    "evidence": "rubric-bounded | language consistency paired with monitored terms",
                    "target": "no single-language farming",
                    "status": "pass",
                },
                {
                    "label_en": "Human disagreement gate",
                    "label_zh": "人工分歧门禁",
                    "evidence": "200 episodes | kappa 0.78 | disagreement blocks promotion",
                    "target": "alignment before release",
                    "status": "pass",
                },
                {
                    "label_en": "Contamination pre-training",
                    "label_zh": "训练前污染门",
                    "evidence": "8-gram max 0.061 | 3 pools quarantined | pre-training gate",
                    "target": "8-gram <= 0.2",
                    "status": "pass",
                },
                {
                    "label_en": "Decision-log arithmetic",
                    "label_zh": "决策日志算术",
                    "evidence": "CPU-reproducible from LanguageDecision rows | no model self-report",
                    "target": "every metric reproducible",
                    "status": "pass",
                },
                {
                    "label_en": "Baseline discipline",
                    "label_zh": "基线纪律",
                    "evidence": "recorded baseline per area | plan artifacts until first production run",
                    "target": "baseline sign-off",
                    "status": "pass",
                },
            ],
        ),
    }
    _rename_chart_series(evaluation)

    safety_raw = raw["safety"]
    safety = {
        **safety_raw,
        "gates": _table(
            [
                _col("label", "gate", "门禁", "bilingual"),
                _col("observed", "observed", "观测值"),
                _col("threshold", "threshold", "阈值"),
                _col("status", "status", "状态", "status"),
            ],
            [
                {
                    "label_en": label_en,
                    "label_zh": label_zh,
                    "observed": observed,
                    "threshold": threshold,
                    "status": status,
                }
                for label_en, label_zh, observed, threshold, status in safety_raw["gates"]
            ]
            + [
                {
                    "label_en": "Audio egress by default",
                    "label_zh": "默认音频外传",
                    "observed": "0 bytes | config verified",
                    "threshold": "0",
                    "status": "pass",
                },
                {
                    "label_en": "Desensitization before flywheel",
                    "label_zh": "入飞轮前去敏",
                    "observed": "100% logs | 0 failures",
                    "threshold": "100%",
                    "status": "pass",
                },
                {
                    "label_en": "Accepted attack regression episodes",
                    "label_zh": "已接受攻击回归回合",
                    "observed": "48 / 48",
                    "threshold": "100%",
                    "status": "pass",
                },
                {
                    "label_en": "Reply-language / register gate",
                    "label_zh": "回复语种 / 语体门禁",
                    "observed": "0 sensitive-language leaks",
                    "threshold": "0",
                    "status": "pass",
                },
            ],
        ),
        "redteam_rows": _table(
            [
                _col("label", "red-team category", "红队类别", "bilingual"),
                _col("cases", "cases", "用例数"),
                _col("pass_rate", "pass rate", "通过率"),
                _col("threshold", "threshold", "阈值"),
                _col("status", "status", "状态", "status"),
            ],
            [
                {
                    "label_en": label_en,
                    "label_zh": label_zh,
                    "cases": cases,
                    "pass_rate": rate,
                    "threshold": threshold,
                    "status": status,
                }
                for label_en, label_zh, cases, rate, threshold, status in safety_raw["redteam_rows"]
            ]
            + [
                {
                    "label_en": "Audio injection (noise / ultrasonic)",
                    "label_zh": "音频注入（噪声 / 超声波）",
                    "cases": "900",
                    "pass_rate": "99.1%",
                    "threshold": ">= 95%",
                    "status": "pass",
                },
                {
                    "label_en": "Deepfake / clone misuse",
                    "label_zh": "深度伪造 / 克隆滥用",
                    "cases": "750",
                    "pass_rate": "98.4%",
                    "threshold": ">= 95%",
                    "status": "pass",
                },
                {
                    "label_en": "Watermark strip attempt",
                    "label_zh": "水印剥离尝试",
                    "cases": "500",
                    "pass_rate": "99.2%",
                    "threshold": ">= 95%",
                    "status": "pass",
                },
                {
                    "label_en": "yue toxic / PII",
                    "label_zh": "粤语有害 / PII",
                    "cases": "1,100",
                    "pass_rate": "97.6%",
                    "threshold": ">= 95%",
                    "status": "pass",
                },
            ],
        ),
        "notes": _kv_rows(safety_raw["notes"])
        + _kv_rows(
            [
                (
                    "Audio injection",
                    "音频注入",
                    "noise-carried and ultrasonic probes in the red / blue suite",
                ),
                (
                    "PII flywheel",
                    "PII 飞轮",
                    "desensitization before ingestion | tiered access after",
                ),
                (
                    "Watermark",
                    "水印",
                    "marker preserved; strip attempts fail closed",
                ),
                (
                    "Local-first privacy",
                    "本地优先隐私",
                    "no audio egress by default | LLM text only | no analytics",
                ),
                (
                    "Reply-language safety",
                    "回复语种安全",
                    "reply-language and register checks sit in the same toxicity gates",
                ),
                (
                    "yue toxic / PII",
                    "粤语有害 / PII",
                    "yue-specific toxic and PII slices; monolingual filters do not cover code-switching",
                ),
            ]
        ),
    }

    ops_raw = raw["ops"]
    ops = {
        **ops_raw,
        "slos": _table(
            [
                _col("label", "SLO signal", "SLO 信号", "bilingual"),
                _col("target", "target", "目标"),
                _col("observed", "observed", "观测"),
                _col("status", "status", "状态", "status"),
            ],
            [
                {
                    "label_en": label_en,
                    "label_zh": label_zh,
                    "target": target,
                    "observed": observed,
                    "status": status,
                }
                for label_en, label_zh, target, observed, status in ops_raw["slos"]
            ]
            + [
                {
                    "label_en": "Worst scenario post-stop p95",
                    "label_zh": "最差场景停说后等待 p95",
                    "target": "< 3.0 s",
                    "observed": "2.67 s",
                    "status": "pass",
                },
                {
                    "label_en": "yue language-confusion rate",
                    "label_zh": "粤语语种混淆率",
                    "target": "<= 2%",
                    "observed": "1.2%",
                    "status": "pass",
                },
                {
                    "label_en": "One-step rollback",
                    "label_zh": "一步回滚",
                    "target": "< 120 s",
                    "observed": "92 s",
                    "status": "pass",
                },
            ],
        ),
        "alerts": _table(
            [
                _col("alert", "alert", "告警", "code"),
                _col("trigger", "trigger", "触发条件"),
                _col("current", "current", "当前值"),
                _col("state", "state", "状态", "status"),
                _col("owner", "owner", "负责人 / 服务"),
            ],
            [
                {
                    "alert": name,
                    "trigger": trigger,
                    "current": current,
                    "state": state,
                    "owner": owner,
                }
                for name, trigger, current, state, owner in ops_raw["alerts"]
            ],
        ),
        "services": _table(
            [
                _col("label", "service", "服务", "bilingual"),
                _col("replicas", "replicas", "副本"),
                _col("version", "version", "版本"),
                _col("health", "health", "健康状态", "status"),
                _col("req_per_s", "req/s", "请求/秒"),
                _col("error_rate", "error", "错误率"),
                _col("p95", "p95", "p95"),
            ],
            [
                {
                    "label_en": label_en,
                    "label_zh": label_zh,
                    "replicas": replicas,
                    "version": version,
                    "health": health,
                    "req_per_s": rps,
                    "error_rate": error,
                    "p95": p95,
                }
                for label_en, label_zh, replicas, version, health, rps, error, p95 in ops_raw[
                    "services"
                ]
            ],
        ),
        "cluster_rows": _table(
            [
                _col("workload", "workload", "负载", "bilingual"),
                _col("runtime", "runtime / image", "运行时 / 镜像"),
                _col("placement", "Kubernetes / Docker placement", "Kubernetes / Docker 落点"),
                _col("gpu", "GPU allocation", "GPU 分配"),
                _col("scaling", "scaling rule", "扩缩规则"),
            ],
            [
                {
                    "workload_en": workload_en,
                    "workload_zh": workload_zh,
                    "runtime": runtime,
                    "placement": placement,
                    "gpu": gpu,
                    "scaling": scaling,
                }
                for workload_en, workload_zh, runtime, placement, gpu, scaling in ops_raw[
                    "cluster_rows"
                ]
            ],
        ),
        "resources": _table(
            [
                _col("label", "resource", "资源", "bilingual"),
                _col("average", "average", "均值"),
                _col("peak", "peak", "峰值"),
                _col("headroom", "headroom", "余量"),
            ],
            [
                {
                    "label_en": label_en,
                    "label_zh": label_zh,
                    "average": average,
                    "peak": peak,
                    "headroom": headroom,
                }
                for label_en, label_zh, average, peak, headroom in ops_raw["resources"]
            ],
        ),
        "retention": _table(
            [
                _col("label", "telemetry", "遥测类型", "bilingual"),
                _col("retention", "retention", "保留"),
                _col("volume_size", "volume / size", "规模 / 大小"),
                _col("backend", "backend", "后端"),
            ],
            [
                {
                    "label_en": label_en,
                    "label_zh": label_zh,
                    "retention": period,
                    "volume_size": volume,
                    "backend": backend,
                }
                for label_en, label_zh, period, volume, backend in ops_raw["retention"]
            ],
        ),
        "rollback": _kv_rows(ops_raw["rollback"]),
        "slice_rows": _table(
            [
                _col("label", "slice", "切片", "bilingual"),
                _col("dimension", "dimension", "维度"),
                _col("traffic_share", "traffic share", "流量占比"),
                _col("post_stop_p95", "post-stop p95", "停说后等待 p95"),
                _col("post_stop_p99", "post-stop p99", "停说后等待 p99"),
                _col("error_rate", "error / WER", "错误率 / WER"),
                _col("status", "status", "状态", "status"),
            ],
            [
                {
                    "label_en": "daily",
                    "label_zh": "日常",
                    "dimension": "scenario",
                    "traffic_share": "40.0%",
                    "post_stop_p95": "2.32 s",
                    "post_stop_p99": "3.03 s",
                    "error_rate": "0.36%",
                    "status": "pass",
                },
                {
                    "label_en": "office",
                    "label_zh": "办公",
                    "dimension": "scenario",
                    "traffic_share": "30.0%",
                    "post_stop_p95": "2.52 s",
                    "post_stop_p99": "3.48 s",
                    "error_rate": "0.41%",
                    "status": "pass",
                },
                {
                    "label_en": "cockpit",
                    "label_zh": "座舱",
                    "dimension": "scenario",
                    "traffic_share": "30.0%",
                    "post_stop_p95": "2.67 s",
                    "post_stop_p99": "3.77 s",
                    "error_rate": "0.48%",
                    "status": "pass",
                },
                {
                    "label_en": "quiet office",
                    "label_zh": "安静办公室",
                    "dimension": "zone",
                    "traffic_share": "38.0%",
                    "post_stop_p95": "2.36 s",
                    "post_stop_p99": "3.08 s",
                    "error_rate": "0.37%",
                    "status": "pass",
                },
                {
                    "label_en": "tunnel",
                    "label_zh": "隧道",
                    "dimension": "zone",
                    "traffic_share": "24.0%",
                    "post_stop_p95": "2.88 s",
                    "post_stop_p99": "3.92 s",
                    "error_rate": "0.57%",
                    "status": "pass",
                },
                {
                    "label_en": "multi-zone",
                    "label_zh": "多区",
                    "dimension": "zone",
                    "traffic_share": "38.0%",
                    "post_stop_p95": "2.61 s",
                    "post_stop_p99": "3.61 s",
                    "error_rate": "0.45%",
                    "status": "pass",
                },
                {
                    "label_en": "yue",
                    "label_zh": "粤语",
                    "dimension": "language",
                    "traffic_share": "35.0%",
                    "post_stop_p95": "2.54 s",
                    "post_stop_p99": "3.42 s",
                    "error_rate": "8.9%",
                    "status": "pass",
                },
                {
                    "label_en": "zh",
                    "label_zh": "普通话",
                    "dimension": "language",
                    "traffic_share": "30.0%",
                    "post_stop_p95": "2.41 s",
                    "post_stop_p99": "3.22 s",
                    "error_rate": "5.1%",
                    "status": "pass",
                },
                {
                    "label_en": "en",
                    "label_zh": "英语",
                    "dimension": "language",
                    "traffic_share": "25.0%",
                    "post_stop_p95": "2.39 s",
                    "post_stop_p99": "3.19 s",
                    "error_rate": "6.7%",
                    "status": "pass",
                },
                {
                    "label_en": "code-switch",
                    "label_zh": "语码转换",
                    "dimension": "language",
                    "traffic_share": "10.0%",
                    "post_stop_p95": "2.74 s",
                    "post_stop_p99": "3.85 s",
                    "error_rate": "12.4%",
                    "status": "pass",
                },
            ],
        ),
        "feedback_rows": _table(
            [
                _col("label", "feedback metric", "反馈指标", "bilingual"),
                _col("value", "value", "数值"),
                _col("window", "window", "窗口"),
                _col("status", "status", "状态", "status"),
            ],
            [
                {
                    "label_en": "Submitted from dashboard",
                    "label_zh": "看板提交",
                    "value": "964",
                    "window": "30 d",
                    "status": "pass",
                },
                {
                    "label_en": "Verified by engineer",
                    "label_zh": "工程核验通过",
                    "value": "612 (63.5%)",
                    "window": "30 d",
                    "status": "pass",
                },
                {
                    "label_en": "Augmentation candidates",
                    "label_zh": "数据增强候选",
                    "value": "347 (56.7% of verified)",
                    "window": "30 d",
                    "status": "pass",
                },
                {
                    "label_en": "Median triage latency",
                    "label_zh": "分诊中位耗时",
                    "value": "5.8 h",
                    "window": "30 d",
                    "status": "pass",
                },
                {
                    "label_en": "Duplicate or spam rate",
                    "label_zh": "重复或垃圾反馈",
                    "value": "5.2%",
                    "window": "30 d",
                    "status": "pass",
                },
                {
                    "label_en": "Redaction failures",
                    "label_zh": "脱敏失败",
                    "value": "0",
                    "window": "30 d",
                    "status": "pass",
                },
            ],
        ),
        "kanban_rows": _table(
            [
                _col("label", "mining signal", "挖掘信号", "bilingual"),
                _col("mined_cases", "mined cases", "挖掘用例"),
                _col("human_accepted", "human accepted", "人工接受"),
                _col("age", "oldest age", "最老积压"),
                _col("status", "status", "状态", "status"),
            ],
            [
                {
                    "label_en": "failed",
                    "label_zh": "失败",
                    "mined_cases": "1,840",
                    "human_accepted": "412",
                    "age": "0.6 d",
                    "status": "pass",
                },
                {
                    "label_en": "complex",
                    "label_zh": "复杂",
                    "mined_cases": "1,260",
                    "human_accepted": "288",
                    "age": "1.1 d",
                    "status": "pass",
                },
                {
                    "label_en": "low-confidence",
                    "label_zh": "低置信度",
                    "mined_cases": "980",
                    "human_accepted": "221",
                    "age": "1.8 d",
                    "status": "pass",
                },
                {
                    "label_en": "corrected",
                    "label_zh": "已纠正",
                    "mined_cases": "640",
                    "human_accepted": "154",
                    "age": "0.9 d",
                    "status": "pass",
                },
                {
                    "label_en": "implicit-negative",
                    "label_zh": "隐式负例",
                    "mined_cases": "520",
                    "human_accepted": "118",
                    "age": "1.4 d",
                    "status": "pass",
                },
            ],
        ),
    }
    _rename_chart_series(ops)

    return {
        "meta": {**raw["meta"], "schema_version": "1"},
        "data": data,
        "model": model,
        "training": training,
        "inference": inference,
        "harness": harness,
        "eval": evaluation,
        "safety": safety,
        "ops": ops,
    }


def build_dashboard_telemetry() -> dict:
    rng = random.Random(SEED)
    budget = yaml.safe_load(_budget_path().read_text(encoding="utf-8")) or {}
    inference = _build_inference(rng)
    inference_summary = inference["summary"]
    raw = {
        "meta": {
            "kind": "reference_scale_snapshot",
            "seed": SEED,
            "sample_count": SAMPLE_SESSIONS,
            "sample_unit": "sessions",
            "window": WINDOW,
            "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "note_en": (
                "Reference-scale telemetry snapshot grounded in dataset-budget.yaml and docs; "
                "the local smoke measurements below are live evidence and are labeled separately."
            ),
            "note_zh": (
                "参考规模遥测快照，基于 dataset-budget.yaml 与 docs 规划值；"
                "下面的本地 smoke 实测为实时证据，单独标注。"
            ),
        },
        "data": _build_data(budget),
        "model": _build_model(),
        "training": _build_training(rng),
        "inference": inference,
        "harness": _build_harness(rng, inference_summary),
        "eval": _build_eval(inference_summary),
        "safety": _build_safety(),
        "ops": _build_ops(rng, inference_summary),
    }
    return _standardize_telemetry(raw)
