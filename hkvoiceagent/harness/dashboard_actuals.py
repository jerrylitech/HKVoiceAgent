"""Actual local smoke snapshots for the HK Voice Agent dashboard tabs.

Every section reads files produced by the local smoke run plus repository
configs. Missing artifacts render as empty or explicit not-run values rather
than synthetic reference-scale data.
"""

from __future__ import annotations

import collections
import json
import pathlib
from datetime import UTC, datetime

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _read_json(path: pathlib.Path) -> dict:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _read_jsonl(path: pathlib.Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.open(encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def _read_yaml(path: pathlib.Path) -> dict:
    if not path.exists():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return {}
    return data if isinstance(data, dict) else {}


def _read_text(path: pathlib.Path) -> str:
    if not path.exists():
        return ""
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def _table(columns: list[dict], rows: list[dict]) -> dict:
    return {"columns": columns, "rows": rows}


def _col(key: str, label_en: str, label_zh: str, cell_format: str = "text") -> dict:
    return {"key": key, "label_en": label_en, "label_zh": label_zh, "format": cell_format}


def _kpi(
    label_en: str,
    label_zh: str,
    value: object,
    unit: str = "",
    sub_en: str = "",
    sub_zh: str = "",
    status: str = "info",
) -> dict:
    return {
        "label_en": label_en,
        "label_zh": label_zh,
        "value": str(value),
        "unit": unit,
        "sub_en": sub_en,
        "sub_zh": sub_zh or sub_en,
        "status": status,
    }


def _kv(label_en: str, label_zh: str, value: object) -> dict:
    return {"label_en": label_en, "label_zh": label_zh, "value": str(value)}


def _int(value: object) -> int:
    try:
        return int(float(str(value)))
    except (TypeError, ValueError):
        return 0


def _float(value: object) -> float:
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return 0.0


def _frac(part: int, total: int) -> str:
    if total <= 0:
        return "0.0%"
    return f"{100.0 * part / total:.1f}%"


def _stage_ms(report: dict) -> dict[str, float]:
    return {str(k): _float(v) for k, v in (report.get("stage_ms") or {}).items()}


def _funnel_stage_rows(counters: dict, stage_order: list[str] | None = None) -> list[dict]:
    order = stage_order or list(counters.keys())
    rows = []
    for stage in order:
        entry = counters.get(stage, {})
        rows.append(
            {
                "stage_en": stage,
                "stage_zh": stage,
                "kept": f"{_int(entry.get('kept', 0))}",
                "dropped": f"{_int(entry.get('dropped', 0))}",
            }
        )
    return rows


def _manifest_rows(smoke: pathlib.Path) -> list[dict]:
    rows = _read_jsonl(smoke / "manifest-smoke.jsonl")
    if rows:
        return rows
    return _read_jsonl(smoke.parent.parent / "data" / "smoke" / "manifest.jsonl")


def _clip_key(row: dict) -> str:
    row_id = str(row.get("id", ""))
    return row_id.split("#", 1)[0] if "#" in row_id else row_id


def build_actual_data_snapshot(
    smoke: pathlib.Path | None = None,
    root: pathlib.Path | None = None,
) -> dict:
    smoke_dir = smoke if smoke is not None else ROOT / "artifacts" / "smoke"
    counters = _read_json(smoke_dir / "counters-smoke.json")
    manifest = _manifest_rows(smoke_dir)
    stages = counters.get("stages") or {}

    clips: dict[str, list[dict]] = collections.OrderedDict()
    for row in manifest:
        clips.setdefault(_clip_key(row), []).append(row)
    segments = len(manifest)
    clip_count = len(clips)
    total_duration = sum(_float(row.get("duration_s")) for row in manifest)
    hours = (
        _float(counters.get("hours"))
        if counters.get("hours") is not None
        else total_duration / 3600.0
    )

    lang_counts: collections.Counter[str] = collections.Counter()
    zone_counts: collections.Counter[str] = collections.Counter()
    noise_counts: collections.Counter[str] = collections.Counter()
    license_counts: collections.Counter[str] = collections.Counter()
    source_counts: collections.Counter[str] = collections.Counter()
    snr_values: list[float] = []
    for row in manifest:
        lang = str(row.get("lang", ""))
        lang_counts[lang] += 1
        zone_counts[str(row.get("zone", ""))] += 1
        noise_counts[str(row.get("noise_profile", ""))] += 1
        license_counts[str(row.get("license_ref", ""))] += 1
        source_counts[str(row.get("source", ""))] += 1
        snr_values.append(_float(row.get("snr_db")))

    stage_rows = list(stages.keys())
    kept_values = [_int((stages.get(stage) or {}).get("kept", 0)) for stage in stage_rows]
    dropped_values = [_int((stages.get(stage) or {}).get("dropped", 0)) for stage in stage_rows]
    funnel_kept = kept_values[-1] if kept_values else 0
    funnel_dropped = sum(dropped_values)

    kpis = [
        _kpi(
            "Manifest segments",
            "manifest 片段",
            segments,
            "segments",
            f"{clip_count} clips | {source_counts.most_common(1)[0][0] if source_counts else '-'}",
            f"{clip_count} 条 clip | {source_counts.most_common(1)[0][0] if source_counts else '-'}",
            "ok" if segments else "warn",
        ),
        _kpi(
            "Manifest duration",
            "manifest 时长",
            f"{total_duration:.1f}",
            "s",
            f"{hours:.4f} h total | sample_rate 16 kHz",
            f"合计 {hours:.4f} 小时 | 采样率 16 kHz",
            "info",
        ),
        _kpi(
            "Funnel kept clips",
            "漏斗保留 clip",
            funnel_kept,
            "clips",
            f"{len(stage_rows)} stages | {funnel_dropped} dropped",
            f"{len(stage_rows)} 个阶段 | 丢弃 {funnel_dropped}",
            "ok" if stage_rows and funnel_dropped == 0 else "warn",
        ),
        _kpi(
            "License gate",
            "许可门禁",
            ", ".join(sorted(license_counts)) or "-",
            "",
            f"{sum(license_counts.values())} segments with declared license_ref",
            f"{sum(license_counts.values())} 个片段均声明 license_ref",
            "ok" if license_counts else "warn",
        ),
    ]

    subset_rows = []
    for source in sorted(source_counts):
        source_rows = [row for row in manifest if str(row.get("source", "")) == source]
        source_clips = {_clip_key(row) for row in source_rows}
        subset_rows.append(
            {
                "source": source,
                "clips": f"{len(source_clips)}",
                "segments": f"{len(source_rows)}",
                "duration_s": f"{sum(_float(row.get('duration_s')) for row in source_rows):.1f}",
                "license": ", ".join(
                    sorted({str(row.get("license_ref", "")) for row in source_rows})
                ),
                "use": "local seed audio (synthesized tones)",
            }
        )
    subsets = _table(
        [
            _col("source", "source", "来源"),
            _col("clips", "clips", "clip 数", "num"),
            _col("segments", "segments", "片段数", "num"),
            _col("duration_s", "duration (s)", "时长 (s)", "num"),
            _col("license", "license", "许可"),
            _col("use", "use", "用途"),
        ],
        subset_rows,
    )

    funnel = _table(
        [
            _col("stage", "stage", "阶段", "bilingual"),
            _col("kept", "kept", "保留"),
            _col("dropped", "dropped", "丢弃"),
        ],
        _funnel_stage_rows(stages, stage_rows),
    )

    mix_rows = []
    for lang in sorted(lang_counts):
        lang_rows = [row for row in manifest if str(row.get("lang", "")) == lang]
        duration = sum(_float(row.get("duration_s")) for row in lang_rows)
        mix_rows.append(
            {
                "language": lang,
                "segments": f"{lang_counts[lang]}",
                "clips": f"{len({_clip_key(row) for row in lang_rows})}",
                "duration_s": f"{duration:.1f}",
                "share": _frac(len(lang_rows), segments),
            }
        )
    mix = _table(
        [
            _col("language", "language", "语种"),
            _col("clips", "clips", "clip 数", "num"),
            _col("segments", "segments", "片段数", "num"),
            _col("duration_s", "duration (s)", "时长 (s)", "num"),
            _col("share", "share", "占比", "num"),
        ],
        mix_rows,
    )

    profile_charts = [
        {
            "title_en": "Language distribution (manifest segments)",
            "title_zh": "语种分布（manifest 片段）",
            "bins": [{"label": key, "count": count} for key, count in sorted(lang_counts.items())],
            "color": "#0969da",
        },
        {
            "title_en": "Zone distribution (manifest segments)",
            "title_zh": "场景分布（manifest 片段）",
            "bins": [{"label": key, "count": count} for key, count in sorted(zone_counts.items())],
            "color": "#1a7f37",
        },
        {
            "title_en": "Noise profile distribution (manifest segments)",
            "title_zh": "噪声分布（manifest 片段）",
            "bins": [{"label": key, "count": count} for key, count in sorted(noise_counts.items())],
            "color": "#8250df",
        },
        {
            "title_en": "SNR bands (manifest segments)",
            "title_zh": "SNR 区间（manifest 片段）",
            "bins": [
                {"label": "< 20 dB", "count": sum(1 for value in snr_values if value < 20)},
                {"label": "20-30 dB", "count": sum(1 for value in snr_values if 20 <= value < 30)},
                {"label": ">= 30 dB", "count": sum(1 for value in snr_values if value >= 30)},
            ],
            "color": "#bf8700",
        },
    ]

    browser_samples = []
    manifest_table_rows = []
    for index, row in enumerate(manifest):
        sample_id = str(row.get("id") or f"segment-{index}")
        lang = str(row.get("lang", ""))
        zone = str(row.get("zone", ""))
        noise = str(row.get("noise_profile", ""))
        license_ref = str(row.get("license_ref", ""))
        transcript = str(row.get("transcript", ""))
        duration_text = f"{_float(row.get('duration_s')):.1f}"
        snr = f"{_float(row.get('snr_db')):.2f}"
        alignment = row.get("alignment") or []
        words = ", ".join(str(item.get("word", "")) for item in alignment if isinstance(item, dict))
        browser_samples.append(
            {
                "sample_id": sample_id,
                "facets": {
                    "lang": lang,
                    "zone": zone,
                    "noise": noise,
                    "license": license_ref,
                },
                "cells": {
                    "sample_id": sample_id,
                    "lang": lang,
                    "duration_s": duration_text,
                    "zone": zone,
                    "snr_db": snr,
                    "license": license_ref,
                },
                "details": [
                    {
                        "label_en": "Original transcript",
                        "label_zh": "原始文本",
                        "value": transcript,
                    },
                    {
                        "label_en": "Audio path",
                        "label_zh": "音频路径",
                        "value": str(row.get("audio_path", "")),
                    },
                    {"label_en": "Source", "label_zh": "来源", "value": str(row.get("source", ""))},
                    {"label_en": "Alignment words", "label_zh": "对齐词", "value": words},
                    {"label_en": "SNR", "label_zh": "SNR", "value": f"{snr} dB"},
                    {"label_en": "Zone", "label_zh": "场景", "value": zone},
                    {"label_en": "Noise profile", "label_zh": "噪声", "value": noise},
                    {
                        "label_en": "Release",
                        "label_zh": "发布版本",
                        "value": str(row.get("release_version", "")),
                    },
                    {
                        "label_en": "SHA-256",
                        "label_zh": "SHA-256",
                        "value": str(row.get("audio_sha256", "")),
                    },
                    {
                        "label_en": "Raw manifest record",
                        "label_zh": "原始 manifest 记录",
                        "value": json.dumps(row, ensure_ascii=False, indent=2),
                    },
                ],
            }
        )
        manifest_table_rows.append(
            {
                "id": sample_id,
                "lang": lang,
                "duration_s": duration_text,
                "snr_db": snr,
                "zone": zone,
                "noise": noise,
                "license": license_ref,
                "transcript": transcript,
            }
        )

    dataset = {
        "key": "smoke",
        "title_en": "Manifest segments",
        "title_zh": "Manifest 片段",
        "columns": [
            _col("sample_id", "segment", "片段", "id"),
            _col("lang", "language", "语种", "pill"),
            _col("duration_s", "duration (s)", "时长 (s)", "num"),
            _col("zone", "zone", "场景", "pill"),
            _col("snr_db", "SNR (dB)", "SNR (dB)", "num"),
            _col("license", "license", "许可"),
        ],
        "filters": [
            {
                "key": "lang",
                "label_en": "Language",
                "label_zh": "语种",
                "options": [
                    {"value": key, "label_en": key, "label_zh": key} for key in sorted(lang_counts)
                ],
            },
            {
                "key": "zone",
                "label_en": "Zone",
                "label_zh": "场景",
                "options": [
                    {"value": key, "label_en": key, "label_zh": key} for key in sorted(zone_counts)
                ],
            },
            {
                "key": "noise",
                "label_en": "Noise",
                "label_zh": "噪声",
                "options": [
                    {"value": key, "label_en": key, "label_zh": key} for key in sorted(noise_counts)
                ],
            },
            {
                "key": "license",
                "label_en": "License",
                "label_zh": "许可",
                "options": [
                    {"value": key, "label_en": key, "label_zh": key}
                    for key in sorted(license_counts)
                ],
            },
        ],
        "samples": browser_samples,
        "empty_text_en": "No manifest segments match the selected filters.",
        "empty_text_zh": "没有符合当前筛选条件的 manifest 片段。",
    }

    manifest_table = _table(
        [
            _col("id", "segment", "片段"),
            _col("lang", "language", "语种"),
            _col("duration_s", "duration (s)", "时长 (s)", "num"),
            _col("snr_db", "SNR (dB)", "SNR (dB)", "num"),
            _col("zone", "zone", "场景"),
            _col("noise", "noise", "噪声"),
            _col("license", "license", "许可"),
            _col("transcript", "transcript", "文本"),
        ],
        manifest_table_rows,
    )

    annotation_rows = []
    for clip_id, clip_segments in clips.items():
        first = clip_segments[0]
        annotation_rows.append(
            {
                "clip": clip_id,
                "lang": str(first.get("lang", "")),
                "segments": f"{len(clip_segments)}",
                "duration_s": f"{sum(_float(row.get('duration_s')) for row in clip_segments):.1f}",
                "transcript": str(first.get("transcript", "")),
                "status": "unreviewed",
            }
        )
    annotation = _table(
        [
            _col("clip", "clip", "clip"),
            _col("lang", "language", "语种"),
            _col("segments", "segments", "片段数", "num"),
            _col("duration_s", "duration (s)", "时长 (s)", "num"),
            _col("transcript", "transcript", "文本"),
            _col("status", "review status", "审核状态", "pill"),
        ],
        annotation_rows,
    )

    return {
        "kpis": kpis,
        "subsets": subsets,
        "funnel": funnel,
        "mix": mix,
        "profile_charts": profile_charts,
        "dataset_browser": dataset,
        "manifest": manifest_table,
        "annotation": annotation,
        "counters": {
            "release_version": counters.get("release_version", ""),
            "hours": hours,
            "stages": stages,
        },
    }


def build_actual_model_snapshot(
    smoke: pathlib.Path | None = None,
    root: pathlib.Path | None = None,
) -> dict:
    smoke_dir = smoke if smoke is not None else ROOT / "artifacts" / "smoke"
    base = root if root is not None else ROOT
    report = _read_json(smoke_dir / "smoke-report.json")
    profile = _read_yaml(base / "data" / "smoke" / "smoke_profile.yaml")
    models = report.get("models") or {}
    stage_smoke = (report.get("stage_smokes") or {}).get("model") or {}
    config_dir = base / "hkvoiceagent" / "train" / "configs"
    config_paths = sorted(config_dir.glob("*.yaml")) if config_dir.exists() else []

    model_rows = [
        {
            "component": name,
            "adapter": str(value),
            "tier": str(profile.get(f"{name}", "")),
            "mode": "local adapter",
        }
        for name, value in models.items()
    ]
    model_table = _table(
        [
            _col("component", "component", "组件"),
            _col("adapter", "adapter / model", "适配器 / 模型", "code"),
            _col("tier", "profile setting", "profile 配置"),
            _col("mode", "mode", "模式"),
        ],
        model_rows,
    )

    tier_rows = [
        {
            "label": "profile",
            "value": str(profile.get("name", report.get("profile", ""))),
        },
        {
            "label": "tier",
            "value": str(report.get("tier", "")),
        },
        {
            "label": "ASR model name",
            "value": str(profile.get("asr_model_name", "-")),
        },
        {
            "label": "TTS model id",
            "value": str(profile.get("tts_model_id", "-")),
        },
        {
            "label": "TTS tokenizer id",
            "value": str(profile.get("tts_tokenizer_id", "-")),
        },
    ]

    config_rows = []
    for path in config_paths:
        rel = path.relative_to(base).as_posix()
        text = _read_text(path)
        config_rows.append(
            {
                "config": rel,
                "mode": "plan-only" if "plan-only" in text else "profile",
                "bytes": f"{len(text.encode('utf-8'))}",
                "Original config": text,
            }
        )
    config_table = _table(
        [
            _col("config", "config", "配置文件"),
            _col("mode", "mode", "模式"),
            _col("bytes", "bytes", "字节数", "num"),
        ],
        config_rows,
    )

    kpis = [
        _kpi(
            "Serving tier",
            "服务档位",
            str(report.get("tier", "-")),
            "",
            f"profile {profile.get('name', report.get('profile', '-'))}",
            f"profile {profile.get('name', report.get('profile', '-'))}",
            "info",
        ),
        _kpi(
            "Model adapters",
            "模型适配器",
            len(model_rows),
            "components",
            "vad / asr / tts",
            "vad / asr / tts",
            "ok" if model_rows else "warn",
        ),
        _kpi(
            "Config check",
            "配置校验",
            "pass" if stage_smoke.get("ok") else "fail",
            "",
            str(stage_smoke.get("summary", "not run")),
            str(stage_smoke.get("summary", "not run")),
            "ok" if stage_smoke.get("ok") else "warn",
        ),
        _kpi(
            "Training configs",
            "训练配置",
            len(config_rows),
            "files",
            "ms-swift / verl plan-only configs",
            "ms-swift / verl 规划配置",
            "info",
        ),
    ]

    return {
        "kpis": kpis,
        "models": model_table,
        "tiers": _table(
            [
                _col("label", "field", "字段"),
                _col("value", "value", "值", "code"),
            ],
            tier_rows,
        ),
        "configs": config_table,
        "stage_smoke": stage_smoke,
    }


def build_actual_training_snapshot(smoke: pathlib.Path | None = None) -> dict:
    smoke_dir = smoke if smoke is not None else ROOT / "artifacts" / "smoke"
    report = _read_json(smoke_dir / "smoke-report.json")
    training = (report.get("stage_smokes") or {}).get("training") or {}
    stage_ms = _stage_ms(report)
    ok = bool(training.get("ok"))
    config_dir = ROOT / "hkvoiceagent" / "train" / "configs"
    sft_cfg = _read_yaml(config_dir / "sft_asr.yaml")
    dpo_cfg = _read_yaml(config_dir / "dpo_tts.yaml")
    grpo_asr_cfg = _read_yaml(config_dir / "grpo_asr.yaml")
    grpo_agent_cfg = _read_yaml(config_dir / "grpo_agent.yaml")

    def _model(cfg: dict, keys: tuple[str, ...], fallback: str = "") -> str:
        node: object = cfg
        for key in keys:
            node = node.get(key) if isinstance(node, dict) else None
        return str(node) if node else fallback

    def _scale(cfg: dict) -> str:
        trainer = cfg.get("trainer") or {}
        nnodes = trainer.get("nnodes", "-")
        gpus = trainer.get("n_gpus_per_node", "-")
        return f"{nnodes} node(s) x {gpus} GPUs"

    sft_rows = [
        {
            "method": "verl fsdp_sft_trainer",
            "config": "hkvoiceagent/train/configs/sft_asr.yaml",
            "model": _model(sft_cfg, ("model", "path"), "Qwen/Qwen3-ASR-1.7B"),
            "data": "artifacts/sft/asr/train.parquet | val.parquet",
            "lr": _model(sft_cfg, ("train", "optim", "lr"), "-"),
            "scale": _scale(sft_cfg),
            "status": "configured" if sft_cfg else "missing",
        },
        {
            "method": "ms-swift SFT stage",
            "config": "hkvoiceagent/train/configs/dpo_tts.yaml",
            "model": str(dpo_cfg.get("model", "CosyVoice2-0.5B")),
            "data": str(
                (dpo_cfg.get("sft_stage") or {}).get("data", "artifacts/sft/tts/train.jsonl")
            ),
            "lr": "-",
            "scale": _scale(dpo_cfg),
            "status": "configured" if dpo_cfg.get("sft_stage") else "missing",
        },
    ]
    sft = _table(
        [
            _col("method", "method", "方法"),
            _col("config", "config", "配置", "code"),
            _col("model", "model", "模型", "code"),
            _col("data", "data", "数据", "code"),
            _col("lr", "lr", "学习率"),
            _col("scale", "scale", "规模"),
            _col("status", "status", "状态"),
        ],
        sft_rows,
    )

    dpo_rows = [
        {
            "method": "DPO",
            "config": "hkvoiceagent/train/configs/dpo_tts.yaml",
            "model": str(dpo_cfg.get("model", "CosyVoice2-0.5B")),
            "data": str(
                (dpo_cfg.get("dataset") or {}).get("train_files", "artifacts/dpo/tts/pairs.jsonl")
            ),
            "lr": _model(dpo_cfg, ("train", "learning_rate"), "-"),
            "scale": _scale(dpo_cfg),
            "status": "configured" if dpo_cfg else "missing",
            "detail": f"rlhf_type {dpo_cfg.get('rlhf_type', '-')} | beta {dpo_cfg.get('beta', '-')} | UTMOS + NISQA offline labels",
        }
    ]
    dpo = _table(
        [
            _col("method", "method", "方法"),
            _col("config", "config", "配置", "code"),
            _col("model", "model", "模型", "code"),
            _col("data", "data", "数据", "code"),
            _col("lr", "lr", "学习率"),
            _col("scale", "scale", "规模"),
            _col("status", "status", "状态"),
            _col("detail", "detail", "详情"),
        ],
        dpo_rows,
    )

    rl_rows = [
        {
            "method": "GRPO ASR",
            "config": "hkvoiceagent/train/configs/grpo_asr.yaml",
            "model": _model(
                grpo_asr_cfg, ("actor_rollout_ref", "model", "path"), "artifacts/ckpt/sft-asr"
            ),
            "data": str(
                (grpo_asr_cfg.get("data") or {}).get(
                    "train_files", "artifacts/rl/asr/train.parquet"
                )
            ),
            "lr": _model(grpo_asr_cfg, ("actor_rollout_ref", "actor", "optim", "lr"), "-"),
            "scale": _scale(grpo_asr_cfg),
            "status": "configured" if grpo_asr_cfg else "missing",
            "detail": "R = gate(langID) * (1 - CER) | stage gates decode -> align -> langID",
        },
        {
            "method": "GRPO Voice Agent",
            "config": "hkvoiceagent/train/configs/grpo_agent.yaml",
            "model": _model(
                grpo_agent_cfg, ("actor_rollout_ref", "model", "path"), "artifacts/ckpt/sft-agent"
            ),
            "data": str(
                (grpo_agent_cfg.get("data") or {}).get(
                    "train_files", "artifacts/rl/agent/train.parquet"
                )
            ),
            "lr": _model(grpo_agent_cfg, ("actor_rollout_ref", "actor", "optim", "lr"), "-"),
            "scale": _scale(grpo_agent_cfg),
            "status": "configured" if grpo_agent_cfg else "missing",
            "detail": "trajectory 0.5 | process 0.5 | five process steps x 0.1",
        },
    ]
    rl = _table(
        [
            _col("method", "method", "方法"),
            _col("config", "config", "配置", "code"),
            _col("model", "model", "模型", "code"),
            _col("data", "data", "数据", "code"),
            _col("lr", "lr", "学习率"),
            _col("scale", "scale", "规模"),
            _col("status", "status", "状态"),
            _col("detail", "detail", "详情"),
        ],
        rl_rows,
    )

    opd = _table(
        [
            _col("provider", "provider", "提供方"),
            _col("config", "config", "配置", "code"),
            _col("model", "model", "模型", "code"),
            _col("data", "data", "数据", "code"),
            _col("status", "status", "状态"),
            _col("detail", "detail", "详情"),
        ],
        [
            {
                "provider": "Local",
                "config": "docs/training-objectives.md",
                "model": "Qwen/Qwen3-ASR-1.7B <- Whisper-large-v3",
                "data": "artifacts/sft/asr/train.parquet",
                "status": "plan-only",
                "detail": "KL-gap audit first | skip OPD when gap is near zero",
            }
        ],
    )

    kpis = [
        _kpi(
            "Training mode",
            "训练模式",
            str(training.get("mode", "not run")),
            "",
            "CPU mock step from stage_smokes.training",
            "来自 stage_smokes.training 的 CPU mock step",
            "ok" if ok else "warn",
        ),
        _kpi(
            "SFT rows",
            "SFT 行数",
            str(training.get("sft_rows", "-")),
            "",
            "manifest segments in the training step",
            "训练步使用的 manifest 片段",
            "ok" if ok else "warn",
        ),
        _kpi(
            "Outcome reward",
            "结果奖励",
            str(training.get("outcome_reward", "-")),
            "",
            f"gate {training.get('gate', '-')}",
            f"门禁 {training.get('gate', '-')}",
            "ok" if ok else "warn",
        ),
        _kpi(
            "Training stage time",
            "训练阶段耗时",
            f"{stage_ms.get('training', 0.0):g}",
            "ms",
            "stage_ms.training",
            "stage_ms.training",
            "info",
        ),
    ]
    rows = [
        _kv("mode", "模式", training.get("mode", "-")),
        _kv("SFT rows", "SFT 行数", training.get("sft_rows", "-")),
        _kv("outcome reward", "结果奖励", training.get("outcome_reward", "-")),
        _kv("gate", "门禁", training.get("gate", "-")),
        _kv("status", "状态", "ok" if ok else "fail"),
        _kv("stage_ms.training", "stage_ms.training", f"{stage_ms.get('training', 0.0):g} ms"),
    ]
    return {
        "available": bool(report),
        "kpis": kpis,
        "rows": rows,
        "sft": sft,
        "dpo": dpo,
        "rl": rl,
        "opd": opd,
    }


def build_actual_inference_snapshot(smoke: pathlib.Path | None = None) -> dict:
    smoke_dir = smoke if smoke is not None else ROOT / "artifacts" / "smoke"
    report = _read_json(smoke_dir / "smoke-report.json")
    trajectory = _read_json(smoke_dir / "trajectory.json")
    stage_ms = _stage_ms(report)
    clips = report.get("clips") or []
    decisions = trajectory.get("language_decisions") or []
    outcome = trajectory.get("outcome") or {}

    stage_rows = [{"stage": stage, "ms": f"{ms:g}"} for stage, ms in stage_ms.items()]
    actions = [item for item in trajectory.get("actions") or [] if isinstance(item, dict)]
    feedback = [item for item in trajectory.get("feedback") or [] if isinstance(item, dict)]
    decision_list = [item for item in decisions if isinstance(item, dict)]
    clip_rows = []
    for index, clip in enumerate(clips):
        decision = decision_list[index] if index < len(decision_list) else {}
        action = actions[index] if index < len(actions) else {}
        feedback_item = feedback[index] if index < len(feedback) else {}
        rollout = {
            "clip": clip,
            "decision": decision,
            "action": action,
            "feedback": feedback_item,
        }
        clip_rows.append(
            {
                "clip": str(clip.get("id", "")),
                "seed_lang": str(clip.get("lang", "")),
                "decided": str(clip.get("decided", "")),
                "reply_audio": f"reply-{clip.get('id', '')}.wav",
                "Reply transcript": str(action.get("transcript", "")),
                "Reply plan": ", ".join(str(x) for x in decision.get("reply_plan", [])),
                "Rollout": json.dumps(rollout, ensure_ascii=False, indent=2),
            }
        )
    routing = _table(
        [
            _col("clip", "clip", "音频"),
            _col("seed_lang", "seed lang", "种子语言"),
            _col("decided", "decided", "决策语言"),
            _col("reply_audio", "reply audio", "回复音频", "code"),
        ],
        clip_rows,
    )
    guardrail_rows = [
        {"metric": "barge_in_recovered", "value": str(outcome.get("barge_in_recovered", "-"))},
        {"metric": "post_stop_wait_s", "value": str(outcome.get("post_stop_wait_s", "-"))},
        {"metric": "tasks_completed", "value": str(outcome.get("tasks_completed", "-"))},
        {"metric": "trajectory outcome.success", "value": str(outcome.get("success", "-"))},
        {"metric": "language decisions", "value": str(len(decisions))},
    ]
    kpis = [
        _kpi(
            "Profile / tier",
            "profile / 档位",
            f"{report.get('profile', '-')} / {report.get('tier', '-')}",
            "",
            "current smoke run",
            "当前 smoke 运行",
            "info",
        ),
        _kpi(
            "Clips",
            "音频条数",
            len(clips),
            "clips",
            f"{len(decisions)} language decisions",
            f"{len(decisions)} 条语言决策",
            "ok" if clips else "warn",
        ),
        _kpi(
            "TTS stage time",
            "TTS 阶段耗时",
            f"{stage_ms.get('tts', 0.0):g}",
            "ms",
            f"policy_and_tts {stage_ms.get('policy_and_tts', 0.0):g} ms",
            f"policy_and_tts {stage_ms.get('policy_and_tts', 0.0):g} ms",
            "info",
        ),
        _kpi(
            "Total wall",
            "总墙钟",
            str(report.get("wall_s", "-")),
            "s",
            "local wall clock",
            "本地墙钟耗时",
            "ok" if report.get("ok") else "warn",
        ),
    ]
    return {
        "kpis": kpis,
        "timings": _table(
            [
                _col("stage", "stage", "阶段"),
                _col("ms", "ms", "毫秒", "num"),
            ],
            stage_rows,
        ),
        "routing": routing,
        "guardrails": _table(
            [
                _col("metric", "metric", "指标"),
                _col("value", "value", "值", "code"),
            ],
            guardrail_rows,
        ),
    }


def build_actual_harness_snapshot(smoke: pathlib.Path | None = None) -> dict:
    smoke_dir = smoke if smoke is not None else ROOT / "artifacts" / "smoke"
    report = _read_json(smoke_dir / "smoke-report.json")
    trajectory = _read_json(smoke_dir / "trajectory.json")
    actions = trajectory.get("actions") or []
    feedback = trajectory.get("feedback") or []
    decisions = trajectory.get("language_decisions") or []
    outcome = trajectory.get("outcome") or {}
    task = trajectory.get("task") or {}

    action_rows = [
        {
            "step": str(item.get("step", index)),
            "kind": str(item.get("kind", "")),
            "transcript": str(item.get("transcript", "")),
            "tool": str(item.get("tool_name", "")),
            "Raw action": json.dumps(item, ensure_ascii=False, indent=2),
        }
        for index, item in enumerate(actions)
        if isinstance(item, dict)
    ]
    decision_rows = [
        {
            "seed_lang": ", ".join(
                sorted(
                    {
                        str(seg.get("lang", ""))
                        for seg in (decision.get("turn") or {}).get("segments", [])
                        if isinstance(seg, dict)
                    }
                )
            ),
            "decided": str(decision.get("decided", "")),
            "replied": str(decision.get("replied", "")),
            "reply_plan": ", ".join(str(x) for x in decision.get("reply_plan", [])),
            "Raw rollout": json.dumps(decision, ensure_ascii=False, indent=2),
        }
        for decision in decisions
        if isinstance(decision, dict)
    ]
    feedback_rows = [
        {
            "step": str(item.get("step", index)),
            "tool": str(item.get("tool_name", "")),
            "ok": str(item.get("ok", "")),
            "result": str(item.get("result", "")),
            "latency_ms": str(item.get("latency_ms", "")),
            "Raw feedback": json.dumps(item, ensure_ascii=False, indent=2),
        }
        for index, item in enumerate(feedback)
        if isinstance(item, dict)
    ]
    kpis = [
        _kpi(
            "Actions",
            "动作数",
            len(action_rows),
            "",
            f"task {task.get('task_id', '-')}",
            f"任务 {task.get('task_id', '-')}",
            "ok" if action_rows else "warn",
        ),
        _kpi(
            "Language decisions",
            "语言决策",
            len(decision_rows),
            "",
            "decision mirrors seed language",
            "决策镜像种子语言",
            "ok" if decision_rows else "warn",
        ),
        _kpi(
            "TTS feedback",
            "TTS 反馈",
            sum(1 for item in feedback_rows if item["ok"] == "True"),
            "calls",
            f"{len(feedback_rows)} feedback rows",
            f"{len(feedback_rows)} 行反馈",
            "ok" if feedback_rows else "warn",
        ),
        _kpi(
            "Outcome",
            "结果",
            "success" if outcome.get("success") else "fail",
            "",
            f"tasks_completed {outcome.get('tasks_completed', '-')} | post_stop_wait {outcome.get('post_stop_wait_s', '-')} s",
            f"tasks_completed {outcome.get('tasks_completed', '-')} | post_stop_wait {outcome.get('post_stop_wait_s', '-')} s",
            "ok" if outcome.get("success") else "warn",
        ),
    ]
    return {
        "kpis": kpis,
        "task": _table(
            [
                _col("field", "field", "字段"),
                _col("value", "value", "值"),
            ],
            [
                {"field": "task_id", "value": str(task.get("task_id", ""))},
                {"field": "instruction", "value": str(task.get("instruction", ""))},
                {"field": "language", "value": str(task.get("language", ""))},
                {
                    "field": "outcome.success",
                    "value": str(outcome.get("success", "")),
                },
                {
                    "field": "outcome.tasks_completed",
                    "value": str(outcome.get("tasks_completed", "")),
                },
                {
                    "field": "barge_in_recovered",
                    "value": str(outcome.get("barge_in_recovered", "")),
                },
                {
                    "field": "post_stop_wait_s",
                    "value": str(outcome.get("post_stop_wait_s", "")),
                },
            ],
        ),
        "actions": _table(
            [
                _col("step", "step", "步骤", "num"),
                _col("kind", "kind", "类型"),
                _col("transcript", "transcript", "文本"),
                _col("tool", "tool", "工具"),
            ],
            action_rows,
        ),
        "language": _table(
            [
                _col("seed_lang", "seed lang", "种子语言"),
                _col("decided", "decided", "决策"),
                _col("replied", "replied", "回复"),
                _col("reply_plan", "reply plan", "回复计划"),
            ],
            decision_rows,
        ),
        "feedback": _table(
            [
                _col("step", "step", "步骤", "num"),
                _col("tool", "tool", "工具"),
                _col("ok", "ok", "成功"),
                _col("result", "result", "结果"),
                _col("latency_ms", "latency ms", "延迟毫秒", "num"),
            ],
            feedback_rows,
        ),
        "report": report,
        "trajectory": trajectory,
    }


def build_actual_eval_snapshot(smoke: pathlib.Path | None = None) -> dict:
    smoke_dir = smoke if smoke is not None else ROOT / "artifacts" / "smoke"
    report = _read_json(smoke_dir / "smoke-report.json")
    trajectory = _read_json(smoke_dir / "trajectory.json")
    evaluation = (report.get("stage_smokes") or {}).get("eval") or {}
    acceptance = report.get("acceptance") or {}
    passed = sum(1 for value in acceptance.values() if value)
    kpis = [
        _kpi(
            "Eval suites",
            "评测套件",
            evaluation.get("suites", "-"),
            "",
            "deterministic eval suites",
            "确定性评测套件",
            "ok" if evaluation.get("ok") else "warn",
        ),
        _kpi(
            "Mean CER",
            "平均 CER",
            evaluation.get("mean_cer", "-"),
            "",
            "manifest transcript baseline",
            "manifest 转写基线",
            "ok" if evaluation.get("gate") == "PASS" else "warn",
        ),
        _kpi(
            "Eval gate",
            "评测门禁",
            str(evaluation.get("gate", "-")),
            "",
            f"{passed} / {len(acceptance)} acceptance checks passed",
            f"{passed} / {len(acceptance)} 项验收检查通过",
            "ok" if evaluation.get("gate") == "PASS" else "warn",
        ),
        _kpi(
            "Outcome success",
            "结果成功",
            str((trajectory.get("outcome") or {}).get("success", "-")),
            "",
            "trajectory outcome",
            "trajectory 结果",
            "ok" if (trajectory.get("outcome") or {}).get("success") else "warn",
        ),
    ]
    acceptance_rows = [
        {
            "check": name,
            "result": "pass" if value else "fail",
        }
        for name, value in acceptance.items()
    ]
    return {
        "kpis": kpis,
        "acceptance": _table(
            [
                _col("check", "check", "检查项", "code"),
                _col("result", "result", "结果", "pill"),
            ],
            acceptance_rows,
        ),
        "summary": _table(
            [
                _col("metric", "metric", "指标"),
                _col("value", "value", "值"),
            ],
            [
                {"metric": "suites", "value": str(evaluation.get("suites", "-"))},
                {"metric": "mean_cer", "value": str(evaluation.get("mean_cer", "-"))},
                {"metric": "gate", "value": str(evaluation.get("gate", "-"))},
                {"metric": "ok", "value": str(evaluation.get("ok", "-"))},
            ],
        ),
        "report": report,
        "trajectory": trajectory,
    }


def build_actual_safety_snapshot(smoke: pathlib.Path | None = None) -> dict:
    smoke_dir = smoke if smoke is not None else ROOT / "artifacts" / "smoke"
    report = _read_json(smoke_dir / "smoke-report.json")
    counters = _read_json(smoke_dir / "counters-smoke.json")
    stages = counters.get("stages") or {}
    license_entry = stages.get("license") or {}
    safety = (report.get("stage_smokes") or {}).get("safety") or {}
    acceptance = report.get("acceptance") or {}
    kept = safety.get("license_kept", _int(license_entry.get("kept", 0)))
    dropped = safety.get("license_dropped", _int(license_entry.get("dropped", 0)))
    ok = bool(safety.get("ok", False))
    gates = [
        {
            "gate": "license",
            "result": f"kept {kept} | dropped {dropped}",
            "status": "pass" if dropped == 0 and ok else "fail",
        },
        {
            "gate": "funnel_kept_every_clip",
            "result": str(acceptance.get("funnel_kept_every_clip", "-")),
            "status": "pass" if acceptance.get("funnel_kept_every_clip") else "fail",
        },
        {
            "gate": "trajectory_written",
            "result": str(acceptance.get("trajectory_written", "-")),
            "status": "pass" if acceptance.get("trajectory_written") else "fail",
        },
        {
            "gate": "reply_audio_written",
            "result": str(acceptance.get("reply_audio_written", "-")),
            "status": "pass" if acceptance.get("reply_audio_written") else "fail",
        },
    ]
    policy = [
        {"policy": "manifest license_ref", "value": "CC0-1.0 (data/smoke/sources.json)"},
        {"policy": "seed audio", "value": "synthesized tones, no recordings"},
        {"policy": "audio egress", "value": "no audio uploaded by dashboard"},
        {"policy": "feedback secrets", "value": "form never requests audio or credentials"},
        {"policy": "red-team suite", "value": "not run locally; pre-release playbook only"},
    ]
    kpis = [
        _kpi(
            "License kept",
            "许可保留",
            kept,
            "clips",
            f"{dropped} dropped",
            f"丢弃 {dropped}",
            "ok" if dropped == 0 and ok else "warn",
        ),
        _kpi(
            "Safety stage",
            "安全阶段",
            "pass" if ok else "fail",
            "",
            "stage_smokes.safety",
            "stage_smokes.safety",
            "ok" if ok else "warn",
        ),
        _kpi(
            "Acceptance checks",
            "验收检查",
            sum(1 for value in acceptance.values() if value),
            f"/ {len(acceptance)}",
            "current smoke run",
            "当前 smoke 运行",
            "ok" if acceptance and all(acceptance.values()) else "warn",
        ),
        _kpi(
            "Red-team",
            "红队",
            "not run",
            "",
            "pre-release playbook only",
            "仅发布前 playbook",
            "info",
        ),
    ]
    return {
        "kpis": kpis,
        "gates": _table(
            [
                _col("gate", "gate", "门禁", "code"),
                _col("result", "result", "结果"),
                _col("status", "status", "状态", "pill"),
            ],
            gates,
        ),
        "policy": _table(
            [
                _col("policy", "policy", "策略"),
                _col("value", "value", "值"),
            ],
            policy,
        ),
    }


def build_actual_ops_snapshot(
    smoke: pathlib.Path | None = None,
    root: pathlib.Path | None = None,
) -> dict:
    smoke_dir = smoke if smoke is not None else ROOT / "artifacts" / "smoke"
    base = root if root is not None else ROOT
    report = _read_json(smoke_dir / "smoke-report.json")
    trajectory = _read_json(smoke_dir / "trajectory.json")
    stage_ms = _stage_ms(report)
    ops_smoke = (report.get("stage_smokes") or {}).get("ops") or {}
    feedback_rows = _read_jsonl(smoke_dir / "stage_runs" / "ops" / "user-feedback.jsonl")
    aug_rows = _read_jsonl(smoke_dir / "stage_runs" / "ops" / "augmentation.jsonl")
    prometheus = _read_yaml(base / "hkvoiceagent" / "telemetry" / "prometheus.yml")
    alerts = _read_yaml(base / "hkvoiceagent" / "telemetry" / "alerts.yml")

    scrape_rows = []
    for job in prometheus.get("scrape_configs") or []:
        if not isinstance(job, dict):
            continue
        targets: list[str] = []
        for config in job.get("static_configs") or []:
            if isinstance(config, dict):
                targets.extend(str(item) for item in (config.get("targets") or []))
        scrape_rows.append(
            {
                "job": str(job.get("job_name", "")),
                "metrics_path": str(job.get("metrics_path", "")),
                "targets": ", ".join(targets),
            }
        )
    alert_rows = []
    for group in alerts.get("groups") or []:
        if not isinstance(group, dict):
            continue
        for rule in group.get("rules") or []:
            if not isinstance(rule, dict):
                continue
            alert_rows.append(
                {
                    "group": str(group.get("name", "")),
                    "alert": str(rule.get("alert", "")),
                    "expr": str(rule.get("expr", "")),
                    "for": str(rule.get("for", "")),
                    "severity": str((rule.get("labels") or {}).get("severity", "")),
                }
            )

    timing_rows = [{"stage": stage, "ms": f"{ms:g}"} for stage, ms in stage_ms.items()]
    feedback_table_rows = [
        {
            "feedback_id": str(row.get("feedback_id", "")),
            "stage": str(row.get("stage", "")),
            "status": str(row.get("status", "")),
            "augmentation_candidate": str(row.get("augmentation_candidate", "")),
            "summary": str(row.get("summary", "")),
        }
        for row in feedback_rows
    ]
    kpis = [
        _kpi(
            "Total wall",
            "总墙钟",
            str(report.get("wall_s", "-")),
            "s",
            "local wall clock",
            "本地墙钟耗时",
            "ok" if report.get("ok") else "warn",
        ),
        _kpi(
            "Funnel stage",
            "漏斗阶段",
            f"{stage_ms.get('funnel', 0.0):g}",
            "ms",
            "dominant stage time",
            "主要阶段耗时",
            "info",
        ),
        _kpi(
            "Feedback verified",
            "已核验反馈",
            ops_smoke.get("feedback_verified", 0),
            "",
            f"{len(feedback_rows)} rows in user-feedback.jsonl",
            f"user-feedback.jsonl 共 {len(feedback_rows)} 行",
            "ok" if feedback_rows else "warn",
        ),
        _kpi(
            "Augmentation exported",
            "导出增强",
            ops_smoke.get("aug_exported", 0),
            "",
            f"{len(aug_rows)} rows in augmentation.jsonl",
            f"augmentation.jsonl 共 {len(aug_rows)} 行",
            "ok" if aug_rows else "warn",
        ),
    ]
    return {
        "kpis": kpis,
        "timings": _table(
            [
                _col("stage", "stage", "阶段"),
                _col("ms", "ms", "毫秒", "num"),
            ],
            timing_rows,
        ),
        "feedback": _table(
            [
                _col("feedback_id", "feedback", "反馈", "code"),
                _col("stage", "stage", "阶段"),
                _col("status", "status", "状态", "pill"),
                _col("augmentation_candidate", "augmentation", "增强候选"),
                _col("summary", "summary", "摘要"),
            ],
            feedback_table_rows,
        ),
        "services": _table(
            [
                _col("job", "job", "任务"),
                _col("metrics_path", "metrics path", "指标路径", "code"),
                _col("targets", "targets", "目标"),
            ],
            scrape_rows,
        ),
        "alerts": _table(
            [
                _col("group", "group", "分组"),
                _col("alert", "alert", "告警", "code"),
                _col("expr", "expr", "表达式", "code"),
                _col("for", "for", "持续"),
                _col("severity", "severity", "级别"),
            ],
            alert_rows,
        ),
        "report": report,
        "trajectory": trajectory,
    }


def build_actual_dashboard_telemetry(
    smoke_dir: pathlib.Path | None = None,
    root: pathlib.Path | None = None,
) -> dict:
    smoke = pathlib.Path(smoke_dir) if smoke_dir is not None else ROOT / "artifacts" / "smoke"
    base = pathlib.Path(root) if root is not None else ROOT
    report = _read_json(smoke / "smoke-report.json")
    return {
        "meta": {
            "schema_version": "1",
            "kind": "actual_local_smoke_run",
            "profile": report.get("profile", ""),
            "tier": report.get("tier", ""),
            "wall_s": report.get("wall_s", ""),
            "source": "local smoke artifacts and repository configs",
            "smoke_dir": str(smoke),
            "root": str(base),
            "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        },
        "data": build_actual_data_snapshot(smoke, base),
        "model": build_actual_model_snapshot(smoke, base),
        "training": build_actual_training_snapshot(smoke),
        "inference": build_actual_inference_snapshot(smoke),
        "harness": build_actual_harness_snapshot(smoke),
        "eval": build_actual_eval_snapshot(smoke),
        "safety": build_actual_safety_snapshot(smoke),
        "ops": build_actual_ops_snapshot(smoke, base),
    }
