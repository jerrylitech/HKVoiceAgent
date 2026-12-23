"""CPU tests for the deterministic local smoke chain (no model downloads)."""

from __future__ import annotations

import json
import pathlib

from data.smoke.generate_smoke_audio import generate
from hkvoiceagent.harness.smoke_voice_pipeline import (
    load_seed_rows,
    run_smoke,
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
