from hkvoiceagent.eval.speech_metrics import cer, edit_distance, mer, post_stop_wait, wer


def test_edit_distance_basic():
    assert edit_distance(list("kitten"), list("sitting")) == 3
    assert edit_distance([], ["a", "b"]) == 2
    assert edit_distance(["a"], []) == 1


def test_wer_known_values():
    assert wer("open the window", "open the window") == 0.0
    assert wer("open the window", "open window") == 1 / 3
    assert wer("", "") == 0.0
    assert wer("", "hello") == 1.0


def test_cer_ignores_whitespace_and_case():
    assert cer("打开 车窗", "打开车窗") == 0.0
    assert cer("打开车窗", "打开天窗") == 0.25
    assert cer("ABC", "abc") == 0.0


def test_mer_code_switch_units():
    assert mer("打开 spotify", "打开 spotify") == 0.0
    # one CJK char substitution out of 3 units (打, 开, spotify)
    assert mer("打开 spotify", "关闭 spotify") == 2 / 3
    # latin word counted as one unit, not per character
    assert mer("play music", "play muzic") == 0.5


def test_post_stop_wait_aggregation():
    stats = post_stop_wait([2.6, 3.0, 1.0, 32.3])
    assert stats["count"] == 4
    assert stats["max"] == 32.3
    assert stats["p95"] == 32.3
    assert abs(stats["mean"] - 9.725) < 1e-9
    empty = post_stop_wait([])
    assert empty["count"] == 0 and empty["p95"] == 0.0
