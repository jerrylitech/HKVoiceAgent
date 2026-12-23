"""CPU tests for the seeded scenario simulator: families, trilingual turns, duplex scripts."""

from __future__ import annotations

import pytest

from hkvoiceagent.eval.language_consistency_metrics import (
    code_switch_preservation,
    language_confusion_rate,
    response_language_accuracy,
)
from hkvoiceagent.harness.scenario_simulator import (
    NOISE_PROFILES,
    SCENARIO_FAMILIES,
    generate_duplex_script,
    generate_episode,
    generate_trilingual_turns,
    simulate_duplex_trajectory,
    simulate_trajectory,
    simulate_trilingual_trajectory,
)
from hkvoiceagent.harness.trajectory_schema import DUPLEX_EVENT_KINDS


def test_seeded_determinism():
    a = generate_episode(seed=42, duration_s=90.0, noise_profile="rain", scenario_family="office")
    b = generate_episode(seed=42, duration_s=90.0, noise_profile="rain", scenario_family="office")
    assert a.to_dict() == b.to_dict()
    c = generate_episode(seed=43, duration_s=90.0, noise_profile="rain", scenario_family="office")
    assert a.to_dict() != c.to_dict()


def test_zone_gains_and_snr_bounds():
    episode = generate_episode(seed=7, noise_profile="highway", scenario_family="daily")
    zones = SCENARIO_FAMILIES["daily"].zones
    assert set(episode.zone_gains) == set(zones)
    assert episode.zone_gains[episode.active_zone] == 1.0
    assert all(0.1 <= g <= 0.4 for z, g in episode.zone_gains.items() if z != episode.active_zone)
    low, high = NOISE_PROFILES["highway"]
    assert low <= episode.snr_db <= high


def test_cockpit_is_one_scenario_family_among_many():
    assert set(SCENARIO_FAMILIES) == {"cockpit", "office", "daily"}
    # each family carries its own zones and a trilingual task pool
    for family in SCENARIO_FAMILIES.values():
        assert family.zones
        assert family.tasks
        assert {task[1] for task in family.tasks.values()} <= {"yue", "zh", "en"}
    # same seed across families keeps the noise stream but differs in zones/tasks
    cockpit = generate_episode(seed=11, scenario_family="cockpit")
    office = generate_episode(seed=11, scenario_family="office")
    assert cockpit.snr_db == office.snr_db
    assert set(cockpit.zone_gains) != set(office.zone_gains)


def test_barge_in_events_inside_episode():
    episode = generate_episode(seed=3, duration_s=60.0, max_barge_ins=3)
    assert len(episode.barge_ins) <= 3
    times = [event.t_s for event in episode.barge_ins]
    assert times == sorted(times)
    zones = SCENARIO_FAMILIES[episode.scenario_family].zones
    for event in episode.barge_ins:
        assert 2.0 <= event.t_s <= 58.0
        assert event.zone != episode.active_zone
        assert event.zone in zones
        assert 0.5 <= event.duration_s <= 2.5


def test_invalid_inputs_rejected():
    with pytest.raises(ValueError):
        generate_episode(noise_profile="outer_space")
    with pytest.raises(ValueError):
        generate_episode(duration_s=1.0)
    with pytest.raises(ValueError):
        generate_episode(scenario_family="spaceship")


def test_simulate_trajectory_deterministic_and_typed():
    episode = generate_episode(
        seed=42, duration_s=60.0, noise_profile="city", scenario_family="office"
    )
    first = simulate_trajectory(episode).to_dict()
    second = simulate_trajectory(episode).to_dict()
    assert first == second
    trajectory = simulate_trajectory(episode)
    kinds = [action.kind for action in trajectory.actions]
    assert "planning" in kinds
    assert set(kinds) <= {
        "planning",
        "tool_selection",
        "parameter_generation",
        "execution_judgment",
        "error_recovery",
    }
    assert trajectory.outcome is not None
    assert trajectory.context.snr_db == episode.snr_db
    assert all(item.ok for item in trajectory.feedback) == trajectory.outcome.success
    # task instruction carries the family task's language (yue / zh / en)
    assert trajectory.task.language in {"yue", "zh", "en"}


def test_simulate_trajectory_failure_paths_consistent():
    # scan seeds to find both a success and a recovered/failed episode
    saw_success = saw_failure = False
    for seed in range(30):
        trajectory = simulate_trajectory(generate_episode(seed=seed, duration_s=30.0))
        assert trajectory.outcome is not None
        if trajectory.outcome.success:
            saw_success = True
        else:
            saw_failure = True
            # failed episode always has a failing tool feedback
            assert any(not item.ok for item in trajectory.feedback)
    assert saw_success and saw_failure


def test_trilingual_turns_deterministic_and_mixed():
    first = generate_trilingual_turns(seed=42, turns=4, scenario_family="daily")
    second = generate_trilingual_turns(seed=42, turns=4, scenario_family="daily")
    assert first == second
    assert first != generate_trilingual_turns(seed=43, turns=4, scenario_family="daily")
    assert len(first) == 4
    for turn in first:
        assert 1 <= len(turn.segments) <= 3
        for segment in turn.segments:
            assert segment.lang in {"yue", "zh", "en"}
            assert segment.duration_s > 0.0
    # scanning seeds finds turns with intra-turn code-switching
    saw_mixed = any(
        len({segment.lang for segment in turn.segments}) > 1
        for seed in range(20)
        for turn in generate_trilingual_turns(seed, 3)
    )
    assert saw_mixed


def test_trilingual_turns_cover_all_pair_classes():
    # mixed turns cycle through the four pair classes (yue-en, zh-yue,
    # yue-zh-en, zh-en), so zh-yue and trilingual mixes never depend on luck
    seen_pairs = {
        tuple(segment.lang for segment in turn.segments)
        for seed in range(3)
        for turn in generate_trilingual_turns(seed, 12)
    }
    assert {("yue", "en"), ("zh", "yue"), ("yue", "zh", "en"), ("zh", "en")} <= seen_pairs


def test_trilingual_trajectory_records_language_decisions():
    trajectory = simulate_trilingual_trajectory(seed=42, turns=4, scenario_family="cockpit")
    replay = simulate_trilingual_trajectory(seed=42, turns=4, scenario_family="cockpit")
    assert trajectory.to_dict() == replay.to_dict()
    assert len(trajectory.language_decisions) == 4
    for decision in trajectory.language_decisions:
        assert decision.decided in {"yue", "zh", "en"}
        assert decision.replied in {"yue", "zh", "en"}
        assert decision.reply_plan
    # the log feeds the metrics module without conversion
    decisions = trajectory.language_decisions
    accuracy = response_language_accuracy(
        [d.decided for d in decisions], [d.replied for d in decisions]
    )
    preservation = code_switch_preservation(
        [d.turn.segments for d in decisions], [d.reply_plan for d in decisions]
    )
    confusion = language_confusion_rate(
        [d.turn.segments for d in decisions], [d.replied for d in decisions]
    )
    assert 0.0 <= accuracy <= 1.0
    assert 0.0 <= preservation <= 1.0
    assert 0.0 <= confusion <= 1.0


def test_duplex_script_deterministic_and_typed():
    first = generate_duplex_script(seed=42, duration_s=30.0, interruptions=2)
    second = generate_duplex_script(seed=42, duration_s=30.0, interruptions=2)
    assert first == second
    assert first != generate_duplex_script(seed=43, duration_s=30.0, interruptions=2)
    assert {event.kind for event in first} <= set(DUPLEX_EVENT_KINDS)
    times = [event.t_s for event in first]
    assert times == sorted(times)
    assert any(event.kind == "agent_speech_start" for event in first)
    assert any(event.kind == "user_hesitation" for event in first)


def test_duplex_script_user_utterances_do_not_overlap():
    for seed in range(10):
        events = generate_duplex_script(seed=seed, duration_s=30.0, interruptions=3)
        open_start: float | None = None
        for event in events:
            if event.kind == "user_speech_start":
                assert open_start is None
                open_start = event.t_s
            elif event.kind == "user_speech_end":
                assert open_start is not None
                open_start = None


def test_simulate_duplex_trajectory_attaches_event_log():
    trajectory = simulate_duplex_trajectory(seed=42, duration_s=30.0, interruptions=2)
    assert trajectory.duplex_events
    kinds = [event.kind for event in trajectory.duplex_events]
    assert "barge_in" in kinds and "yield_to_user" in kinds
    assert trajectory.outcome is not None
    assert trajectory.outcome.barge_in_recovered  # default policy yields inside the deadline
    replay = simulate_duplex_trajectory(seed=42, duration_s=30.0, interruptions=2)
    assert trajectory.to_dict() == replay.to_dict()
