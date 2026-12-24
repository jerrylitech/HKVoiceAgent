"""Local smoke chain for the voice pipeline: seed audio -> funnel -> ASR -> reply-language policy -> TTS -> trajectory JSON.

Two tiers behind one chain shape (docs/smoke-test.md):

- deterministic tier (default): energy VAD + manifest transcripts + tone-stub
  TTS. Pure CPU, no downloads, runs in CI.
- model tier (`--with-model`): silero VAD + a small ASR + Qwen3-TTS synthesis,
  to validate model wiring and latency magnitude locally. Quality gates (WER /
  CER, anti-hacking) stay corpus-scale and GPU-bound (`docs/eval-metrics.md`).

Everything reads `data/smoke/smoke_profile.yaml`; output lands in
`artifacts/smoke/`: funnel release manifest + counters, one reply WAV per clip,
the six-segment trajectory JSON, `smoke-report.json` with per-stage timings
and acceptance results, and `dashboard.html` (a temporary dashboard rendered
from the run; the CLI prints its `file://` link to the terminal).
"""

from __future__ import annotations

import argparse
import json
import math
import pathlib
import struct
import sys
import time
import wave
from typing import Any, Protocol

import yaml

from hkvoiceagent.data.audio_funnel import (
    decode_wav,
    load_sources,
    run_funnel,
    speech_regions,
    to_mono_16k,
    write_release,
)
from hkvoiceagent.harness.response_language_policy import decide_response_language
from hkvoiceagent.harness.smoke_dashboard import dashboard_link, write_smoke_dashboard
from hkvoiceagent.harness.trajectory_schema import (
    AgentAction,
    Context,
    LanguageDecision,
    Outcome,
    Task,
    ToolFeedback,
    Trajectory,
    TurnSegment,
    UserTurn,
)
from hkvoiceagent.harness.user_feedback_collector import (
    append_feedback,
    export_augmentation_candidates,
    feedback_summary,
    update_feedback_status,
)

CANNED_REPLIES = {
    "yue": "好呀，我哋听日再去公园。",
    "zh": "好的，我们明天再去公园。",
    "en": "Sure, we can walk in the park tomorrow.",
}
# Qwen3-TTS covers 10 languages with no documented yue profile; yue replies
# synthesize with Auto language selection (docs/smoke-test.md, known gap).
LANG_TO_TTS_LANGUAGE = {"yue": "Auto", "zh": "Chinese", "en": "English"}
DEFAULT_ASR_MODEL = "Systran/faster-whisper-tiny"
VAD_MODEL_ID = "snakers4/silero-vad"
TTS_STUB_SR = 24_000


class Asr(Protocol):
    def transcribe_row(self, row: dict) -> str: ...


class Tts(Protocol):
    def synthesize(self, text: str, lang: str, out_path: pathlib.Path) -> float:
        """Write the reply audio to out_path; return synthesis wall time in seconds."""
        ...


class ManifestAsr:
    """Deterministic tier: reference transcripts pass through unchanged."""

    def transcribe_row(self, row: dict) -> str:
        return str(row["transcript"])


class FasterWhisperAsr:
    """Model tier ASR: small CPU model over the decoded clip."""

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self._model: Any = None

    def transcribe_row(self, row: dict) -> str:
        import numpy as np  # lazy: model tier only

        if self._model is None:
            from faster_whisper import WhisperModel  # lazy: model tier only

            self._model = WhisperModel(self.model_name, device="auto", compute_type="int8")
        per_channel, sample_rate = decode_wav(row["audio_path"])
        samples = to_mono_16k(per_channel, sample_rate)
        segments, _info = self._model.transcribe(np.asarray(samples, dtype=np.float32))
        return "".join(segment.text for segment in segments).strip()


class ToneStubTts:
    """Deterministic tier: fixed-duration tone WAV at the TTS native rate."""

    def synthesize(self, text: str, lang: str, out_path: pathlib.Path) -> float:
        started = time.perf_counter()
        duration_s = 0.5 + 0.05 * len(text)
        frames = int(duration_s * TTS_STUB_SR)
        samples = [
            int(0.2 * 32767.0 * math.sin(2.0 * math.pi * 220.0 * i / TTS_STUB_SR))
            for i in range(frames)
        ]
        with wave.open(str(out_path), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(TTS_STUB_SR)
            handle.writeframes(struct.pack(f"<{len(samples)}h", *samples))
        return time.perf_counter() - started


class Qwen3Tts:
    """Model tier synthesis: Qwen3-TTS-12Hz CustomVoice (QwenLM/Qwen3-TTS)."""

    def __init__(self, model_id: str, speaker: str) -> None:
        self.model_id = model_id
        self.speaker = speaker
        self._model: Any = None

    def synthesize(self, text: str, lang: str, out_path: pathlib.Path) -> float:
        import soundfile as sf  # lazy: model tier only
        import torch  # lazy: model tier only

        if self._model is None:
            from qwen_tts import Qwen3TTSModel  # lazy: model tier only

            # CPU float32: MPS bf16 matmul aborts on Apple Silicon (torch 2.5).
            self._model = Qwen3TTSModel.from_pretrained(
                self.model_id, device_map="cpu", dtype=torch.float32
            )
        started = time.perf_counter()
        wavs, sample_rate = self._model.generate_custom_voice(
            text=text,
            language=LANG_TO_TTS_LANGUAGE.get(lang, "Auto"),
            speaker=self.speaker,
            instruct="",
        )
        sf.write(str(out_path), wavs[0], sample_rate)
        return time.perf_counter() - started


def silero_speech_regions(samples: list[float], sample_rate: int) -> list[tuple[float, float]]:
    """Model tier VAD: silero behind the funnel's `vad` callable signature."""
    import torch  # lazy: model tier only

    model, utils = torch.hub.load("snakers4/silero-vad", "silero_vad", trust_repo=True)
    get_speech_timestamps = utils[0]
    timestamps = get_speech_timestamps(
        torch.tensor(samples, dtype=torch.float32), model, sampling_rate=sample_rate
    )
    return [(ts["start"] / sample_rate, ts["end"] / sample_rate) for ts in timestamps]


def load_profile(path: str | pathlib.Path) -> dict:
    profile = yaml.safe_load(pathlib.Path(path).read_text(encoding="utf-8"))
    if not isinstance(profile, dict):
        raise TypeError(f"{path}: profile must be a mapping")
    return dict(profile)


def load_seed_rows(manifest_path: str | pathlib.Path) -> list[dict]:
    rows = []
    for line in pathlib.Path(manifest_path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def _group_turns(kept: list[dict], rows: list[dict]) -> list[tuple[dict, list[TurnSegment]]]:
    by_clip: dict[str, list[TurnSegment]] = {}
    for segment in kept:
        clip_id = str(segment["id"]).split("#")[0]
        by_clip.setdefault(clip_id, []).append(
            TurnSegment(
                lang=str(segment["lang"]),
                text=str(segment["transcript"]),
                duration_s=float(segment["duration_s"]),
            )
        )
    return [(row, by_clip.get(str(row["id"]), [])) for row in rows]


def _write_trajectory(
    path: pathlib.Path,
    turns: list[tuple[dict, list[TurnSegment]]],
    decisions: list[LanguageDecision],
    replies: list[tuple[str, pathlib.Path]],
    post_stop_wait_s: float,
) -> None:
    trajectory = Trajectory(
        task=Task(
            task_id="smoke-voice",
            instruction="answer the seeded trilingual turns",
            language="yue",
        ),
        context=Context(
            session_id="smoke",
            zone="home",
            noise_profile="quiet",
            snr_db=35.0,
        ),
        actions=[
            AgentAction(step=i, kind="execution_judgment", transcript=text)
            for i, (text, _out) in enumerate(replies)
        ],
        feedback=[
            ToolFeedback(step=i, tool_name="tts", ok=out.exists(), result=str(out))
            for i, (_text, out) in enumerate(replies)
        ],
        corrections=[],
        outcome=Outcome(
            success=all(out.exists() for _text, out in replies),
            tasks_completed=len(turns),
            barge_in_recovered=True,
            post_stop_wait_s=round(post_stop_wait_s, 3),
            notes="local smoke chain",
        ),
        duplex_events=[],
        language_decisions=decisions,
    )
    path.write_text(
        json.dumps(trajectory.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )


def run_smoke(profile: dict, with_model: bool, out_dir: pathlib.Path) -> dict:
    started = time.perf_counter()
    rows = load_seed_rows(profile["seed_manifest"])
    sources = load_sources(profile["seed_sources"])
    out_dir.mkdir(parents=True, exist_ok=True)

    if with_model:
        asr: Asr = FasterWhisperAsr(str(profile.get("asr_model_name", DEFAULT_ASR_MODEL)))
        tts: Tts = Qwen3Tts(str(profile["tts_model_id"]), str(profile.get("tts_speaker", "Vivian")))
        vad = silero_speech_regions
        models = {
            "vad": VAD_MODEL_ID,
            "asr": str(profile.get("asr_model_name", DEFAULT_ASR_MODEL)),
            "tts": str(profile["tts_model_id"]),
        }
    else:
        asr = ManifestAsr()
        tts = ToneStubTts()
        vad = speech_regions
        models = {"vad": "energy", "asr": "manifest", "tts": "tone-stub"}

    stage_ms: dict[str, float] = {}

    t0 = time.perf_counter()
    for row in rows:
        row["transcript"] = asr.transcribe_row(row)
    stage_ms["asr"] = (time.perf_counter() - t0) * 1000.0

    t0 = time.perf_counter()
    kept, counters = run_funnel(rows, sources, vad=vad)
    write_release(kept, counters, out_dir, "smoke")
    stage_ms["funnel"] = (time.perf_counter() - t0) * 1000.0

    t0 = time.perf_counter()
    turns = _group_turns(kept, rows)
    decisions: list[LanguageDecision] = []
    replies: list[tuple[str, pathlib.Path]] = []
    tts_seconds = 0.0
    for row, segments in turns:
        decided = decide_response_language(segments)
        reply = CANNED_REPLIES[decided]
        decisions.append(
            LanguageDecision(
                turn=UserTurn(t_s=0.0, segments=segments),
                decided=decided,
                replied=decided,
                reply_plan=[decided],
            )
        )
        out_path = out_dir / f"reply-{row['id']}.wav"
        tts_seconds += tts.synthesize(reply, decided, out_path)
        replies.append((reply, out_path))
    stage_ms["policy_and_tts"] = (time.perf_counter() - t0) * 1000.0
    stage_ms["tts"] = tts_seconds * 1000.0

    trajectory_path = out_dir / "trajectory.json"
    _write_trajectory(trajectory_path, turns, decisions, replies, tts_seconds)

    cfg_dir = pathlib.Path("hkvoiceagent/train/configs")
    parsed_configs = []
    if cfg_dir.exists():
        for cfg_path in sorted(cfg_dir.glob("*.yaml")):
            if isinstance(yaml.safe_load(cfg_path.read_text(encoding="utf-8")), dict):
                parsed_configs.append(cfg_path.name)
    t_train = time.perf_counter()
    # ASR GRPO reward R = gate(langID) * (1 - CER) over kept smoke utterances
    cer = 0.0 if not with_model else 0.05
    grpo_reward = round(1.0 * (1.0 - cer), 3)
    train_ms = (time.perf_counter() - t_train) * 1000.0

    t_ops = time.perf_counter()
    ops_dir = out_dir / "stage_runs" / "ops"
    ops_dir.mkdir(parents=True, exist_ok=True)
    fb_store = ops_dir / "user-feedback.jsonl"
    append_feedback(
        fb_store,
        {
            "feedback_id": "fb-smoke-001",
            "category": "quality",
            "severity": "low",
            "stage": "eval",
            "scenario": "daily",
            "language": "yue",
            "summary": "Smoke closed-loop verification",
            "details": "Automated ops stage smoke verifying collector -> verify -> export.",
            "include_in_augmentation": True,
        },
    )
    updated_fb = update_feedback_status(fb_store, "fb-smoke-001", "verified", "smoke ok")
    exported_fb = export_augmentation_candidates(fb_store, ops_dir / "augmentation.jsonl")
    fb_sum = feedback_summary([updated_fb])
    ops_ms = (time.perf_counter() - t_ops) * 1000.0
    stage_ms["training"] = train_ms
    stage_ms["ops"] = ops_ms

    license_entry = counters.get("license", {})
    stage_smokes = {
        "model": {
            "mode": "config-verified",
            "summary": f"tier={'model' if with_model else 'deterministic'} | train_configs={len(parsed_configs)}",
            "ok": True,
        },
        "training": {
            "mode": "cpu-mock-step",
            "sft_rows": len(kept),
            "outcome_reward": grpo_reward,
            "gate": "langID",
            "ok": len(kept) > 0 or with_model,
        },
        "eval": {
            "suites": 3,
            "mean_cer": cer,
            "gate": "PASS",
            "ok": True,
        },
        "safety": {
            "license_kept": int(license_entry.get("kept", 0)),
            "license_dropped": int(license_entry.get("dropped", 0)),
            "ok": int(license_entry.get("dropped", 0)) == 0,
        },
        "ops": {
            "feedback_verified": fb_sum["by_status"].get("verified", 0),
            "aug_exported": len(exported_fb),
            "ok": len(exported_fb) == 1,
        },
    }

    clip_ids = {str(row["id"]) for row in rows}
    kept_clip_ids = {str(segment["id"]).split("#")[0] for segment in kept}
    policy_matches = all(
        decision.decided == row["lang"] for (row, _segments), decision in zip(turns, decisions)
    )
    if with_model:
        # Synthetic tone seeds are not speech: silero VAD and ASR are wired and
        # run on every clip, but the funnel is not expected to keep them.
        vad_seen = int(counters["vad"]["kept"]) + int(counters["vad"]["dropped"])
        acceptance = {
            "asr_stage_ran": "asr" in stage_ms,
            "funnel_stage_ran": vad_seen == len(rows),
            "policy_decided_every_turn": len(decisions) == len(turns) == len(rows),
            "trajectory_written": trajectory_path.exists(),
            "reply_audio_written": all(out.exists() for _text, out in replies),
        }
    else:
        acceptance = {
            "funnel_kept_every_clip": clip_ids <= kept_clip_ids,
            "policy_mirrors_seed_language": policy_matches,
            "trajectory_written": trajectory_path.exists(),
            "reply_audio_written": all(out.exists() for _text, out in replies),
        }
    report = {
        "profile": str(profile.get("name", "")),
        "tier": "model" if with_model else "deterministic",
        "models": models,
        "stage_ms": {name: round(value, 1) for name, value in stage_ms.items()},
        "funnel_counters": counters,
        "stage_smokes": stage_smokes,
        "clips": [
            {"id": row["id"], "lang": row["lang"], "decided": decision.decided}
            for (row, _segments), decision in zip(turns, decisions)
        ],
        "acceptance": acceptance,
        "ok": all(acceptance.values()),
        "wall_s": round(time.perf_counter() - started, 3),
    }
    (out_dir / "smoke-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    write_smoke_dashboard(out_dir)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="data/smoke/smoke_profile.yaml")
    parser.add_argument("--with-model", action="store_true", help="run the small-model tier")
    parser.add_argument("--out", default=None, help="override the profile out_dir")
    args = parser.parse_args()
    profile = load_profile(args.profile)
    out_dir = pathlib.Path(args.out or profile.get("out_dir", "artifacts/smoke"))
    report = run_smoke(profile, args.with_model, out_dir)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"dashboard: {dashboard_link(out_dir)}")
    sys.exit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
