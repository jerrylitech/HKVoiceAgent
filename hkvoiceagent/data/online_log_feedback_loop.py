"""Closed data flywheel: restore -> attribute -> tier -> pools, over real log rows.

Reads online session logs (JSONL), restores six-segment trajectories
(hkvoiceagent.harness.trajectory_schema), attributes each failure to one of
five step kinds, tiers samples human-reviewed / auto-attributed / pending-repair
and writes the training pool plus a repair-lane list. `--dry-run` prints the
stage graph instead. Tiers are the current state of a row, not a permanent
grade: repaired rows re-tier and can be promoted. PII is desensitized upstream;
a desensitization failure halts ingestion (docs/safety-playbook.md). Nothing
trains here: pools are inputs to the configs in hkvoiceagent/train/.
"""

from __future__ import annotations

import argparse
import json
import pathlib

from hkvoiceagent.harness.trajectory_schema import (
    AgentAction,
    Context,
    Correction,
    Outcome,
    Task,
    ToolFeedback,
    Trajectory,
)

# Ordered loop: the last stage feeds back into the first.
STAGES = [
    ("online_logs", "collect session logs; desensitize PII before anything else"),
    (
        "trajectory_restore",
        "rebuild six-segment trajectories from logs (hkvoiceagent/harness/trajectory_schema.py)",
    ),
    (
        "failure_attribution",
        "label the failing step: planning / tool / params / judgment / recovery",
    ),
    (
        "quality_tiering",
        "tier samples human-reviewed / auto-attributed / pending-repair; "
        + "pending-repair never trains directly, it goes to the repair lane",
    ),
    ("training", "SFT / rejection sampling / GRPO on tiered pools (hkvoiceagent/train/configs/)"),
    ("eval", "gated eval vs baseline; contamination checks on new pools"),
    ("canary_release", "canary traffic slice; error-budget gate decides promote or rollback"),
]

# Triage: a row is sorted by who checked its label, not by difficulty.
# Repair lane: pending-repair rows are reworked at the cause (re-label, fix the
# tool contract, re-run the check) and re-tiered; promotion to human-reviewed
# always needs an engineer. A tier is a current state, not a permanent grade.
TRIAGE_RULES = [
    "engineer correction present -> human_reviewed",
    "consistent signals (clean success, or failure with tool error / user correction) -> auto_attributed",
    "automatic checks failed (unexplained outcome, PII check, contradictory labels, suspected tool bug) -> pending_repair",
]

REPAIR_LANE = {
    "pending_repair": "rework at the cause (re-label, fix tool contract, re-run checks), then re-tier",
    "auto_attributed": "audit sample; promotion to human_reviewed needs an engineer sign-off",
    "human_reviewed": "terminal for training rights; regressions re-open the row as pending_repair",
}

SIGNALS = {
    "failed_tasks": "outcome.success == False; highest mining priority",
    "complex_tasks": "multi-turn, multi-tool or multi-zone episodes that succeeded",
    "low_confidence": "ASR / planner confidence below threshold even when successful",
    "explicit_corrections": "user corrections captured in trajectory.corrections",
    "implicit_negative_feedback": "repeats, rephrases, aborts right after a response",
}

QUALITY_TIERS = {
    "human_reviewed": "engineer-reviewed, attribution confirmed; trains and calibrates rewards",
    "auto_attributed": "auto-attributed with consistent signals; trains with lower weight",
    "pending_repair": "automatic checks failed; repair lane, never trains directly",
}


def build_plan() -> dict:
    return {
        "stages": STAGES,
        "signals": SIGNALS,
        "quality_tiers": QUALITY_TIERS,
        "triage_rules": TRIAGE_RULES,
        "repair_lane": REPAIR_LANE,
        "loop": True,
    }


def print_plan() -> None:
    print("HK Voice Agent data flywheel (dry-run plan view)")
    print()
    for index, (name, description) in enumerate(STAGES, start=1):
        print(f"  {index}. {name}: {description}")
    print(f"  -> back to 1. {STAGES[0][0]} (closed loop)")
    print()
    print("Mining signal classes:")
    for name, rule in SIGNALS.items():
        print(f"  - {name}: {rule}")
    print()
    print("Tiers (by who checked the label, not by difficulty):")
    for tier, rule in QUALITY_TIERS.items():
        print(f"  - {tier}: {rule}")
    print()
    print("Triage:")
    for rule in TRIAGE_RULES:
        print(f"  - {rule}")
    print()
    print("Repair lane (a tier is a current state, not a permanent grade):")
    for tier, rule in REPAIR_LANE.items():
        print(f"  - {tier}: {rule}")


def restore_trajectory(log_row: dict) -> Trajectory:
    """Rebuild the six-segment trajectory from one desensitized log row."""
    task = Task(
        task_id=log_row["task_id"],
        instruction=log_row.get("instruction", ""),
        language=log_row.get("language", "en"),
        expected_slots=log_row.get("expected_slots", {}),
    )
    context = Context(
        session_id=log_row.get("session_id", ""),
        zone=log_row.get("zone", "driver"),
        noise_profile=log_row.get("noise_profile", "idle"),
        snr_db=float(log_row.get("snr_db", 0.0)),
        history=list(log_row.get("history", [])),
    )
    actions = [AgentAction(**step) for step in log_row.get("actions", [])]
    feedback = [ToolFeedback(**item) for item in log_row.get("feedback", [])]
    corrections = [Correction(**item) for item in log_row.get("corrections", [])]
    outcome_row = log_row.get("outcome") or {}
    outcome = Outcome(
        success=bool(outcome_row.get("success", log_row.get("success", False))),
        tasks_completed=int(outcome_row.get("tasks_completed", 1)),
        barge_in_recovered=bool(outcome_row.get("barge_in_recovered", True)),
        post_stop_wait_s=float(outcome_row.get("post_stop_wait_s", 0.0)),
        notes=str(outcome_row.get("notes", "")),
    )
    return Trajectory(
        task=task,
        context=context,
        actions=actions,
        feedback=feedback,
        corrections=corrections,
        outcome=outcome,
    )


def attribute_failure(trajectory: Trajectory) -> tuple[str | None, str]:
    """Label the failing step kind; (None, evidence) when the episode succeeded.

    First failing tool feedback wins; otherwise a user correction names the
    step; otherwise an unexplained failure falls back to planning.
    """
    if trajectory.outcome is not None and trajectory.outcome.success:
        return None, "success"
    failed_steps = {item.step: item for item in trajectory.feedback if not item.ok}
    if failed_steps:
        for action in trajectory.actions:
            if action.step in failed_steps:
                return action.kind, f"tool {failed_steps[action.step].tool_name} failed"
    if trajectory.corrections:
        corrected = trajectory.corrections[0]
        kinds = [a.kind for a in trajectory.actions if a.step == corrected.step]
        return (
            kinds[0] if kinds else "planning"
        ), f"correction: {corrected.note or corrected.after}"
    return "planning", "unexplained: no tool failure or correction explains the outcome"


def tier_sample(trajectory: Trajectory, kind: str | None, evidence: str = "") -> str:
    """human_reviewed: engineer sign-off; auto_attributed: consistent signals;
    pending_repair: checks failed.

    Clean successes and failures with step evidence are consistent
    (auto_attributed). Only an outcome no signal explains is pending_repair
    (repair lane). Repair re-runs this: a repaired row can be promoted, and
    promotion to human_reviewed always needs an engineer.
    """
    if any(c.source == "engineer" for c in trajectory.corrections):
        return "human_reviewed"
    return "pending_repair" if evidence.startswith("unexplained") else "auto_attributed"


def process_logs(rows: list[dict]) -> dict:
    """Restore, attribute and tier every log row; returns pools + attribution report."""
    pools: dict[str, list[str]] = {
        "human_reviewed": [],
        "auto_attributed": [],
        "pending_repair": [],
    }
    attributions: dict[str, dict] = {}
    for row in rows:
        trajectory = restore_trajectory(row)
        kind, evidence = attribute_failure(trajectory)
        tier = tier_sample(trajectory, kind, evidence)
        pools[tier].append(trajectory.task.task_id)
        attributions[trajectory.task.task_id] = {
            "kind": kind,
            "evidence": evidence,
            "tier": tier,
            "success": bool(trajectory.outcome and trajectory.outcome.success),
        }
    return {
        "pools": pools,
        "attributions": attributions,
        "counts": {name: len(ids) for name, ids in pools.items()},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the closed data flywheel over online logs.")
    parser.add_argument("--logs", default="", help="online session logs (JSONL)")
    parser.add_argument("--out", default="", help="output directory for tiered pools")
    parser.add_argument("--dry-run", action="store_true", help="print the stage graph only")
    args = parser.parse_args()
    if args.dry_run or not args.logs:
        print_plan()
        return
    rows = [
        json.loads(line)
        for line in pathlib.Path(args.logs).read_text().splitlines()
        if line.strip()
    ]
    report = process_logs(rows)
    if args.out:
        out = pathlib.Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        for tier, task_ids in report["pools"].items():
            (out / f"pool-{tier}.jsonl").write_text(
                "".join(json.dumps({"task_id": tid, "tier": tier}) + "\n" for tid in task_ids)
            )
        (out / "attribution-report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False)
        )
    print(json.dumps(report["counts"], indent=2))


if __name__ == "__main__":
    main()
