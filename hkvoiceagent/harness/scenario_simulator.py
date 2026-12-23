"""Seeded scenario simulator: deterministic event scripts and six-segment trajectories.

Noise profiles, barge-in timestamps and multi-zone mic gains are drawn from a
seeded RNG so every harness episode is reproducible (docs/harness-sandbox.md).
Scenario families (daily, office, cockpit) each carry their own mic zones and a
trilingual task pool (yue / zh / en), so the cockpit is one family among many
rather than the product's scope. `generate_trilingual_turns` builds Hong Kong
trilingual user turns - mixed languages inside one turn included - and
`simulate_trilingual_trajectory` runs them through the response-language policy
so the episode carries the reply-language decision log (docs/language-policy.md).
`simulate_trajectory` runs the agent-side steps of an episode into the same
six-segment schema the flywheel restores, so simulated and online sessions
cannot drift apart. `generate_duplex_script` / `simulate_duplex_trajectory`
add full-duplex channel timelines (docs/full-duplex.md). Audio rendering is a
downstream plan step.
"""

from __future__ import annotations

import argparse
import json
import random
from dataclasses import asdict, dataclass, field

from hkvoiceagent.harness.full_duplex_session_manager import FullDuplexSessionManager
from hkvoiceagent.harness.response_language_policy import (
    LANGUAGES,
    ResponseLanguagePolicy,
    decide_response_language,
)
from hkvoiceagent.harness.trajectory_schema import (
    AgentAction,
    Context,
    Correction,
    DuplexEvent,
    LanguageDecision,
    Outcome,
    Task,
    ToolFeedback,
    Trajectory,
    TurnSegment,
    UserTurn,
)

# profile -> (snr_db low, snr_db high) for background noise injection
NOISE_PROFILES = {
    "idle": (25.0, 35.0),
    "city": (12.0, 22.0),
    "highway": (5.0, 12.0),
    "rain": (3.0, 10.0),
    "windows_open": (0.0, 6.0),
}


@dataclass
class ScenarioFamily:
    """One scenario family: mic zones plus a trilingual task pool.

    Each task is (instruction, language, tool_name, expected_slots); the task
    pool mixes yue / zh / en instructions so every family exercises the
    trilingual path (docs/language-policy.md).
    """

    zones: tuple[str, ...]
    tasks: dict[str, tuple[str, str, str, dict]]


SCENARIO_FAMILIES: dict[str, ScenarioFamily] = {
    "cockpit": ScenarioFamily(
        zones=("driver", "front_passenger", "rear_left", "rear_right"),
        tasks={
            "nav": ("帮我导航到最近的充电站", "zh", "nav", {"poi": "charging"}),
            "media": (
                "play something from my driving playlist",
                "en",
                "media",
                {"playlist": "driving"},
            ),
            "climate": ("幫我將車廂嘅溫度調低兩度", "yue", "climate", {"delta_c": -2}),
        },
    ),
    "office": ScenarioFamily(
        zones=("presenter", "attendee_left", "attendee_right", "remote"),
        tasks={
            "calendar": (
                "幫我將個會改到下星期三嘅下晝",
                "yue",
                "calendar",
                {"day": "next_wednesday"},
            ),
            "minutes": ("把刚才的讨论整理成会议纪要", "zh", "minutes", {"format": "bullets"}),
            "email": ("draft a reply to the vendor email", "en", "email", {"to": "vendor"}),
        },
    ),
    "daily": ScenarioFamily(
        zones=("user", "companion", "far_field"),
        tasks={
            "translate": ("呢句嘢幫我翻譯做英文", "yue", "translate", {"target_lang": "en"}),
            "payment": ("用我的会员卡买单", "zh", "payment", {"card": "member"}),
            "recommend": (
                "recommend a cha chaan teng nearby",
                "en",
                "recommend",
                {"poi": "restaurant"},
            ),
        },
    ),
}

# canned fragments per language for seeded trilingual turns
TURN_PHRASES: dict[str, tuple[str, ...]] = {
    "yue": ("幫我導航去最近嘅充電站", "凍低兩度", "有冇好食嘅茶餐廳", "翻譯做英文"),
    "zh": ("帮我导航去最近的充电站", "调低两度", "附近有什么好吃的", "翻译成英文"),
    "en": (
        "navigate to the nearest charging station",
        "turn it down two degrees",
        "any good food nearby",
        "translate this to english",
    ),
}


@dataclass
class BargeIn:
    t_s: float
    zone: str
    duration_s: float


@dataclass
class Episode:
    seed: int
    duration_s: float
    noise_profile: str
    snr_db: float
    scenario_family: str
    active_zone: str
    zone_gains: dict = field(default_factory=dict)
    barge_ins: list[BargeIn] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def generate_episode(
    seed: int = 0,
    duration_s: float = 60.0,
    noise_profile: str = "highway",
    max_barge_ins: int = 3,
    scenario_family: str = "cockpit",
) -> Episode:
    """Deterministic episode script: same seed -> same noise, gains and events."""
    if noise_profile not in NOISE_PROFILES:
        raise ValueError(f"unknown noise profile: {noise_profile}")
    if scenario_family not in SCENARIO_FAMILIES:
        raise ValueError(f"unknown scenario family: {scenario_family}")
    if duration_s < 5.0:
        raise ValueError("duration_s must be >= 5.0 to place barge-in events")
    zones = SCENARIO_FAMILIES[scenario_family].zones
    rng = random.Random(seed)
    snr_low, snr_high = NOISE_PROFILES[noise_profile]
    active_zone = rng.choice(zones)
    zone_gains = {
        zone: 1.0 if zone == active_zone else round(rng.uniform(0.1, 0.4), 3) for zone in zones
    }
    count = rng.randint(0, max_barge_ins)
    timestamps = sorted(round(rng.uniform(2.0, duration_s - 2.0), 3) for _ in range(count))
    barge_ins = [
        BargeIn(
            t_s=t,
            zone=rng.choice([z for z in zones if z != active_zone]),
            duration_s=round(rng.uniform(0.5, 2.5), 3),
        )
        for t in timestamps
    ]
    return Episode(
        seed=seed,
        duration_s=duration_s,
        noise_profile=noise_profile,
        snr_db=round(rng.uniform(snr_low, snr_high), 2),
        scenario_family=scenario_family,
        active_zone=active_zone,
        zone_gains=zone_gains,
        barge_ins=barge_ins,
    )


def simulate_trajectory(episode: Episode) -> Trajectory:
    """Run one seeded episode into a six-segment trajectory.

    Deterministic on episode.seed: the task, tool verdicts and recovery
    follow a second RNG stream, so the same seed yields the same trajectory
    and `make sim` is a replayable regression fixture. Tasks come from the
    episode's scenario family and each instruction carries its own language.
    """
    rng = random.Random(episode.seed * 7919 + 1)
    tasks = SCENARIO_FAMILIES[episode.scenario_family].tasks
    task_name, (instruction, language, tool_name, arguments) = rng.choice(sorted(tasks.items()))
    task = Task(
        task_id=f"sim-{episode.seed}-{task_name}",
        instruction=instruction,
        language=language,
        expected_slots=arguments,
    )
    context = Context(
        session_id=f"sim-{episode.seed}",
        zone=episode.active_zone,
        noise_profile=episode.noise_profile,
        snr_db=episode.snr_db,
        history=[],
    )
    actions = [
        AgentAction(step=0, kind="planning", transcript=f"plan: {instruction}"),
        AgentAction(
            step=1, kind="tool_selection", transcript=f"call {tool_name}", tool_name=tool_name
        ),
        AgentAction(step=2, kind="parameter_generation", tool_name=tool_name, arguments=arguments),
    ]
    tool_ok = rng.random() > 0.3
    feedback = [
        ToolFeedback(
            step=2,
            tool_name=tool_name,
            ok=tool_ok,
            result="ok" if tool_ok else "tool timeout",
            latency_ms=round(rng.uniform(80.0, 900.0), 1),
        )
    ]
    corrections: list[Correction] = []
    if tool_ok:
        actions.append(AgentAction(step=3, kind="execution_judgment", transcript="verdict: done"))
    else:
        actions.append(AgentAction(step=3, kind="error_recovery", transcript="retry with fallback"))
        recovered = rng.random() > 0.5
        feedback.append(
            ToolFeedback(
                step=3,
                tool_name=tool_name,
                ok=recovered,
                result="retry ok" if recovered else "retry failed",
            )
        )
        if recovered:
            corrections.append(
                Correction(
                    step=3, source="user", before="tool timeout", after="retry", note="recovered"
                )
            )
    success = all(item.ok for item in feedback)
    outcome = Outcome(
        success=success,
        tasks_completed=1 if success else 0,
        barge_in_recovered=not episode.barge_ins or rng.random() > 0.2,
        post_stop_wait_s=round(rng.uniform(0.2, 1.2), 2),
        notes=f"family={episode.scenario_family} noise={episode.noise_profile} "
        f"snr={episode.snr_db}dB",
    )
    return Trajectory(
        task=task,
        context=context,
        actions=actions,
        feedback=feedback,
        corrections=corrections,
        outcome=outcome,
    )


# Intra-turn code-switch pair classes, product-priority order. The product
# mixes yue / zh / en freely inside one turn (docs/language-policy.md), and
# real corpora cover only yue-en and zh-en, so mixed turns cycle through every
# pair class instead of drawing languages independently and leaving zh-yue and
# trilingual mixes to chance.
CODE_SWITCH_PAIRS: tuple[tuple[str, ...], ...] = (
    ("yue", "en"),
    ("zh", "yue"),
    ("yue", "zh", "en"),
    ("zh", "en"),
)


def generate_trilingual_turns(
    seed: int = 0,
    turns: int = 3,
    scenario_family: str = "cockpit",
) -> list[UserTurn]:
    """Deterministic Hong Kong trilingual user turns ("trilingual mixed listening").

    Each turn holds 1-3 segments labelled yue / zh / en. Mixed turns are drawn
    from `CODE_SWITCH_PAIRS` on a cycle, so a run of mixed turns covers all four
    pair classes (yue-en, zh-yue, yue-zh-en, zh-en); monolingual turns draw one
    language. Segment texts come from the canned per-language fragments,
    durations from the seeded RNG. Same seed -> identical turns.
    """
    if scenario_family not in SCENARIO_FAMILIES:
        raise ValueError(f"unknown scenario family: {scenario_family}")
    if turns < 1:
        raise ValueError("turns must be >= 1")
    rng = random.Random(seed * 131 + 7)
    result: list[UserTurn] = []
    t_s = 1.0
    mixed_seen = 0
    for _ in range(turns):
        languages: tuple[str, ...]
        if rng.choice((True, True, False, False)):
            languages = (rng.choice(LANGUAGES),)
        else:
            languages = CODE_SWITCH_PAIRS[mixed_seen % len(CODE_SWITCH_PAIRS)]
            mixed_seen += 1
        segments = [
            TurnSegment(
                lang=lang,
                text=rng.choice(TURN_PHRASES[lang]),
                duration_s=round(rng.uniform(0.4, 2.5), 3),
            )
            for lang in languages
        ]
        result.append(UserTurn(t_s=round(t_s, 3), segments=segments))
        t_s += sum(segment.duration_s for segment in segments) + rng.uniform(1.0, 3.0)
    return result


def simulate_trilingual_trajectory(
    seed: int = 0,
    turns: int = 3,
    scenario_family: str = "cockpit",
    duration_s: float = 60.0,
) -> Trajectory:
    """Six-segment trajectory plus the reply-language decision log.

    For every seeded user turn the response-language policy decides the reply
    language (explicit override > dominant turn language > Hong Kong default),
    and the simulated reply records what it actually spoke: most replies follow
    the decision, seeded faults drop the language or collapse a mixed reply
    plan, so `language_consistency_metrics` sees non-trivial rates and
    `make trilingual` is a regression fixture (docs/language-policy.md).
    """
    trajectory = simulate_trajectory(
        generate_episode(seed, duration_s, scenario_family=scenario_family)
    )
    rng = random.Random(seed * 7919 + 2)
    policy = ResponseLanguagePolicy()
    decisions: list[LanguageDecision] = []
    for turn in generate_trilingual_turns(seed, turns, scenario_family):
        override = rng.choice(LANGUAGES) if rng.random() < 0.3 else None
        decided = decide_response_language(turn.segments, policy=policy, override=override)
        replied = decided
        if rng.random() < 0.15:
            replied = rng.choice([lang for lang in LANGUAGES if lang != decided])
        reply_plan = [segment.lang for segment in turn.segments]
        languages = set(reply_plan)
        if len(languages) > 1 and rng.random() < 0.2:
            reply_plan = [decided]  # seeded fault: mixed reply plan collapsed
        decisions.append(
            LanguageDecision(
                turn=turn,
                decided=decided,
                replied=replied,
                reply_plan=reply_plan,
            )
        )
    trajectory.language_decisions = decisions
    return trajectory


def generate_duplex_script(
    seed: int = 0,
    duration_s: float = 30.0,
    noise_profile: str = "highway",
    interruptions: int = 2,
) -> list[DuplexEvent]:
    """Deterministic full-duplex channel script: agent turns, user interruptions,
    one noise blip, a hesitation cue and a long listening-phase utterance.

    Raw events only; the session manager decides yields, rollbacks and
    chime-ins (docs/full-duplex.md). Same seed -> identical script.
    """
    if noise_profile not in NOISE_PROFILES:
        raise ValueError(f"unknown noise profile: {noise_profile}")
    if duration_s < 10.0:
        raise ValueError("duration_s must be >= 10.0 to place duplex events")
    if interruptions < 0:
        raise ValueError("interruptions must be >= 0")
    rng = random.Random(seed * 31 + 5)
    events: list[DuplexEvent] = []

    def push(t_s: float, channel: str, kind: str, detail: str = "") -> None:
        events.append(DuplexEvent(t_s=round(t_s, 3), channel=channel, kind=kind, detail=detail))

    response_s = rng.uniform(4.0, 7.0)
    agent_end = 2.0 + response_s
    push(2.0, "agent", "agent_speech_start", "response")
    push(agent_end, "agent", "agent_speech_end", "response")

    interrupt_count = interruptions
    blip_index = rng.randrange(interrupt_count) if interrupt_count else -1
    t_cursor = 2.5
    for index in range(interrupt_count):
        duration = rng.uniform(0.05, 0.12) if index == blip_index else rng.uniform(0.6, 2.0)
        t_start = t_cursor + rng.uniform(0.0, 0.8)
        t_start = min(t_start, max(2.5, agent_end - 0.3))
        if t_start + duration > duration_s - 1.0 or t_start < t_cursor:
            break
        push(t_start, "user", "user_speech_start", "interruption")
        push(t_start + duration, "user", "user_speech_end", "interruption")
        t_cursor = t_start + duration + rng.uniform(0.3, 1.0)

    follow_start = max(agent_end, t_cursor) + rng.uniform(1.5, 3.0)
    push(follow_start - rng.uniform(0.3, 0.8), "user", "user_hesitation", "mid_thought_pause")
    push(follow_start, "user", "user_speech_start", "follow_up")
    follow_end = follow_start + rng.uniform(2.0, 4.0)
    push(follow_end, "user", "user_speech_end", "follow_up")

    if follow_end + 1.5 < duration_s:
        reply_start = follow_end + rng.uniform(0.3, 1.0)
        push(reply_start, "agent", "agent_speech_start", "reply")
        push(reply_start + rng.uniform(1.5, 3.0), "agent", "agent_speech_end", "reply")

    events.sort(key=lambda event: event.t_s)
    return events


def simulate_duplex_trajectory(
    seed: int = 0,
    duration_s: float = 30.0,
    noise_profile: str = "highway",
    interruptions: int = 2,
    scenario_family: str = "cockpit",
) -> Trajectory:
    """Six-segment trajectory plus the duplex event log the manager derives.

    Deterministic on the seed: the base episode, the duplex script and the
    manager decisions all replay bit-for-bit, so `make duplex` is a regression
    fixture for the full-duplex gates (docs/full-duplex.md).
    """
    trajectory = simulate_trajectory(
        generate_episode(seed, duration_s, noise_profile, scenario_family=scenario_family)
    )
    script = generate_duplex_script(seed, duration_s, noise_profile, interruptions)
    manager = FullDuplexSessionManager()
    duplex_events = manager.run(script)
    trajectory.duplex_events = duplex_events
    if trajectory.outcome is not None:
        barge_ins = [event for event in duplex_events if event.kind == "barge_in"]
        trajectory.outcome.barge_in_recovered = not barge_ins or (
            manager.policy.stop_latency_s <= manager.policy.yield_deadline_s
        )
    return trajectory


def main() -> None:
    parser = argparse.ArgumentParser(description="Print a seeded scenario episode script (JSON).")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--duration", type=float, default=60.0)
    parser.add_argument("--profile", default="highway", choices=sorted(NOISE_PROFILES))
    parser.add_argument(
        "--family", default="cockpit", choices=sorted(SCENARIO_FAMILIES), help="scenario family"
    )
    parser.add_argument("--max-barge-ins", type=int, default=3)
    parser.add_argument("--trajectory", action="store_true", help="emit the six-segment trajectory")
    parser.add_argument("--duplex", action="store_true", help="emit a full-duplex channel script")
    parser.add_argument("--interruptions", type=int, default=2, help="duplex script interruptions")
    parser.add_argument(
        "--trilingual", action="store_true", help="emit trilingual turns and reply-language log"
    )
    parser.add_argument("--turns", type=int, default=3, help="trilingual user turns")
    args = parser.parse_args()
    if args.duplex:
        if args.trajectory:
            trajectory = simulate_duplex_trajectory(
                args.seed, args.duration, args.profile, args.interruptions, args.family
            )
            print(json.dumps(trajectory.to_dict(), indent=2))
        else:
            script = generate_duplex_script(
                args.seed, args.duration, args.profile, args.interruptions
            )
            print(json.dumps([asdict(event) for event in script], indent=2))
        return
    if args.trilingual:
        if args.trajectory:
            trajectory = simulate_trilingual_trajectory(
                args.seed, args.turns, args.family, args.duration
            )
            print(json.dumps(trajectory.to_dict(), indent=2))
        else:
            turns = generate_trilingual_turns(args.seed, args.turns, args.family)
            print(json.dumps([asdict(turn) for turn in turns], indent=2))
        return
    episode = generate_episode(
        args.seed, args.duration, args.profile, args.max_barge_ins, args.family
    )
    if args.trajectory:
        print(json.dumps(simulate_trajectory(episode).to_dict(), indent=2))
    else:
        print(json.dumps(episode.to_dict(), indent=2))


if __name__ == "__main__":
    main()
