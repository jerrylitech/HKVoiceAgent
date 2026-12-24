"""Audio funnel: decode -> 16 kHz mono -> VAD -> segment -> align -> langID -> dedup -> SNR -> release.

Pure-python core (stdlib only) so the same stage functions run standalone and
inside the future Ray Data `map_batches` wiring (docs/data-spec.md). Model-backed
stages (silero VAD, whisperX / MFA alignment, langID) plug in through callables;
deterministic built-in fallbacks keep the contract executable on CPU without
models or audio corpora. Corpus-scale runs happen at the production kickoff;
every run reports kept/dropped/hours counters per stage so published numbers
are recomputable.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import struct
import wave
from collections.abc import Callable

MANIFEST_FIELDS = (
    "id",
    "source",
    "audio_path",
    "duration_s",
    "sample_rate",
    "lang",
    "transcript",
    "alignment",
    "snr_db",
    "zone",
    "noise_profile",
    "license_ref",
    "release_version",
)

TARGET_SR = 16_000


class CorruptAudio(ValueError):
    """A decode failure: the file is dropped with a counter, never kept silently."""


def validate_row(row: dict) -> list[str]:
    return [f"missing field: {name}" for name in MANIFEST_FIELDS if name not in row]


def decode_wav(path: str | pathlib.Path) -> tuple[list[list[float]], int]:
    """Decode a PCM WAV into (per-channel float samples in [-1, 1], sample_rate)."""
    with wave.open(str(path), "rb") as wav:
        if wav.getsampwidth() != 2:
            raise CorruptAudio(f"{path}: only 16-bit PCM is supported")
        channels = wav.getnchannels()
        frames = wav.readframes(wav.getnframes())
    if not frames:
        raise CorruptAudio(f"{path}: empty audio")
    ints = struct.unpack(f"<{len(frames) // 2}h", frames)
    scale = 1.0 / 32768.0
    samples = [[ints[i] * scale for i in range(c, len(ints), channels)] for c in range(channels)]
    return samples, wav.getframerate()


def to_mono_16k(per_channel: list[list[float]], sample_rate: int) -> list[float]:
    """Average channels to mono, then linear-interpolate to 16 kHz."""
    length = min(len(ch) for ch in per_channel)
    mono = [sum(ch[i] for ch in per_channel) / len(per_channel) for i in range(length)]
    if sample_rate == TARGET_SR:
        return mono
    duration = length / sample_rate
    out_len = max(1, int(duration * TARGET_SR))
    out = []
    for i in range(out_len):
        pos = i * (length - 1) / max(1, out_len - 1)
        lo = int(pos)
        hi = min(lo + 1, length - 1)
        frac = pos - lo
        out.append(mono[lo] * (1.0 - frac) + mono[hi] * frac)
    return out


def speech_regions(
    samples: list[float],
    sample_rate: int,
    frame_ms: int = 30,
    hangover_s: float = 0.3,
    min_speech_s: float = 0.25,
    margin_db: float = 6.0,
) -> list[tuple[float, float]]:
    """Energy-based VAD: frames above (noise floor + margin) with hangover.

    The production swap-in is silero VAD behind the same signature; this
    fallback keeps the funnel testable without models.
    """
    frame_len = max(1, sample_rate * frame_ms // 1000)
    energies = []
    for frame_start in range(0, len(samples), frame_len):
        chunk = samples[frame_start : frame_start + frame_len]
        energies.append(sum(x * x for x in chunk) / len(chunk) if chunk else 0.0)
    if not energies:
        return []
    sorted_e = sorted(energies)
    noise = sorted_e[max(0, len(sorted_e) // 5 - 1)] or 1e-12
    threshold = noise * (10 ** (margin_db / 10.0))
    frame_s = frame_ms / 1000.0
    regions: list[tuple[float, float]] = []
    start: float | None = None
    last_active = 0.0
    for index, energy in enumerate(energies):
        t = index * frame_s
        if energy >= threshold:
            if start is None:
                start = t
            last_active = t
        elif start is not None and t - last_active > hangover_s:
            regions.append((start, last_active + frame_s))
            start = None
    if start is not None:
        regions.append((start, last_active + frame_s))
    return [(a, b) for a, b in regions if b - a >= min_speech_s]


def cut_segments(
    regions: list[tuple[float, float]], min_s: float = 2.0, max_s: float = 30.0
) -> list[tuple[float, float]]:
    """Cut speech regions into 2-30 s utterances at region boundaries."""
    segments: list[tuple[float, float]] = []
    for start, end in regions:
        cursor = start
        while end - cursor > max_s:
            segments.append((cursor, cursor + max_s))
            cursor += max_s
        if end - cursor >= min_s:
            segments.append((cursor, end))
        elif segments and end - cursor > 0:
            prev_start, _ = segments[-1]
            if end - prev_start <= max_s:
                segments[-1] = (prev_start, end)
    return segments


def align_segments(
    segments: list[tuple[float, float]],
    alignment: list[dict],
    tolerance_s: float = 0.25,
) -> tuple[list[tuple[float, float]], int]:
    """Snap segment bounds to word timestamps; quarantine segments without confident words.

    `alignment` is the manifest's word timestamp list: [{"word", "start", "end"}].
    A segment with no word inside it, or whose nearest word lies beyond
    tolerance, is quarantined (counted), not silently kept.
    """
    aligned: list[tuple[float, float]] = []
    quarantined = 0
    for start, end in segments:
        inside = [
            w
            for w in alignment
            if start - tolerance_s <= w.get("start", -1) and w.get("end", -1) <= end + tolerance_s
        ]
        if not inside:
            quarantined += 1
            continue
        aligned.append((min(w["start"] for w in inside), max(w["end"] for w in inside)))
    return aligned, quarantined


# Cantonese-specific written characters: presence tips CJK text to yue over zh
CANTONESE_MARKERS = set("嘅咗唔喺冇佢嘢嚟咁咩啱嘅")


def detect_language(text: str) -> str:
    """Heuristic langID fallback: yue / zh / en / code_switch from script signals.

    Cantonese marker characters (嘅, 咗, 唔, ...) tip Han-only text to "yue";
    otherwise Han -> "zh", Latin -> "en", and mixed-script text in the middle
    band -> "code_switch". Real langID comes from the funnel's model stage
    (docs/data-spec.md); this only fills gaps.
    """
    if any(c in CANTONESE_MARKERS for c in text):
        latin = sum(1 for c in text if c.isascii() and c.isalpha())
        if latin == 0:
            return "yue"
        return "code_switch"
    cjk = sum(1 for c in text if "一" <= c <= "鿿")
    latin = sum(1 for c in text if c.isascii() and c.isalpha())
    if cjk == 0:
        return "en"
    if latin == 0:
        return "zh"
    ratio = cjk / latin
    if ratio >= 3.0:
        return "zh"
    if ratio <= 1 / 3:
        return "en"
    return "code_switch"


def estimate_snr(samples: list[float], sample_rate: int, frame_ms: int = 30) -> float:
    """RMS SNR estimate: speech frame energy vs noise-floor frame energy, in dB."""
    frame_len = max(1, sample_rate * frame_ms // 1000)
    energies = [
        sum(x * x for x in samples[start : start + frame_len]) / frame_len
        for start in range(0, len(samples), frame_len)
    ]
    energies = [e for e in energies if e > 0]
    if len(energies) < 2:
        return 0.0
    ordered = sorted(energies)
    noise = ordered[len(ordered) // 5] or 1e-12
    speech = ordered[-max(1, len(ordered) // 10)]
    return 10.0 * math.log10(max(speech - noise, 1e-12) / noise)


def audio_sha256(samples: list[float]) -> str:
    payload = struct.pack(f"<{len(samples)}f", *samples)
    return hashlib.sha256(payload).hexdigest()


def transcript_shingles(text: str, n: int = 8) -> set[str]:
    normalized = "".join(c for c in text.lower() if not c.isspace())
    return {normalized[i : i + n] for i in range(max(1, len(normalized) - n + 1))}


def is_duplicate(
    row: dict, seen_hashes: set[str], seen_shingles: list[set[str]], threshold: float = 0.8
) -> bool:
    """Exact SHA-256 on audio, then transcript shingle Jaccard (MinHash LSH at scale)."""
    if row["audio_sha256"] in seen_hashes:
        return True
    shingles = transcript_shingles(row["transcript"])
    if not shingles:
        return False
    return any(
        len(shingles & other) / max(1, len(shingles | other)) >= threshold
        for other in seen_shingles
    )


def license_ok(row: dict, sources: dict[str, dict]) -> bool:
    """A source with license_status: pending never enters a release."""
    entry = sources.get(row["source"], {})
    return entry.get("license_status") != "pending"


def run_funnel(
    rows: list[dict],
    sources: dict[str, dict],
    *,
    snr_floor_db: float = 5.0,
    vad: Callable[[list[float], int], list[tuple[float, float]]] | None = None,
    langid: Callable[[str], str] | None = None,
    min_s: float = 2.0,
    max_s: float = 30.0,
) -> tuple[list[dict], dict]:
    """Run the per-clip funnel; returns (segment rows kept, clip-level stage counters)."""
    vad = vad or speech_regions
    langid = langid or detect_language
    counters = {
        name: {"kept": 0, "dropped": 0}
        for name in ("validate", "license", "decode", "vad", "align", "langid", "dedup", "snr")
    }
    kept: list[dict] = []
    seen_hashes: set[str] = set()
    seen_shingles: list[set[str]] = []
    for row in rows:
        errors = validate_row(row)
        if errors:
            counters["validate"]["dropped"] += 1
            continue
        counters["validate"]["kept"] += 1
        if not license_ok(row, sources):
            counters["license"]["dropped"] += 1
            continue
        counters["license"]["kept"] += 1
        try:
            per_channel, sample_rate = decode_wav(row["audio_path"])
        except (CorruptAudio, FileNotFoundError, wave.Error):
            counters["decode"]["dropped"] += 1
            continue
        counters["decode"]["kept"] += 1
        mono = to_mono_16k(per_channel, sample_rate)
        segments = cut_segments(vad(mono, TARGET_SR), min_s=min_s, max_s=max_s)
        if not segments:
            counters["vad"]["dropped"] += 1
            continue
        counters["vad"]["kept"] += 1
        aligned, _quarantined = align_segments(segments, row.get("alignment") or [])
        if not aligned:
            counters["align"]["dropped"] += 1
            continue
        counters["align"]["kept"] += 1
        lang_segments: list[dict] = []
        for index, (start, end) in enumerate(aligned):
            lang = langid(row["transcript"])
            if row.get("lang") and lang != row["lang"] and lang != "code_switch":
                continue
            start_i = max(0, int(start * TARGET_SR))
            end_i = min(len(mono), int(end * TARGET_SR))
            segment_audio = mono[start_i:end_i] or mono
            segment = {
                **row,
                "id": f"{row['id']}#seg{index}",
                "duration_s": round(end - start, 3),
                "lang": lang,
                "snr_db": round(estimate_snr(mono, TARGET_SR), 2),
            }
            segment["audio_sha256"] = audio_sha256(segment_audio)
            lang_segments.append(segment)
        if not lang_segments:
            counters["langid"]["dropped"] += 1
            continue
        counters["langid"]["kept"] += 1
        dedup_segments: list[dict] = []
        for segment in lang_segments:
            if is_duplicate(segment, seen_hashes, seen_shingles):
                continue
            dedup_segments.append(segment)
        if not dedup_segments:
            counters["dedup"]["dropped"] += 1
            continue
        counters["dedup"]["kept"] += 1
        snr_segments: list[dict] = []
        for segment in dedup_segments:
            if segment["snr_db"] < snr_floor_db:
                continue
            seen_hashes.add(segment["audio_sha256"])
            seen_shingles.append(transcript_shingles(segment["transcript"]))
            snr_segments.append(segment)
        if not snr_segments:
            counters["snr"]["dropped"] += 1
            continue
        counters["snr"]["kept"] += 1
        kept.extend(snr_segments)
    return kept, counters


def write_release(
    kept: list[dict], counters: dict, out_dir: str | pathlib.Path, release_version: str
) -> pathlib.Path:
    """Versioned manifest + counters; releases carry derived rows only, never raw audio."""
    out = pathlib.Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    manifest = out / f"manifest-{release_version}.jsonl"
    with manifest.open("w", encoding="utf-8") as handle:
        for row in kept:
            handle.write(
                json.dumps({**row, "release_version": release_version}, ensure_ascii=False) + "\n"
            )
    hours = sum(row["duration_s"] for row in kept) / 3600.0
    (out / f"counters-{release_version}.json").write_text(
        json.dumps(
            {"release_version": release_version, "hours": round(hours, 4), "stages": counters},
            indent=2,
        )
    )
    return manifest


def load_sources(path: str | pathlib.Path) -> dict[str, dict]:
    """Read sources.yaml-ish JSON fallback: {"name": {license_status: ...}}."""
    data = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    return dict(data)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the audio funnel over a manifest JSONL.")
    parser.add_argument("--manifest", required=True, help="input manifest rows (JSONL)")
    parser.add_argument("--out", required=True, help="release output directory")
    parser.add_argument(
        "--sources", default="", help="license gate table (JSON: name -> license_status)"
    )
    parser.add_argument("--release-version", default="v0-dev")
    parser.add_argument("--snr-floor", type=float, default=5.0)
    args = parser.parse_args()
    rows = [
        json.loads(line)
        for line in pathlib.Path(args.manifest).read_text().splitlines()
        if line.strip()
    ]
    sources = load_sources(args.sources) if args.sources else {}
    kept, counters = run_funnel(rows, sources, snr_floor_db=args.snr_floor)
    manifest = write_release(kept, counters, args.out, args.release_version)
    print(f"kept {len(kept)} segments -> {manifest}")


if __name__ == "__main__":
    main()
