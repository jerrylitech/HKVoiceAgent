"""CPU tests for the closed data flywheel: restore, failure attribution, quality tiering."""

from __future__ import annotations

from hkvoiceagent.data.online_log_feedback_loop import (
    attribute_failure,
    process_logs,
    restore_trajectory,
    tier_sample,
)


def log_row(**overrides) -> dict:
    row = {
        "task_id": "t1",
        "session_id": "s1",
        "instruction": "navigate home",
        "language": "en",
        "zone": "driver",
        "noise_profile": "city",
        "snr_db": 15.0,
        "actions": [
            {"step": 0, "kind": "planning", "transcript": "plan"},
            {"step": 1, "kind": "tool_selection", "transcript": "call nav", "tool_name": "nav"},
        ],
        "feedback": [
            {"step": 1, "tool_name": "nav", "ok": True, "result": "ok", "latency_ms": 120.0}
        ],
        "corrections": [],
        "outcome": {"success": True, "tasks_completed": 1, "barge_in_recovered": True},
    }
    row.update(overrides)
    return row


def test_restore_trajectory_six_segments():
    trajectory = restore_trajectory(log_row())
    assert trajectory.task.task_id == "t1"
    assert trajectory.context.zone == "driver"
    assert len(trajectory.actions) == 2
    assert trajectory.outcome is not None and trajectory.outcome.success


def test_attribute_success_returns_none():
    trajectory = restore_trajectory(log_row())
    kind, evidence = attribute_failure(trajectory)
    assert kind is None and evidence == "success"


def test_attribute_first_failing_tool():
    row = log_row(
        feedback=[
            {"step": 1, "tool_name": "nav", "ok": True, "result": "ok", "latency_ms": 50.0},
            {"step": 1, "tool_name": "nav", "ok": False, "result": "timeout", "latency_ms": 900.0},
        ],
        outcome={"success": False, "tasks_completed": 0},
    )
    trajectory = restore_trajectory(row)
    kind, evidence = attribute_failure(trajectory)
    assert kind == "tool_selection" and "nav" in evidence


def test_attribute_correction_names_step():
    row = log_row(
        feedback=[{"step": 1, "tool_name": "nav", "ok": True, "result": "ok", "latency_ms": 50.0}],
        corrections=[
            {"step": 1, "source": "user", "before": "nav", "after": "home", "note": "wrong poi"}
        ],
        outcome={"success": False, "tasks_completed": 0},
    )
    trajectory = restore_trajectory(row)
    kind, evidence = attribute_failure(trajectory)
    assert kind == "tool_selection" and "wrong poi" in evidence


def test_attribute_unexplained_failure_is_planning():
    row = log_row(outcome={"success": False, "tasks_completed": 0})
    trajectory = restore_trajectory(row)
    kind, evidence = attribute_failure(trajectory)
    assert kind == "planning" and evidence.startswith("unexplained")


def test_tiering_rules():
    reviewed_row = log_row(
        corrections=[
            {"step": 1, "source": "engineer", "before": "a", "after": "b", "note": "reviewed"}
        ],
        outcome={"success": False, "tasks_completed": 0},
    )
    reviewed = restore_trajectory(reviewed_row)
    assert tier_sample(reviewed, "planning", "correction: reviewed") == "human_reviewed"

    # clean success: consistent signals -> auto_attributed
    success = restore_trajectory(log_row())
    assert tier_sample(success, None, "success") == "auto_attributed"

    # explained failure (tool evidence) -> auto_attributed
    explained = restore_trajectory(log_row(outcome={"success": False, "tasks_completed": 0}))
    assert tier_sample(explained, "planning", "tool nav failed") == "auto_attributed"

    # unexplained failure -> pending_repair
    ambiguous = restore_trajectory(log_row(outcome={"success": False, "tasks_completed": 0}))
    assert tier_sample(ambiguous, "planning", "unexplained: no signal") == "pending_repair"


def test_process_logs_pools():
    rows = [
        log_row(),
        log_row(task_id="t2", outcome={"success": False, "tasks_completed": 0}),
        log_row(
            task_id="t3",
            corrections=[
                {"step": 1, "source": "engineer", "before": "a", "after": "b", "note": ""}
            ],
            outcome={"success": False, "tasks_completed": 0},
        ),
    ]
    report = process_logs(rows)
    assert report["counts"] == {"human_reviewed": 1, "auto_attributed": 1, "pending_repair": 1}
    assert report["attributions"]["t1"]["kind"] is None
