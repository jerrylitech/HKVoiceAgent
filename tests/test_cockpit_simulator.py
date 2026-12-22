import pytest

from voiceagent.harness.cockpit_simulator import NOISE_PROFILES, ZONES, generate_episode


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
