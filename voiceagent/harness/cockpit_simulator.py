"""Seeded cockpit simulator: deterministic event scripts and six-segment trajectories.

Noise profiles, barge-in timestamps and multi-zone mic gains are drawn from a
seeded RNG so every harness episode is reproducible (docs/harness-sandbox.md).
`simulate_trajectory` runs the agent-side steps of an episode into the same
six-segment schema the flywheel restores, so simulated and online sessions
cannot drift apart. Audio rendering is a downstream plan step.
"""

from __future__ import annotations

import argparse
import json
import random
from dataclasses import asdict, dataclass, field

from voiceagent.harness.trajectory_schema import (
    AgentAction,
    Context,
    Correction,
    Outcome,
    Task,
    ToolFeedback,
    Trajectory,
)

# profile -> (snr_db low, snr_db high) for cabin noise injection
NOISE_PROFILES = {
    "idle": (25.0, 35.0),
    "city": (12.0, 22.0),
    "highway": (5.0, 12.0),
    "rain": (3.0, 10.0),
    "windows_open": (0.0, 6.0),
}

ZONES = ("driver", "front_passenger", "rear_left", "rear_right")

TASKS: dict[str, tuple[str, str, dict]] = {
    "nav": ("navigate to the nearest charging station", "nav", {"poi": "charging"}),
    "media": ("play something from my driving playlist", "media", {"playlist": "driving"}),
    "climate": ("turn the cabin temperature down two degrees", "climate", {"delta_c": -2}),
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
) -> Episode:
    """Deterministic episode script: same seed -> same noise, gains and events."""
    if noise_profile not in NOISE_PROFILES:
        raise ValueError(f"unknown noise profile: {noise_profile}")
    if duration_s < 5.0:
        raise ValueError("duration_s must be >= 5.0 to place barge-in events")
    rng = random.Random(seed)
    snr_low, snr_high = NOISE_PROFILES[noise_profile]
    active_zone = rng.choice(ZONES)
    zone_gains = {
        zone: 1.0 if zone == active_zone else round(rng.uniform(0.1, 0.4), 3) for zone in ZONES
    }
    count = rng.randint(0, max_barge_ins)
    timestamps = sorted(round(rng.uniform(2.0, duration_s - 2.0), 3) for _ in range(count))
    barge_ins = [
        BargeIn(
            t_s=t,
            zone=rng.choice([z for z in ZONES if z != active_zone]),
            duration_s=round(rng.uniform(0.5, 2.5), 3),
        )
        for t in timestamps
    ]
    return Episode(
        seed=seed,
        duration_s=duration_s,
        noise_profile=noise_profile,
        snr_db=round(rng.uniform(snr_low, snr_high), 2),
        active_zone=active_zone,
        zone_gains=zone_gains,
        barge_ins=barge_ins,
    )


def simulate_trajectory(episode: Episode) -> Trajectory:
    """Run one seeded episode into a six-segment trajectory.

    Deterministic on episode.seed: the task, tool verdicts and recovery
    follow a second RNG stream, so the same seed yields the same trajectory
    and `make sim` is a replayable regression fixture.
    """
    rng = random.Random(episode.seed * 7919 + 1)
    task_name, (instruction, tool_name, arguments) = rng.choice(sorted(TASKS.items()))
    task = Task(
        task_id=f"sim-{episode.seed}-{task_name}",
        instruction=instruction,
        language="en",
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
        notes=f"noise={episode.noise_profile} snr={episode.snr_db}dB",
    )
    return Trajectory(
        task=task,
        context=context,
        actions=actions,
        feedback=feedback,
        corrections=corrections,
        outcome=outcome,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Print a seeded cockpit episode script (JSON).")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--duration", type=float, default=60.0)
    parser.add_argument("--profile", default="highway", choices=sorted(NOISE_PROFILES))
    parser.add_argument("--max-barge-ins", type=int, default=3)
    parser.add_argument("--trajectory", action="store_true", help="emit the six-segment trajectory")
    args = parser.parse_args()
    episode = generate_episode(args.seed, args.duration, args.profile, args.max_barge_ins)
    if args.trajectory:
        print(json.dumps(simulate_trajectory(episode).to_dict(), indent=2))
    else:
        print(json.dumps(episode.to_dict(), indent=2))


if __name__ == "__main__":
    main()
