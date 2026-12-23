"""Response language policy: decide which of Cantonese / Mandarin / English to answer in.

Hong Kong trilingual conversations mix yue (粤语), zh (普通话) and en (English)
inside a single turn ("trilingual code-switching", docs/language-policy.md).
This module is the deterministic decision layer over segment-level language
labels: an explicit user override wins, otherwise the reply mirrors the
dominant language of the turn, and turns with no usable language fall back to
the Hong Kong default (yue). Detection stays upstream (segment langID in the
audio funnel); only the reply-language decision lives here. Turn segments are
schema types (`hkvoiceagent/harness/trajectory_schema.py`), so the decision log
serializes into the same trajectory contract as every other episode.
"""

from __future__ import annotations

from dataclasses import dataclass

from hkvoiceagent.harness.trajectory_schema import TurnSegment

LANGUAGES = ("yue", "zh", "en")


@dataclass
class ResponseLanguagePolicy:
    default_language: str = "yue"
    mirror_dominant: bool = True
    override_wins: bool = True

    def __post_init__(self) -> None:
        if self.default_language not in LANGUAGES:
            raise ValueError(f"unknown language: {self.default_language}")


def dominant_language(segments: list[TurnSegment]) -> str | None:
    """Language covering the most speaking time in the turn.

    Turns whose segments carry no duration fall back to segment counts; an
    empty turn returns None. Ties resolve toward the LANGUAGES order
    (yue > zh > en), so the decision is deterministic.
    """
    totals = {lang: 0.0 for lang in LANGUAGES}
    counts = {lang: 0 for lang in LANGUAGES}
    for segment in segments:
        if segment.lang not in LANGUAGES:
            raise ValueError(f"unknown language: {segment.lang}")
        totals[segment.lang] += segment.duration_s
        counts[segment.lang] += 1
    if sum(totals.values()) > 0.0:
        scores = totals
    elif sum(counts.values()) > 0:
        scores = {lang: float(counts[lang]) for lang in LANGUAGES}
    else:
        return None
    best = max(LANGUAGES, key=lambda lang: (scores[lang], -LANGUAGES.index(lang)))
    return best if scores[best] > 0.0 else None


def decide_response_language(
    segments: list[TurnSegment],
    policy: ResponseLanguagePolicy | None = None,
    override: str | None = None,
) -> str:
    """Decide the reply language for one user turn.

    Priority: explicit override (if `override_wins`) > dominant turn language
    (if `mirror_dominant`) > `policy.default_language`. An override outside
    LANGUAGES always raises, even when it would be ignored.
    """
    policy = policy or ResponseLanguagePolicy()
    if override is not None:
        if override not in LANGUAGES:
            raise ValueError(f"unknown language: {override}")
        if policy.override_wins:
            return override
    dominant = dominant_language(segments)
    if dominant is not None and policy.mirror_dominant:
        return dominant
    return policy.default_language
