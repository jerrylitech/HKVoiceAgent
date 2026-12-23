"""CPU tests for language-consistency rates over reply-language decision logs."""

from __future__ import annotations

import pytest

from hkvoiceagent.eval.language_consistency_metrics import (
    code_switch_preservation,
    language_confusion_rate,
    response_language_accuracy,
    validate_languages,
)
from hkvoiceagent.harness.trajectory_schema import TurnSegment


def test_response_language_accuracy():
    assert response_language_accuracy(["yue", "en", "zh"], ["yue", "zh", "zh"]) == pytest.approx(
        2 / 3
    )
    # vacuous case: no turns judged -> perfect
    assert response_language_accuracy([], []) == 1.0


def test_response_language_accuracy_length_mismatch_raises():
    with pytest.raises(ValueError, match="same length"):
        response_language_accuracy(["yue"], [])


def test_code_switch_preservation_judges_only_mixed_turns():
    turns = [
        [TurnSegment(lang="yue", duration_s=1.0), TurnSegment(lang="en", duration_s=1.0)],
        [TurnSegment(lang="zh", duration_s=1.0)],  # single-language: trivially preserved
        [TurnSegment(lang="en", duration_s=1.0), TurnSegment(lang="yue", duration_s=1.0)],
    ]
    reply_plans = [["yue", "en"], ["zh"], ["en", "en"]]  # last mixed turn broken
    assert code_switch_preservation(turns, reply_plans) == pytest.approx(0.5)
    # no mixed turns at all -> vacuous 1.0
    assert code_switch_preservation([turns[1]], [["zh"]]) == 1.0


def test_code_switch_preservation_length_mismatch_raises():
    with pytest.raises(ValueError, match="same length"):
        code_switch_preservation([[TurnSegment(lang="yue")]], [])


def test_language_confusion_rate_excludes_mixed_turns():
    turns = [
        [TurnSegment(lang="yue", duration_s=1.0)],
        [TurnSegment(lang="en", duration_s=1.0), TurnSegment(lang="zh", duration_s=1.0)],
        [TurnSegment(lang="zh", duration_s=1.0)],
    ]
    replied = ["en", "yue", "zh"]  # first confused, mixed excluded, third fine
    assert language_confusion_rate(turns, replied) == pytest.approx(0.5)
    # nothing single-language to judge -> 0.0 (not 1.0: confusion must never be invented)
    assert language_confusion_rate([turns[1]], ["yue"]) == 0.0


def test_language_confusion_rate_length_mismatch_raises():
    with pytest.raises(ValueError, match="same length"):
        language_confusion_rate([], ["yue"])


def test_validate_languages_rejects_unknown_labels():
    validate_languages([TurnSegment(lang="yue"), TurnSegment(lang="en")])
    with pytest.raises(ValueError, match="unknown language"):
        validate_languages([TurnSegment(lang="fr")])
