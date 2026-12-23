"""CPU tests for reward math: gated ASR credit, agent reward ladder, offline TTS DPO pairs."""

from __future__ import annotations

from hkvoiceagent.train.reward import (
    FAILED_TASK_CAP,
    asr_reward,
    duplex_interaction_reward,
    language_consistency_reward,
    tts_dpo_pairs,
    voice_agent_reward,
)


def test_asr_reward_language_gate():
    # perfect transcript, wrong language -> zero
    assert asr_reward("hello", "hello", "en", "zh") == 0.0
    # perfect transcript, right language -> one
    assert asr_reward("hello", "hello", "en", "en") == 1.0
    # one char error out of five -> 0.8
    assert abs(asr_reward("hello", "hellp", "en", "en") - 0.8) < 1e-9


def test_agent_reward_success_full_credit():
    grades = {
        "planning": 1.0,
        "tool_selection": 1.0,
        "parameter_generation": 1.0,
        "execution_judgment": 1.0,
        "error_recovery": 1.0,
    }
    reward = voice_agent_reward(True, grades, barge_in_recovered=True, bonus=1.0)
    # 0.5 * 1 + 0.5 * (0.1 * 5) + min(1.0, 0.1) = 0.85
    assert abs(reward - 0.85) < 1e-9


def test_agent_reward_failure_capped_and_no_bonus():
    grades = {
        "planning": 1.0,
        "tool_selection": 1.0,
        "parameter_generation": 1.0,
        "execution_judgment": 1.0,
        "error_recovery": 1.0,
    }
    reward = voice_agent_reward(False, grades, barge_in_recovered=True, bonus=1.0)
    assert reward <= FAILED_TASK_CAP
    # process points cannot buy success: capped below any successful task
    assert reward < voice_agent_reward(True, {"planning": 0.0}, barge_in_recovered=False)


def test_agent_reward_missing_kinds_score_zero():
    reward = voice_agent_reward(True, {"planning": 1.0}, barge_in_recovered=False)
    # 0.5 * 1 + 0.5 * 0.1 = 0.55
    assert abs(reward - 0.55) < 1e-9


def test_tts_dpo_pairs_respect_margin_and_direction():
    pairs = tts_dpo_pairs(
        [
            ("clip-a.wav", "clip-b.wav", 4.2, 4.0),  # margin 0.2 >= 0.05 -> a chosen
            ("clip-c.wav", "clip-d.wav", 3.0, 3.02),  # margin too small -> dropped
            ("clip-e.wav", "clip-f.wav", 3.1, 3.7),  # f chosen
        ],
        min_margin=0.05,
    )
    assert pairs == [("clip-a.wav", "clip-b.wav"), ("clip-f.wav", "clip-e.wav")]


def test_duplex_interaction_reward_weights():
    assert abs(duplex_interaction_reward(1.0, 1.0, 1.0) - 1.0) < 1e-9
    assert abs(duplex_interaction_reward(1.0, 0.0, 0.0) - 0.5) < 1e-9
    assert abs(duplex_interaction_reward(0.0, 1.0, 0.0) - 0.3) < 1e-9
    assert duplex_interaction_reward(0.0, 0.0, 0.0) == 0.0


def test_language_consistency_reward_weights():
    assert abs(language_consistency_reward(1.0, 1.0, 0.0) - 1.0) < 1e-9
    assert abs(language_consistency_reward(1.0, 0.0, 0.0) - 0.7) < 1e-9
    assert abs(language_consistency_reward(0.0, 0.0, 1.0) - 0.0) < 1e-9
    # confusion enters as its complement: half the turns confused
    assert abs(language_consistency_reward(1.0, 1.0, 0.5) - 0.9) < 1e-9
