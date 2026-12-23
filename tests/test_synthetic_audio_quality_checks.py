from hkvoiceagent.data.synthetic_audio_quality_checks import (
    check_answer_contamination,
    check_distortion,
    check_distribution_shift,
    kl_divergence,
    text_similarity,
)


def test_distortion_gate_bounds():
    ok, _ = check_distortion("打开车窗并播放音乐", "打开车窗并播放音乐")
    assert ok
    ok, reason = check_distortion("打开车窗并播放音乐", "完全不同的另一句话内容")
    assert not ok and "distorted" in reason
    ok, reason = check_distortion("open the window", "open the window", max_similarity=0.99)
    assert not ok and "near-duplicate" in reason


def test_text_similarity_range():
    assert text_similarity("", "") == 1.0
    assert 0.0 <= text_similarity("abc", "abd") <= 1.0


def test_kl_identical_histograms_near_zero():
    p = {"a": 0.5, "b": 0.5}
    assert kl_divergence(p, p) < 1e-4


def test_distribution_shift_gate():
    ref_lengths = [float(x) for x in range(1, 61)]
    ref_langs = ["zh"] * 70 + ["en"] * 30
    ok, detail = check_distribution_shift(
        ref_lengths[::2], ref_lengths, ["zh"] * 21 + ["en"] * 9, ref_langs
    )
    assert ok and detail["length_kl"] <= 0.15
    ok, detail = check_distribution_shift([1.0] * 30, ref_lengths, ["yue"] * 30, ref_langs)
    assert not ok and detail["lang_kl"] > 0.15


def test_answer_contamination_gate():
    eval_texts = ["the navigation route to the airport avoids the ring road tunnel"]
    leaked = "the navigation route to the airport avoids the ring road tunnel"
    ok, overlap = check_answer_contamination(leaked, eval_texts, n=8)
    assert not ok and overlap > 0.2
    ok, overlap = check_answer_contamination(
        "please lower the temperature by two degrees in the rear zone", eval_texts, n=8
    )
    assert ok and overlap == 0.0


def test_answer_contamination_short_text():
    ok, _ = check_answer_contamination("打开车窗", ["请帮我打开车窗好吗"], n=8)
    assert not ok
    ok, _ = check_answer_contamination("关闭天窗", ["请帮我打开车窗好吗"], n=8)
    assert ok
