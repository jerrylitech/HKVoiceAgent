"""CPU tests for the full-duplex session manager: yields, rollbacks and pacing."""

from __future__ import annotations

import pytest

from hkvoiceagent.harness.full_duplex_session_manager import (
    DuplexPolicy,
    FullDuplexSessionManager,
    run_full_duplex_script,
)
from hkvoiceagent.harness.trajectory_schema import DuplexEvent


def raw(t_s: float, kind: str, channel: str = "user", detail: str = "") -> DuplexEvent:
    return DuplexEvent(t_s=t_s, channel=channel, kind=kind, detail=detail)


def kinds_of(events: list[DuplexEvent]) -> list[str]:
    return [event.kind for event in events]


def test_barge_in_yields_and_rolls_back_only_the_tail():
    script = [
        raw(1.0, "agent_speech_start", "agent"),
        raw(5.0, "agent_speech_end", "agent"),
        raw(2.0, "user_speech_start"),
        raw(4.0, "user_speech_end"),
    ]
    events = FullDuplexSessionManager().run(script)
    by_kind = {event.kind: event for event in events}
    assert by_kind["barge_in"].t_s == 2.0
    assert by_kind["yield_to_user"].t_s == 2.2
    # spoken 1.2s - commit lag 0.8s -> 0.40s committed, 0.80s tail discarded
    assert by_kind["speech_committed"].detail == "0.40s"
    assert by_kind["speech_discarded"].detail == "0.80s"
    assert kinds_of(events).count("agent_speech_start") == 1  # no blip resume


def test_short_overlap_resumes_the_floor():
    script = [
        raw(1.0, "agent_speech_start", "agent"),
        raw(5.0, "agent_speech_end", "agent"),
        raw(2.0, "user_speech_start"),
        raw(2.05, "user_speech_end"),  # noise blip below min_overlap_s
    ]
    events = FullDuplexSessionManager().run(script)
    resumes = [event for event in events if event.detail == "resume_after_blip"]
    assert len(resumes) == 1
    assert resumes[0].t_s == 2.15
    assert kinds_of(events).count("yield_to_user") == 1  # blip still yielded first


def test_backchannel_gated_by_eagerness_and_cooldown():
    script = [
        raw(10.0, "user_speech_start"),
        raw(12.0, "user_speech_end"),
        raw(12.5, "user_speech_start"),
        raw(15.0, "user_speech_end"),
    ]
    eager = FullDuplexSessionManager(DuplexPolicy(speech_eagerness=0.5)).run(script)
    backchannels = [event for event in eager if event.kind == "backchannel"]
    assert len(backchannels) == 1  # second utterance inside the 4s cooldown
    assert backchannels[0].t_s == 10.45  # delay 0.6 - 0.3 * eagerness
    calm = FullDuplexSessionManager(DuplexPolicy(speech_eagerness=0.2)).run(script)
    assert kinds_of(calm).count("backchannel") == 0  # below min eagerness


def test_proactive_interjection_gated_by_eagerness_and_floor():
    script = [raw(8.0, "user_hesitation")]
    chime = FullDuplexSessionManager(DuplexPolicy(speech_eagerness=0.6)).run(script)
    assert kinds_of(chime).count("proactive_interjection") == 1
    calm = FullDuplexSessionManager(DuplexPolicy(speech_eagerness=0.4)).run(script)
    assert kinds_of(calm).count("proactive_interjection") == 0
    busy = FullDuplexSessionManager(DuplexPolicy(speech_eagerness=1.0)).run(
        [raw(1.0, "agent_speech_start", "agent"), raw(8.0, "user_hesitation")]
    )
    assert kinds_of(busy).count("proactive_interjection") == 0  # agent holds the floor


def test_run_is_deterministic_and_sorted():
    script = [
        raw(5.0, "user_speech_start"),
        raw(1.0, "agent_speech_start", "agent"),
        raw(7.0, "agent_speech_end", "agent"),
        raw(6.5, "user_speech_end"),
    ]
    first = run_full_duplex_script(script)
    second = run_full_duplex_script(script)
    assert first == second
    times = [event.t_s for event in first]
    assert times == sorted(times)


def test_invalid_policy_and_events_rejected():
    with pytest.raises(ValueError):
        DuplexPolicy(speech_eagerness=1.5)
    with pytest.raises(ValueError):
        DuplexPolicy(commit_lag_s=-1.0)
    with pytest.raises(ValueError):
        FullDuplexSessionManager().run([raw(1.0, "backchannel", "agent")])
    with pytest.raises(ValueError):
        FullDuplexSessionManager().run([raw(1.0, "bogus_event")])
