"""Full-duplex session manager: who speaks when on two open audio channels.

The orchestration layer of full-duplex interaction (docs/full-duplex.md): user
and agent channels stay open at the same time, and this policy decides when the
agent speaks, yields or chimes in - instead of a turn loop where one side holds
the floor until done. Public reference: OpenAI GPT-Live's full-duplex design
(listen and speak simultaneously, `speech_eagerness` pacing, native barge-in).
Pure python over event timestamps: no audio, deterministic, CPU-testable.
"""

from __future__ import annotations

from dataclasses import dataclass

from hkvoiceagent.harness.trajectory_schema import DuplexEvent

RAW_EVENT_KINDS = (
    "user_speech_start",
    "user_speech_end",
    "user_hesitation",
    "agent_speech_start",
    "agent_speech_end",
)


@dataclass
class DuplexPolicy:
    """Pacing and rollback contract; defaults are plan constants to calibrate at kickoff.

    `speech_eagerness` is the GPT-Live-style pacing knob in [0, 1]: higher means
    sooner backchannels and chime-ins. `commit_lag_s` is the rollback boundary
    shared with streaming partial commit (docs/inference-serving.md): speech
    older than this is committed and never rolled back, only the tail is.
    """

    speech_eagerness: float = 0.5
    commit_lag_s: float = 0.8
    yield_deadline_s: float = 0.3
    stop_latency_s: float = 0.2
    min_overlap_s: float = 0.15
    backchannel_cooldown_s: float = 4.0
    backchannel_min_eagerness: float = 0.35
    chime_in_min_eagerness: float = 0.5

    def __post_init__(self) -> None:
        if not 0.0 <= self.speech_eagerness <= 1.0:
            raise ValueError("speech_eagerness must be in [0, 1]")
        for name in (
            "commit_lag_s",
            "yield_deadline_s",
            "stop_latency_s",
            "min_overlap_s",
            "backchannel_cooldown_s",
        ):
            if getattr(self, name) < 0.0:
                raise ValueError(f"{name} must be >= 0")

    @property
    def backchannel_delay_s(self) -> float:
        """Higher eagerness chimes in sooner after the user starts talking."""
        return round(0.6 - 0.3 * self.speech_eagerness, 3)


class FullDuplexSessionManager:
    """Run a scripted channel timeline into a duplex event log with agent decisions.

    Input: raw events (RAW_EVENT_KINDS). Output: the same events plus decisions
    interleaved by timestamp - barge_in / yield_to_user with commit-or-discard
    rollback accounting, backchannels, proactive interjections, double-talk
    windows, and floor restore after sub-min_overlap_s noise blips.
    """

    def __init__(self, policy: DuplexPolicy | None = None) -> None:
        self.policy = policy or DuplexPolicy()

    def run(self, script: list[DuplexEvent]) -> list[DuplexEvent]:
        policy = self.policy
        log: list[tuple[float, int, DuplexEvent]] = []
        seq = 0

        def emit(t_s: float, channel: str, kind: str, detail: str = "") -> None:
            nonlocal seq
            seq += 1
            log.append(
                (
                    t_s,
                    seq,
                    DuplexEvent(t_s=round(t_s, 3), channel=channel, kind=kind, detail=detail),
                )
            )

        agent_speaking = False
        agent_start = 0.0
        user_speaking = False
        user_start = 0.0
        in_double_talk = False
        awaiting_blip_verdict = False
        last_backchannel = float("-inf")

        for event in sorted(script, key=lambda item: item.t_s):
            if event.kind not in RAW_EVENT_KINDS:
                raise ValueError(f"script events must be raw, got: {event.kind}")
            seq += 1
            log.append((event.t_s, seq, event))
            t = event.t_s

            if event.kind == "agent_speech_start":
                if user_speaking:
                    emit(t, "system", "double_talk_start")
                    in_double_talk = True
                agent_speaking = True
                agent_start = t
            elif event.kind == "agent_speech_end":
                if agent_speaking:
                    agent_speaking = False
                    if in_double_talk:
                        emit(t, "system", "double_talk_end")
                        in_double_talk = False
            elif event.kind == "user_speech_start":
                if agent_speaking:
                    t_yield = t + policy.stop_latency_s
                    spoken = t_yield - agent_start
                    committed = max(0.0, spoken - policy.commit_lag_s)
                    discarded = spoken - committed
                    emit(t, "system", "barge_in")
                    if not in_double_talk:
                        emit(t, "system", "double_talk_start")
                    emit(t_yield, "agent", "yield_to_user")
                    emit(t_yield, "system", "double_talk_end")
                    if committed > 0:
                        emit(t_yield, "agent", "speech_committed", f"{committed:.2f}s")
                    if discarded > 0:
                        emit(t_yield, "agent", "speech_discarded", f"{discarded:.2f}s")
                    agent_speaking = False
                    in_double_talk = False
                    awaiting_blip_verdict = True
                else:
                    if (
                        policy.speech_eagerness >= policy.backchannel_min_eagerness
                        and t - last_backchannel >= policy.backchannel_cooldown_s
                    ):
                        emit(t + policy.backchannel_delay_s, "agent", "backchannel")
                        last_backchannel = t
                user_speaking = True
                user_start = t
            elif event.kind == "user_speech_end":
                if user_speaking and awaiting_blip_verdict:
                    awaiting_blip_verdict = False
                    if t - user_start < policy.min_overlap_s:
                        # noise blip: give the floor back to the unfinished turn
                        resumed = t + 0.1
                        emit(resumed, "agent", "agent_speech_start", "resume_after_blip")
                        agent_speaking = True
                        agent_start = resumed
                user_speaking = False
            elif event.kind == "user_hesitation" and (
                not agent_speaking and policy.speech_eagerness >= policy.chime_in_min_eagerness
            ):
                emit(t, "agent", "proactive_interjection")

        return [event for _, _, event in sorted(log, key=lambda item: (item[0], item[1]))]


def run_full_duplex_script(
    script: list[DuplexEvent], policy: DuplexPolicy | None = None
) -> list[DuplexEvent]:
    """One call from script to duplex event log."""
    return FullDuplexSessionManager(policy).run(script)
