"""CPU tests for the audio funnel: decode, VAD, segmentation, langID, dedup, SNR, license gate."""

from __future__ import annotations

import json
import math
import struct
import wave

from hkvoiceagent.data.audio_funnel import (
    MANIFEST_FIELDS,
    align_segments,
    cut_segments,
    decode_wav,
    detect_language,
    estimate_snr,
    run_funnel,
    to_mono_16k,
    validate_row,
    write_release,
)


def write_wav(path, samples, sample_rate=16000):
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(struct.pack(f"<{len(samples)}h", *[int(x * 32767) for x in samples]))


def tone_with_noise(duration_s=6.0, sample_rate=16000, amp=0.5):
    out = []
    for i in range(int(duration_s * sample_rate)):
        t = i / sample_rate
        speech = amp * math.sin(2 * math.pi * 220 * t) if 1.0 < t < 5.0 else 0.0
        out.append(speech + 0.001 * math.sin(2 * math.pi * 50 * t))
    return out


def test_validate_row_requires_all_manifest_fields():
    assert len(MANIFEST_FIELDS) == 13
    errors = validate_row({"id": "x"})
    assert len(errors) == 12


def test_decode_and_resample(tmp_path):
    path = tmp_path / "clip.wav"
    write_wav(path, tone_with_noise(duration_s=1.0, sample_rate=8000), sample_rate=8000)
    per_channel, sr = decode_wav(path)
    assert sr == 8000
    mono = to_mono_16k(per_channel, sr)
    assert abs(len(mono) - 16000) <= 2


def test_speech_regions_find_speech_not_silence():
    samples = tone_with_noise(duration_s=6.0)
    regions = __import__(
        "hkvoiceagent.data.audio_funnel", fromlist=["speech_regions"]
    ).speech_regions(samples, 16000)
    assert regions, "speech region expected"
    assert regions[0][0] < 2.0 and regions[0][1] > 4.0


def test_cut_segments_bounds():
    assert cut_segments([(0.0, 100.0)], max_s=30.0) == [
        (0.0, 30.0),
        (30.0, 60.0),
        (60.0, 90.0),
        (90.0, 100.0),
    ]
    assert cut_segments([(0.0, 1.0)], min_s=2.0) == []


def test_align_quarantines_without_word_timestamps():
    aligned, quarantined = align_segments([(0.0, 5.0)], [{"word": "hi", "start": 0.1, "end": 0.4}])
    assert quarantined == 0 and aligned
    aligned, quarantined = align_segments([(0.0, 5.0)], [])
    assert quarantined == 1 and not aligned


def test_detect_language_heuristic():
    assert detect_language("turn on the lights") == "en"
    assert detect_language("打开车窗") == "zh"
    assert detect_language("打开车窗 turn on") == "code_switch"
    # Cantonese marker characters (嘅, 冇) tip Han-only text to yue (docs/language-policy.md)
    assert detect_language("幫我導航去最近嘅充電站") == "yue"
    assert detect_language("有冇好食嘅茶餐廳 turn on") == "code_switch"


def test_estimate_snr_orders_noise():
    loud = tone_with_noise(duration_s=3.0, amp=0.5)
    quiet = tone_with_noise(duration_s=3.0, amp=0.05)
    assert estimate_snr(loud, 16000) > estimate_snr(quiet, 16000)


def test_run_funnel_end_to_end(tmp_path):
    path = tmp_path / "clip.wav"
    write_wav(path, tone_with_noise(duration_s=6.0))
    alignment = [
        {"word": w, "start": 1.0 + i * 0.4, "end": 1.3 + i * 0.4}
        for i, w in enumerate(["hello", "world", "hello", "world", "hello"])
    ]
    row = {
        "id": "a1",
        "source": "openslr",
        "audio_path": str(path),
        "duration_s": 6.0,
        "sample_rate": 16000,
        "lang": "en",
        "transcript": "hello world hello world hello",
        "alignment": alignment,
        "snr_db": 20.0,
        "zone": "driver",
        "noise_profile": "idle",
        "license_ref": "CC-BY",
        "release_version": "v0",
    }
    kept, counters = run_funnel([row], {"openslr": {"license_status": "approved"}})
    assert kept, f"expected kept segments, counters={counters}"
    assert counters["decode"]["dropped"] == 0
    assert kept[0]["release_version"] == "v0"

    # pending license never enters a release
    kept_pending, counters_pending = run_funnel([row], {"openslr": {"license_status": "pending"}})
    assert not kept_pending and counters_pending["license"]["dropped"] == 1


def test_run_funnel_drops_corrupt_audio(tmp_path):
    bad = tmp_path / "bad.wav"
    bad.write_bytes(b"not a wav")
    row = {
        "id": "b1",
        "source": "openslr",
        "audio_path": str(bad),
        "duration_s": 1.0,
        "sample_rate": 16000,
        "lang": "en",
        "transcript": "hi",
        "alignment": [],
        "snr_db": 20.0,
        "zone": "driver",
        "noise_profile": "idle",
        "license_ref": "CC-BY",
        "release_version": "v0",
    }
    kept, counters = run_funnel([row], {})
    assert not kept and counters["decode"]["dropped"] == 1


def test_write_release(tmp_path):
    counters = {"snr": {"kept": 1, "dropped": 0}}
    row = {"id": "a1#seg0", "duration_s": 3.0, "transcript": "hello"}
    manifest = write_release([row], counters, tmp_path, "v0-test")
    lines = manifest.read_text().splitlines()
    assert len(lines) == 1 and json.loads(lines[0])["release_version"] == "v0-test"
    assert (tmp_path / "counters-v0-test.json").exists()
