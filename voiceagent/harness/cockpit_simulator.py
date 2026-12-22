"""Seeded cockpit-style event-script generator. Plan-only: emits scripts, never audio.

Noise profiles, barge-in timestamps and multi-zone mic gains are drawn from a
seeded RNG so every harness episode is reproducible (docs/harness-sandbox.md).
Audio rendering is a downstream plan step and is not implemented here.
"""

from __future__ import annotations

import argparse
import json
import random
from dataclasses import asdict, dataclass, field

# profile -> (snr_db low, snr_db high) for cabin noise injection
NOISE_PROFILES = {
    "idle": (25.0, 35.0),
    "city": (12.0, 22.0),
    "highway": (5.0, 12.0),
    "rain": (3.0, 10.0),
    "windows_open": (0.0, 6.0),
}

ZONES = ("driver", "front_passenger", "rear_left", "rear_right")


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


def main() -> None:
    parser = argparse.ArgumentParser(description="Print a seeded cockpit episode script (JSON).")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--duration", type=float, default=60.0)
    parser.add_argument("--profile", default="highway", choices=sorted(NOISE_PROFILES))
    parser.add_argument("--max-barge-ins", type=int, default=3)
    args = parser.parse_args()
    episode = generate_episode(args.seed, args.duration, args.profile, args.max_barge_ins)
    print(json.dumps(episode.to_dict(), indent=2))


if __name__ == "__main__":
    main()
