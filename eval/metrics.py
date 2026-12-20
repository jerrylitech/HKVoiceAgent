"""Pure-python speech metrics: WER / CER / MER and post-stop wait aggregation.

No audio, no models, no heavy dependencies: everything operates on text and
timestamps so the eval contract is testable on CPU. The full benchmark runner
(UTMOS / DNSMOS / NISQA / seed-tts-eval) is a plan artifact described in
docs/eval-metrics.md; this module pins the arithmetic that gates releases.
"""

from __future__ import annotations


def edit_distance(ref: list[str], hyp: list[str]) -> int:
    """Levenshtein distance over token sequences (two-row DP, O(len(ref)*len(hyp)))."""
    if not ref:
        return len(hyp)
    previous = list(range(len(ref) + 1))
    for j, hyp_token in enumerate(hyp, start=1):
        current = [j]
        for i, ref_token in enumerate(ref, start=1):
            cost = 0 if ref_token == hyp_token else 1
            current.append(min(previous[i] + 1, current[i - 1] + 1, previous[i - 1] + cost))
        previous = current
    return previous[-1]


def wer(reference: str, hypothesis: str) -> float:
    """Word error rate on lowercased whitespace tokens; empty reference -> 0 or 1."""
    ref = reference.lower().split()
    hyp = hypothesis.lower().split()
    if not ref:
        return 0.0 if not hyp else 1.0
    return edit_distance(ref, hyp) / len(ref)


def cer(reference: str, hypothesis: str) -> float:
    """Character error rate on lowercased non-whitespace characters."""
    ref = [c for c in reference.lower() if not c.isspace()]
    hyp = [c for c in hypothesis.lower() if not c.isspace()]
    if not ref:
        return 0.0 if not hyp else 1.0
    return edit_distance(ref, hyp) / len(ref)


def _is_cjk(char: str) -> bool:
    return "\u4e00" <= char <= "\u9fff"


def _mixed_units(text: str) -> list[str]:
    """SEAME-style units: each CJK character is one unit, each Latin word is one unit."""
    units: list[str] = []
    buffer: list[str] = []
    for char in text.lower():
        if char.isspace():
            if buffer:
                units.append("".join(buffer))
                buffer = []
        elif _is_cjk(char):
            if buffer:
                units.append("".join(buffer))
                buffer = []
            units.append(char)
        else:
            buffer.append(char)
    if buffer:
        units.append("".join(buffer))
    return units


def mer(reference: str, hypothesis: str) -> float:
    """Code-switch-aware mixed error rate (documented approximation, not full SEAME).

    CJK spans are scored per character and Latin spans per word, merged into one
    unit sequence before alignment. Treated as a trend metric for zh/en mixing;
    the official SEAME scorer remains the leaderboard authority.
    """
    ref = _mixed_units(reference)
    hyp = _mixed_units(hypothesis)
    if not ref:
        return 0.0 if not hyp else 1.0
    return edit_distance(ref, hyp) / len(ref)


def _percentile(sorted_values: list[float], pct: float) -> float:
    """Nearest-rank percentile on an already sorted, non-empty list."""
    rank = max(1, min(len(sorted_values), int(-(-pct * len(sorted_values) // 1))))
    return sorted_values[rank - 1]


def post_stop_wait(waits_s: list[float]) -> dict:
    """Aggregate post-stop wait: seconds between user speech stop and final commit.

    First-class latency metric (docs/inference-serving.md): streaming partial
    commit targets the tail after the user stops talking, not average RTF.
    """
    if not waits_s:
        return {"count": 0, "mean": 0.0, "p50": 0.0, "p95": 0.0, "max": 0.0}
    ordered = sorted(waits_s)
    return {
        "count": len(ordered),
        "mean": sum(ordered) / len(ordered),
        "p50": _percentile(ordered, 0.50),
        "p95": _percentile(ordered, 0.95),
        "max": ordered[-1],
    }
