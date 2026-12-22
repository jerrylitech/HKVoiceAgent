"""Closed data flywheel: plan script, dry-run only. No network, no audio, no training.

Prints the stage graph of the online-log -> training -> canary loop and the
five mining signal classes (docs/data-spec.md, docs/ops-runbook.md). Executing
the loop is a production plan step; this repository ships the contract only.
"""

from __future__ import annotations

import argparse

# Ordered loop: the last stage feeds back into the first.
STAGES = [
    ("online_logs", "collect session logs; desensitize PII before anything else"),
    (
        "trajectory_restore",
        "rebuild six-segment trajectories from logs (voiceagent/harness/trajectory_schema.py)",
    ),
    (
        "failure_attribution",
        "label the failing step: planning / tool / params / judgment / recovery",
    ),
    ("quality_tiering", "tier samples gold / silver / bronze; bronze never trains directly"),
    ("training", "SFT / rejection sampling / GRPO on tiered pools (voiceagent/train/configs/)"),
    ("eval", "gated eval vs baseline; contamination checks on new pools"),
    ("canary_release", "canary traffic slice; error-budget gate decides promote or rollback"),
]

SIGNALS = {
    "failed_tasks": "outcome.success == False; highest mining priority",
    "complex_tasks": "multi-turn, multi-tool or multi-zone episodes that succeeded",
    "low_confidence": "ASR / planner confidence below threshold even when successful",
    "explicit_corrections": "user corrections captured in trajectory.corrections",
    "implicit_negative_feedback": "repeats, rephrases, aborts right after a response",
}

QUALITY_TIERS = {
    "gold": "engineer-reviewed, attribution confirmed; trains and calibrates rewards",
    "silver": "auto-attributed with consistent signals; trains with lower weight",
    "bronze": "ambiguous or noisy; quarantine for review, never trains directly",
}


def build_plan() -> dict:
    return {"stages": STAGES, "signals": SIGNALS, "quality_tiers": QUALITY_TIERS, "loop": True}


def print_plan() -> None:
    print("VoiceAgent data flywheel (dry-run; plan-only, nothing executed)")
    print()
    for index, (name, description) in enumerate(STAGES, start=1):
        print(f"  {index}. {name}: {description}")
    print(f"  -> back to 1. {STAGES[0][0]} (closed loop)")
    print()
    print("Mining signal classes:")
    for name, rule in SIGNALS.items():
        print(f"  - {name}: {rule}")
    print()
    print("Quality tiers:")
    for tier, rule in QUALITY_TIERS.items():
        print(f"  - {tier}: {rule}")
    print()
    print(
        "Synthetic / augmented pools additionally pass voiceagent/data/synthetic_audio_quality_checks.py three preventions."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Dry-run the closed data flywheel plan.")
    parser.add_argument("--dry-run", action="store_true", default=True)
    parser.add_argument(
        "--execute",
        action="store_true",
        help="not implemented: this repository is plan-only",
    )
    args = parser.parse_args()
    if args.execute:
        raise SystemExit("plan-only repository: execution lands with the production kickoff")
    print_plan()


if __name__ == "__main__":
    main()
