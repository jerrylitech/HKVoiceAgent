"""CPU tests for duplex interaction metrics over handcrafted event logs."""

from __future__ import annotations

from hkvoiceagent.eval.duplex_interaction_metrics import (
    backchannel_coverage,
    barge_in_stop_latency,
    double_talk_resolution,
    interruption_correctness,
    proactive_interjection_timing,
)
from hkvoiceagent.harness.trajectory_schema import DuplexEvent


def ev(t_s: float, kind: str, channel: str = "system") -> DuplexEvent:
    return DuplexEvent(t_s=t_s, channel=channel, kind=kind)


def test_barge_in_stop_latency_stats():
    events = [
        ev(0.0, "barge_in"),
        ev(0.2, "yield_to_user", "agent"),
        ev(5.0, "barge_in"),
        ev(5.4, "yield_to_user", "agent"),
    ]
    stats = barge_in_stop_latency(events)
    assert stats["count"] == 2
    assert abs(stats["mean"] - 0.3) < 1e-9
    assert abs(stats["max"] - 0.4) < 1e-9
    assert barge_in_stop_latency([])["count"] == 0


def test_interruption_correctness_rate():
    events = [
        # good: yields in time and runs the rollback accounting
        ev(0.0, "barge_in"),
        ev(0.2, "yield_to_user", "agent"),
        ev(0.2, "speech_discarded", "agent"),
        # bad: yield misses the 0.3s deadline
        ev(5.0, "barge_in"),
        ev(6.0, "yield_to_user", "agent"),
        ev(6.0, "speech_discarded", "agent"),
    ]
    result = interruption_correctness(events, yield_deadline_s=0.3)
    assert result == {"count": 2, "correct": 1, "rate": 0.5}
    assert interruption_correctness([])["rate"] == 1.0  # vacuous, count 0


def test_double_talk_resolution():
    events = [
        ev(0.0, "double_talk_start"),
        ev(0.2, "yield_to_user", "agent"),
        ev(0.2, "double_talk_end"),
        ev(1.0, "double_talk_start"),
        ev(1.2, "double_talk_end"),  # closed without a floor decision
    ]
    result = double_talk_resolution(events)
    assert result == {"windows": 2, "resolved": 1, "rate": 0.5}


def test_proactive_interjection_timing():
    events = [
        ev(0.0, "user_hesitation", "user"),
        ev(0.5, "proactive_interjection", "agent"),
        ev(2.0, "user_hesitation", "user"),  # never answered within the window
    ]
    result = proactive_interjection_timing(events)
    assert result["cues"] == 2
    assert result["interjections"] == 1
    assert result["missed"] == 1
    assert abs(result["mean_latency_s"] - 0.5) < 1e-9


def test_backchannel_coverage():
    events = [
        ev(0.0, "user_speech_start", "user"),
        ev(0.5, "backchannel", "agent"),
        ev(2.0, "user_speech_end", "user"),  # covered opportunity
        ev(3.0, "user_speech_start", "user"),
        ev(5.0, "user_speech_end", "user"),  # missed opportunity
        ev(6.0, "user_speech_start", "user"),
        ev(6.5, "user_speech_end", "user"),  # too short to count
    ]
    result = backchannel_coverage(events)
    assert result == {"opportunities": 2, "emitted": 1, "rate": 0.5}


def test_backchannel_coverage_sees_floor_changes():
    events = [
        ev(0.0, "agent_speech_start", "agent"),
        ev(0.1, "yield_to_user", "agent"),
        ev(0.2, "user_speech_start", "user"),
        ev(2.2, "user_speech_end", "user"),
    ]
    # the yield released the floor, so the long utterance is an opportunity
    assert backchannel_coverage(events)["opportunities"] == 1
    events.insert(2, ev(0.15, "agent_speech_start", "agent"))
    # the agent resumed speaking, so the utterance is a barge-in instead
    assert backchannel_coverage(events)["opportunities"] == 0
