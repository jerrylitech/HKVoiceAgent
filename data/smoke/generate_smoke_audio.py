"""Generate the local smoke seed corpus: 3 short synthesized WAV clips + manifest.

The clips are deterministic (seeded RNG), 16 kHz mono 16-bit PCM, copyright-free
(synthesized tones, CC0). Each clip holds three speech-like bursts separated by
silence, so the funnel's VAD stage has real regions to find, and each manifest
row carries word timestamps matching those bursts so the align stage keeps them.
Output: data/smoke/audio/*.wav, data/smoke/manifest.jsonl, data/smoke/sources.json.
"""

from __future__ import annotations

import argparse
import json
import math
import pathlib
import random
import struct
import wave

SAMPLE_RATE = 16_000
CLIP_S = 9.9
BURST_STARTS_S = (0.5, 3.7, 6.9)
BURST_S = 2.5
NOISE_AMP = 0.005
SPEECH_AMP = 0.3

CLIPS = (
    {
        "id": "smoke-yue",
        "lang": "yue",
        "transcript": "今日天气唔错，我哋去公园行下啦",
        "words": ("今日天气唔错", "我哋去公园", "行下啦"),
    },
    {
        "id": "smoke-zh",
        "lang": "zh",
        "transcript": "今天天气不错，我们去公园走走吧",
        "words": ("今天天气不错", "我们去公园", "走走吧"),
    },
    {
        "id": "smoke-en",
        "lang": "en",
        "transcript": "The weather is nice today, let us take a walk in the park.",
        "words": ("The weather is nice", "today let us", "take a walk in the park."),
    },
)

SOURCES = {
    "smoke-synth": {
        "license_status": "open",
        "license_ref": "CC0-1.0",
        "use": "smoke-test seed audio, synthesized tones, no recordings",
    }
}


def _burst_sample(t_in_burst: float, rng: random.Random) -> float:
    """Speech-like voiced burst: harmonic stack with syllable-rate envelope + noise."""
    syllable = 0.55 + 0.45 * math.sin(2.0 * math.pi * 3.0 * t_in_burst)
    voiced = sum(
        math.sin(2.0 * math.pi * f * t_in_burst) / (i + 1) for i, f in enumerate((220, 440, 660))
    )
    return SPEECH_AMP * syllable * (voiced / 2.0) + NOISE_AMP * (2.0 * rng.random() - 1.0)


def synth_clip(clip: dict, rng: random.Random) -> list[float]:
    total = int(CLIP_S * SAMPLE_RATE)
    samples = [NOISE_AMP * (2.0 * rng.random() - 1.0) for _ in range(total)]
    for start_s in BURST_STARTS_S:
        start = int(start_s * SAMPLE_RATE)
        for offset in range(int(BURST_S * SAMPLE_RATE)):
            samples[start + offset] += _burst_sample(offset / SAMPLE_RATE, rng)
    return [max(-1.0, min(1.0, s)) for s in samples]


def write_wav(path: pathlib.Path, samples: list[float]) -> None:
    pcm = struct.pack(f"<{len(samples)}h", *(int(s * 32767.0) for s in samples))
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes(pcm)


def manifest_row(clip: dict, audio_path: str) -> dict:
    words = [
        {
            "word": word,
            "start": round(BURST_STARTS_S[i] + 0.1, 3),
            "end": round(BURST_STARTS_S[i] + BURST_S - 0.1, 3),
        }
        for i, word in enumerate(clip["words"])
    ]
    return {
        "id": clip["id"],
        "source": "smoke-synth",
        "audio_path": audio_path,
        "duration_s": CLIP_S,
        "sample_rate": SAMPLE_RATE,
        "lang": clip["lang"],
        "transcript": clip["transcript"],
        "alignment": words,
        "snr_db": 35.0,
        "zone": "home",
        "noise_profile": "quiet",
        "license_ref": "CC0-1.0",
        "release_version": "smoke",
    }


def generate(out_dir: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path]:
    audio_dir = out_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(42)
    rows = []
    for clip in CLIPS:
        wav_name = f"{clip['id']}.wav"
        write_wav(audio_dir / wav_name, synth_clip(clip, rng))
        rows.append(manifest_row(clip, str(audio_dir / wav_name)))
    manifest_path = out_dir / "manifest.jsonl"
    manifest_path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
    )
    sources_path = out_dir / "sources.json"
    sources_path.write_text(json.dumps(SOURCES, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest_path, sources_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", default="data/smoke")
    args = parser.parse_args()
    manifest_path, sources_path = generate(pathlib.Path(args.out_dir))
    print(f"wrote {manifest_path} and {sources_path}")


if __name__ == "__main__":
    main()
