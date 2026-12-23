"""Duplex interaction metrics over a duplex event log (docs/eval-metrics.md).

Pure arithmetic on timestamps - barge-in stop latency, interruption
correctness, double-talk resolution, chime-in timing, backchannel coverage -
so every full-duplex gate is testable on CPU like the rest of the eval
contract. The log is produced by `hkvoiceagent/harness/full_duplex_session_manager.py`
or restored from online sessions via the same schema.
"""

from __future__ import annotations

from hkvoiceagent.harness.trajectory_schema import DuplexEvent


def _stats(values: list[float]) -> dict:
    if not values:
        return {"count": 0, "mean": 0.0, "p50": 0.0, "p95": 0.0, "max": 0.0}
    ordered = sorted(values)

    def percentile(pct: float) -> float:
        rank = max(1, min(len(ordered), int(-(-pct * len(ordered) // 1))))
        return ordered[rank - 1]

    return {
        "count": len(ordered),
        "mean": sum(ordered) / len(ordered),
        "p50": percentile(0.50),
        "p95": percentile(0.95),
        "max": ordered[-1],
    }


def _first_after(
    events: list[DuplexEvent], start: int, kinds: tuple[str, ...]
) -> DuplexEvent | None:
    for later in events[start + 1 :]:
        if later.kind in kinds:
            return later
    return None


def barge_in_stop_latency(events: list[DuplexEvent]) -> dict:
    """Seconds from each barge_in until the agent yields the floor (p50/p95/max)."""
    latencies: list[float] = []
    for index, event in enumerate(events):
        if event.kind != "barge_in":
            continue
        yield_event = _first_after(events, index, ("yield_to_user",))
        if yield_event is not None:
            latencies.append(yield_event.t_s - event.t_s)
    return _stats(latencies)


def interruption_correctness(events: list[DuplexEvent], yield_deadline_s: float = 0.3) -> dict:
    """Per barge_in: yielded within the deadline and the rollback accounting ran.

    Rollback accounting means a speech_committed / speech_discarded pair
    follows the yield - only the uncommitted tail may be discarded, and every
    floor change must account for what was already spoken.
    """
    count = correct = 0
    for index, event in enumerate(events):
        if event.kind != "barge_in":
            continue
        count += 1
        yield_event = _first_after(events, index, ("yield_to_user",))
        if yield_event is None:
            continue
        accounted = (
            _first_after(events, index, ("speech_committed", "speech_discarded")) is not None
        )
        if accounted and yield_event.t_s - event.t_s <= yield_deadline_s + 1e-9:
            correct += 1
    return {"count": count, "correct": correct, "rate": 1.0 if count == 0 else correct / count}


def double_talk_resolution(events: list[DuplexEvent]) -> dict:
    """Every double-talk window must close with a clear floor decision (yield)."""
    windows = resolved = 0
    open_index: int | None = None
    for index, event in enumerate(events):
        if event.kind == "double_talk_start":
            windows += 1
            open_index = index
        elif event.kind == "double_talk_end" and open_index is not None:
            window = events[open_index : index + 1]
            if any(item.kind == "yield_to_user" for item in window):
                resolved += 1
            open_index = None
    return {
        "windows": windows,
        "resolved": resolved,
        "rate": 1.0 if windows == 0 else resolved / windows,
    }


def proactive_interjection_timing(events: list[DuplexEvent], window_s: float = 2.0) -> dict:
    """Latency from a user hesitation cue to the agent's chime-in; missed cues counted."""
    cues = interjections = missed = 0
    latencies: list[float] = []
    for index, event in enumerate(events):
        if event.kind != "user_hesitation":
            continue
        cues += 1
        found = False
        for later in events[index + 1 :]:
            if later.t_s - event.t_s > window_s:
                break
            if later.kind == "proactive_interjection":
                interjections += 1
                latencies.append(later.t_s - event.t_s)
                found = True
                break
        if not found:
            missed += 1
    return {
        "cues": cues,
        "interjections": interjections,
        "missed": missed,
        "mean_latency_s": sum(latencies) / len(latencies) if latencies else 0.0,
    }


def backchannel_coverage(events: list[DuplexEvent], min_utterance_s: float = 1.0) -> dict:
    """Long user utterances while the agent listens should draw a backchannel."""
    opportunities = emitted = 0
    agent_speaking = False
    for index, event in enumerate(events):
        if event.kind == "agent_speech_start":
            agent_speaking = True
        elif event.kind in ("agent_speech_end", "yield_to_user"):
            agent_speaking = False
        elif event.kind == "user_speech_start" and not agent_speaking:
            end_event = _first_after(events, index, ("user_speech_end",))
            if end_event is None or end_event.t_s - event.t_s < min_utterance_s:
                continue
            opportunities += 1
            if any(
                later.kind == "backchannel" and event.t_s < later.t_s <= end_event.t_s
                for later in events[index + 1 :]
            ):
                emitted += 1
    return {
        "opportunities": opportunities,
        "emitted": emitted,
        "rate": 1.0 if opportunities == 0 else emitted / opportunities,
    }
