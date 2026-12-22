"""Reward functions: gated ASR credit, voice-agent trajectory+process reward, offline TTS DPO pairs.

The formulas are the contract in docs/reward-design.md:
- ASR: R = gate(langID) * (1 - CER); stage gates (decode / align / langID) run
  before scoring, so this function never sees an ungated sample.
- Voice agent: R = 0.5 * R_trajectory + 0.5 * R_process
  + min(bonus, 0.1) * barge_in_recovered, with R_process = 0.1 per step kind.
  A failed task caps R below any successful task and forfeits the bonus.
- TTS: no reward at rollout time. UTMOS / NISQA labelers score frozen clips
  offline and build preference pairs above a minimum margin; MOS predictors
  are proxy models with exploitable blind spots, so an online loop never
  optimizes against them directly.
"""

from __future__ import annotations

from voiceagent.eval.speech_metrics import cer
from voiceagent.harness.trajectory_schema import ACTION_KINDS

FAILED_TASK_CAP = 0.49


def asr_reward(reference: str, hypothesis: str, lang_expected: str, lang_detected: str) -> float:
    """R = gate(langID) * (1 - CER). Wrong-language fluency scores zero."""
    gate = 1.0 if lang_detected == lang_expected else 0.0
    return gate * (1.0 - cer(reference, hypothesis))


def voice_agent_reward(
    outcome_success: bool,
    step_grades: dict[str, float],
    barge_in_recovered: bool = True,
    bonus: float = 1.0,
) -> float:
    """R = 0.5 * R_trajectory + 0.5 * R_process + min(bonus, 0.1) * barge_in.

    `step_grades` maps each of the five ACTION_KINDS to credit in [0, 1];
    missing kinds score 0. Failure caps R below any successful task and the
    barge-in bonus never overrides task failure.
    """
    trajectory = 1.0 if outcome_success else 0.0
    process = 0.1 * sum(float(step_grades.get(kind, 0.0)) for kind in ACTION_KINDS)
    total = 0.5 * trajectory + 0.5 * process
    if outcome_success and barge_in_recovered:
        total += min(bonus, 0.1)
    if not outcome_success:
        total = min(total, FAILED_TASK_CAP)
    return total


def tts_dpo_pairs(
    scored_pairs: list[tuple[str, str, float, float]], min_margin: float = 0.05
) -> list[tuple[str, str]]:
    """Build frozen DPO preference pairs from offline labeler scores.

    Each tuple is (clip_a, clip_b, score_a, score_b) where the scores are
    UTMOS / NISQA labeler outputs; pairs need |score_a - score_b| >= margin,
    chosen is the higher-scoring clip. Human audit samples the pairs before
    training (docs/reward-design.md).
    """
    pairs: list[tuple[str, str]] = []
    for clip_a, clip_b, score_a, score_b in scored_pairs:
        if abs(score_a - score_b) < min_margin:
            continue
        pairs.append((clip_a, clip_b) if score_a >= score_b else (clip_b, clip_a))
    return pairs
