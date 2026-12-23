"""Language-consistency metrics for trilingual code-switching episodes.

Three rates over the reply-language decision log (docs/language-policy.md):
response-language accuracy (the reply matched the policy decision), code-switch
preservation (mixed turns keep per-segment languages in the reply plan) and
language confusion (replies that silently switch language mid-answer). All are
pure arithmetic over recorded decisions - never over model self-reports - so
they double as reward inputs (`hkvoiceagent/train/reward.py`).
"""

from __future__ import annotations

from hkvoiceagent.harness.response_language_policy import LANGUAGES
from hkvoiceagent.harness.trajectory_schema import TurnSegment


def response_language_accuracy(
    decided: list[str],
    replied: list[str],
) -> float:
    """Fraction of turns where the reply language matched the policy decision."""
    if len(decided) != len(replied):
        raise ValueError("decided and replied must have the same length")
    if not decided:
        return 1.0
    matches = sum(1 for d, r in zip(decided, replied) if d == r)
    return matches / len(decided)


def code_switch_preservation(
    turns: list[list[TurnSegment]],
    reply_plans: list[list[str]],
) -> float:
    """Fraction of mixed turns whose reply plan keeps each segment's language.

    A single-language turn always preserves trivially. A mixed turn preserves
    when `reply_plans[i]` lists the same language sequence as `turns[i]`.
    """
    if len(turns) != len(reply_plans):
        raise ValueError("turns and reply_plans must have the same length")
    checked = preserved = 0
    for segments, plan in zip(turns, reply_plans):
        expected = [segment.lang for segment in segments]
        if len(set(expected)) < 2:
            continue
        checked += 1
        if plan == expected:
            preserved += 1
    return 1.0 if checked == 0 else preserved / checked


def language_confusion_rate(
    turns: list[list[TurnSegment]],
    replied: list[str],
) -> float:
    """Fraction of single-language turns answered in a different language.

    Mixed turns are excluded: their correct reply language is judged by
    `code_switch_preservation` and `response_language_accuracy` instead.
    """
    if len(turns) != len(replied):
        raise ValueError("turns and replied must have the same length")
    checked = confused = 0
    for segments, reply in zip(turns, replied):
        languages = {segment.lang for segment in segments}
        if len(languages) != 1:
            continue
        checked += 1
        if reply not in languages:
            confused += 1
    return 0.0 if checked == 0 else confused / checked


def validate_languages(segments: list[TurnSegment]) -> None:
    """Reject segment labels outside the trilingual inventory."""
    for segment in segments:
        if segment.lang not in LANGUAGES:
            raise ValueError(f"unknown language: {segment.lang}")
