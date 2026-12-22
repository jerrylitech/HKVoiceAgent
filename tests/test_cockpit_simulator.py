import pytest

from voiceagent.harness.cockpit_simulator import (
    NOISE_PROFILES,
    ZONES,
    generate_episode,
    simulate_trajectory,
)


def test_seeded_determinism():
    a = generate_episode(seed=42, duration_s=90.0, noise_profile="rain")
    b = generate_episode(seed=42, duration_s=90.0, noise_profile="rain")
    assert a.to_dict() == b.to_dict()
    c = generate_episode(seed=43, duration_s=90.0, noise_profile="rain")
    assert a.to_dict() != c.to_dict()


def test_zone_gains_and_snr_bounds():
    episode = generate_episode(seed=7, noise_profile="highway")
    assert set(episode.zone_gains) == set(ZONES)
    assert episode.zone_gains[episode.active_zone] == 1.0
    assert all(0.1 <= g <= 0.4 for z, g in episode.zone_gains.items() if z != episode.active_zone)
    low, high = NOISE_PROFILES["highway"]
    assert low <= episode.snr_db <= high


def test_barge_in_events_inside_episode():
    episode = generate_episode(seed=3, duration_s=60.0, max_barge_ins=3)
    assert len(episode.barge_ins) <= 3
    times = [event.t_s for event in episode.barge_ins]
    assert times == sorted(times)
    for event in episode.barge_ins:
        assert 2.0 <= event.t_s <= 58.0
        assert event.zone != episode.active_zone
        assert 0.5 <= event.duration_s <= 2.5


def test_invalid_inputs_rejected():
    with pytest.raises(ValueError):
        generate_episode(noise_profile="outer_space")
    with pytest.raises(ValueError):
        generate_episode(duration_s=1.0)


def test_simulate_trajectory_deterministic_and_typed():
    episode = generate_episode(seed=42, duration_s=60.0, noise_profile="city")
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
