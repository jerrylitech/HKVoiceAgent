"""Three-prevention QC gates for synthetic / augmented speech data.

Anti-distortion, anti-distribution-shift, anti-answer-contamination. Pure
python so the same gates run standalone (`--batch`), in CI and inside the
future Ray Data funnel (docs/data-spec.md). Every gate returns (ok, detail)
and never touches audio. A failing sample is quarantined, never silently kept.
"""

from __future__ import annotations

import argparse
import json
import math
import pathlib
from collections import Counter


def _edit_distance(a: list[str], b: list[str]) -> int:
    if not a:
        return len(b)
    previous = list(range(len(a) + 1))
    for j, token_b in enumerate(b, start=1):
        current = [j]
        for i, token_a in enumerate(a, start=1):
            cost = 0 if token_a == token_b else 1
            current.append(min(previous[i] + 1, current[i - 1] + 1, previous[i - 1] + cost))
        previous = current
    return previous[-1]


def text_similarity(a: str, b: str) -> float:
    """Normalized edit similarity in [0, 1] over lowercased characters."""
    ca = [c for c in a.lower() if not c.isspace()]
    cb = [c for c in b.lower() if not c.isspace()]
    if not ca and not cb:
        return 1.0
    return 1.0 - _edit_distance(ca, cb) / max(len(ca), len(cb))


def check_distortion(
    reference_text: str,
    synth_text: str,
    min_similarity: float = 0.85,
    max_similarity: float = 1.0,
) -> tuple[bool, str]:
    """Prevention 1: augmentation must not distort the spoken content.

    The transcript of a synthesized / augmented clip must stay inside the
    similarity bounds against the reference transcript: below min means the
    content drifted; above max (when tightened) means a near-duplicate that
    adds no diversity.
    """
    sim = text_similarity(reference_text, synth_text)
    if sim < min_similarity:
        return False, f"distorted: similarity {sim:.3f} < {min_similarity}"
    if sim > max_similarity:
        return False, f"near-duplicate: similarity {sim:.3f} > {max_similarity}"
    return True, f"ok: similarity {sim:.3f}"


def _length_bin(seconds: float) -> int:
    return min(int(seconds // 5), 11)


def _normalized_hist(values: list) -> dict:
    counts = Counter(values)
    total = sum(counts.values())
    return {key: count / total for key, count in counts.items()}


def kl_divergence(p: dict, q: dict, eps: float = 1e-6) -> float:
    """KL(p || q) over the union of keys with additive smoothing."""
    keys = set(p) | set(q)
    return sum(
        (p.get(k, 0.0) + eps) * math.log((p.get(k, 0.0) + eps) / (q.get(k, 0.0) + eps))
        for k in keys
    )


def check_distribution_shift(
    batch_lengths_s: list[float],
    reference_lengths_s: list[float],
    batch_langs: list[str],
    reference_langs: list[str],
    max_kl: float = 0.15,
) -> tuple[bool, dict]:
    """Prevention 2: synthetic batches must not shift the training distribution.

    Embedding-free check: KL divergence of length-bin and langID histograms
    against the released reference pool, each bounded by max_kl.
    """
    length_kl = kl_divergence(
        _normalized_hist([_length_bin(x) for x in batch_lengths_s]),
        _normalized_hist([_length_bin(x) for x in reference_lengths_s]),
    )
    lang_kl = kl_divergence(_normalized_hist(batch_langs), _normalized_hist(reference_langs))
    ok = length_kl <= max_kl and lang_kl <= max_kl
    return ok, {"length_kl": length_kl, "lang_kl": lang_kl, "max_kl": max_kl}


def _ngrams(units: list[str], n: int) -> set[tuple[str, ...]]:
    return {tuple(units[i : i + n]) for i in range(len(units) - n + 1)}


def check_answer_contamination(
    synth_text: str,
    eval_texts: list[str],
    n: int = 8,
    max_overlap: float = 0.2,
) -> tuple[bool, float]:
    """Prevention 3: synthetic prompts must not leak eval-set answers.

    Word n-gram overlap against the eval pool (character n-grams for short or
    CJK-dense text). Overlap above max_overlap quarantines the sample.
    """
    units = synth_text.lower().split()
    if len(units) < n:
        units = [c for c in synth_text.lower() if not c.isspace()]
    if len(units) < n:
        normalized = "".join(units)
        leaked = any(normalized and normalized in t.lower() for t in eval_texts)
        return (not leaked), (1.0 if leaked else 0.0)
    synth_grams = _ngrams(units, n)
    eval_grams: set[tuple[str, ...]] = set()
    for text in eval_texts:
        eval_units = text.lower().split()
        if len(eval_units) < n:
            eval_units = [c for c in text.lower() if not c.isspace()]
        eval_grams |= _ngrams(eval_units, n)
    overlap = len(synth_grams & eval_grams) / len(synth_grams)
    return overlap <= max_overlap, overlap


def run_batch(
    rows: list[dict],
    eval_texts: list[str],
    reference_lengths_s: list[float],
    reference_langs: list[str],
) -> list[dict]:
    """Run all three preventions per manifest row: {"reference", "synth", "duration_s", "lang"}."""
    results = []
    batch_lengths = [float(row["duration_s"]) for row in rows]
    batch_langs = [row["lang"] for row in rows]
    shift_ok, shift_detail = check_distribution_shift(
        batch_lengths, reference_lengths_s, batch_langs, reference_langs
    )
    for row in rows:
        distortion_ok, distortion_detail = check_distortion(row["reference"], row["synth"])
        clean_ok, clean_detail = check_answer_contamination(row["synth"], eval_texts)
        results.append(
            {
                "id": row.get("id", ""),
                "ok": distortion_ok and clean_ok and shift_ok,
                "anti_distortion": distortion_detail,
                "anti_contamination": clean_detail,
                "anti_shift": shift_detail if not shift_ok else "ok",
            }
        )
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Gate a synthetic / augmented batch (JSONL in).")
    parser.add_argument(
        "--batch", required=True, help="rows: id, reference, synth, duration_s, lang"
    )
    parser.add_argument("--eval-pool", default="", help="eval texts (JSONL: {text: ...})")
    parser.add_argument("--reference", default="", help="released pool (JSONL: duration_s, lang)")
    args = parser.parse_args()
    rows = [
        json.loads(line)
        for line in pathlib.Path(args.batch).read_text().splitlines()
        if line.strip()
    ]
    eval_texts = []
    if args.eval_pool:
        eval_texts = [
            json.loads(line)["text"]
            for line in pathlib.Path(args.eval_pool).read_text().splitlines()
            if line.strip()
        ]
    ref_lengths, ref_langs = [], []
    if args.reference:
        for line in pathlib.Path(args.reference).read_text().splitlines():
            if line.strip():
                row = json.loads(line)
                ref_lengths.append(float(row["duration_s"]))
                ref_langs.append(row["lang"])
    else:
        ref_lengths = [float(row["duration_s"]) for row in rows]
        ref_langs = [row["lang"] for row in rows]
    results = run_batch(rows, eval_texts, ref_lengths, ref_langs)
    kept = sum(1 for item in results if item["ok"])
    print(json.dumps({"kept": kept, "quarantined": len(results) - kept}, indent=2))
    for item in results:
        if not item["ok"]:
            print(json.dumps(item, ensure_ascii=False))


if __name__ == "__main__":
    main()
