"""CPU tests for the deterministic response-language decision layer."""

from __future__ import annotations

import pytest

from hkvoiceagent.harness.response_language_policy import (
    LANGUAGES,
    ResponseLanguagePolicy,
    decide_response_language,
    dominant_language,
)
from hkvoiceagent.harness.trajectory_schema import TurnSegment, UserTurn


def test_languages_inventory_is_trilingual():
    assert LANGUAGES == ("yue", "zh", "en")


def test_dominant_language_by_duration():
    segments = [
        TurnSegment(lang="yue", duration_s=1.0),
        TurnSegment(lang="en", duration_s=2.0),
        TurnSegment(lang="zh", duration_s=0.5),
    ]
    assert dominant_language(segments) == "en"


def test_dominant_language_falls_back_to_segment_counts():
    segments = [TurnSegment(lang="zh"), TurnSegment(lang="zh"), TurnSegment(lang="en")]
    assert dominant_language(segments) == "zh"


def test_dominant_language_tie_breaks_deterministically():
    segments = [TurnSegment(lang="en", duration_s=1.0), TurnSegment(lang="yue", duration_s=1.0)]
    assert dominant_language(segments) == "yue"  # LANGUAGES order: yue > zh > en
    assert dominant_language([]) is None


def test_decide_override_wins():
    segments = [TurnSegment(lang="zh", duration_s=3.0)]
    assert decide_response_language(segments, override="yue") == "yue"


def test_decide_mirrors_dominant_turn_language():
    segments = [
        TurnSegment(lang="en", duration_s=0.5),
        TurnSegment(lang="yue", duration_s=2.0),
    ]
    assert decide_response_language(segments) == "yue"


def test_decide_falls_back_to_hong_kong_default():
    policy = ResponseLanguagePolicy()
    assert decide_response_language([], policy=policy) == "yue"
    assert (
        decide_response_language([], policy=ResponseLanguagePolicy(default_language="zh")) == "zh"
    )


def test_decide_honours_policy_switches():
    segments = [TurnSegment(lang="en", duration_s=2.0)]
    no_mirror = ResponseLanguagePolicy(mirror_dominant=False)
    assert decide_response_language(segments, policy=no_mirror) == "yue"
    ignored_override = decide_response_language(
        segments, policy=ResponseLanguagePolicy(override_wins=False), override="zh"
    )
    assert ignored_override == "en"


def test_unknown_languages_always_raise():
    with pytest.raises(ValueError, match="unknown language"):
        decide_response_language([], override="fr")
    with pytest.raises(ValueError, match="unknown language"):
        dominant_language([TurnSegment(lang="fr", duration_s=1.0)])
    with pytest.raises(ValueError, match="unknown language"):
        ResponseLanguagePolicy(default_language="fr")


def test_user_turn_carries_segments():
    turn = UserTurn(
        t_s=1.5,
        segments=[TurnSegment(lang="yue", text="嚟一打", duration_s=0.8)],
    )
    assert turn.segments[0].lang == "yue"
