# Data specification

> 中文版: [data-spec.zh.md](data-spec.zh.md)

Two data systems feed HK Voice Agent: an open-corpus audio funnel and a closed
online-log flywheel. Both write versioned releases; nothing trains on an
unversioned pool.

## Audio funnel (Ray Data)

Stages run as `map_batches` operators with per-stage concurrency:

1. **decode** - container decode to PCM; corrupt files dropped with counters.
2. **resample** - 16 kHz mono, loudness-normalized. This is the single input
   rate shared by training and inference; sources at other rates are resampled
   once here, never again downstream.
3. **VAD** - silero VAD speech regions (acoustic endpointing, default);
   music-only and silence dropped. Qwen-Audio-Jev-Tiny is the candidate semantic
   endpointing and the VAD evaluator (`docs/eval-metrics.md`); both run behind
   the same `vad` callable signature (`hkvoiceagent/data/audio_funnel.py`).
4. **segment** - cut into 2-30 s utterances at VAD boundaries.
5. **align** - whisperX / MFA forced alignment; segments without confident
   word timestamps are quarantined, not silently kept.
6. **langID** - per-segment language tag over the trilingual inventory
   (yue / zh / en); mixed segments routed to the
   code-switch pool instead of being mislabeled monolingual
   (`docs/language-policy.md`).
7. **dedup** - exact SHA-256 on audio, then transcript MinHash LSH (0.8).
8. **SNR filter** - estimated SNR below the source floor is dropped.
9. **release** - versioned manifest + Parquet views; every stage writes
   kept/dropped/hours counters so published numbers are recomputable.

## License-audit gate

`hkvoiceagent/data/sources.yaml` lists every admitted corpus with license, status and use.
A source with `license_status: pending` never enters a release. Raw audio is
never redistributed; releases carry manifests and derived features only.
WenetSpeech audio terms are reviewed per clip source before its gate flips.
The yue / code-switching corpora (WenetSpeech-Yue, CantoMap, SEAME) enter the
same gate: useful exactly because Hong Kong trilingual data is scarce, admitted
only when their per-clip terms clear review.

## Closed data flywheel

`hkvoiceagent/data/online_log_feedback_loop.py` processes the loop end to end
(`--dry-run` prints the stage graph):

online logs -> trajectory restore -> failure attribution -> quality-tiered
filtering -> training -> eval -> canary release -> back to online logs.

Five mining signal classes: **failed tasks**, **complex tasks** (multi-turn,
multi-tool, multi-zone), **low-confidence samples**, **explicit user
corrections**, **implicit negative feedback** (repeats, rephrases, aborts).
Tiering grades label trust, not difficulty; the unit is one attributed
trajectory. The tier names are literal: they say who checked the label.

| tier | definition | rights |
|---|---|---|
| human-reviewed | engineer-reviewed: attribution step confirmed and the correction or target verified (ASR transcript checked, agent correction replayed, task + verifier sound) | trains at weight 1.0; the only tier that calibrates rewards and seeds regression probes |
| auto-attributed | auto-attributed with checkable signals (explicit user correction text, tool error code, re-decode agreement, PII check passed) and attribution confidence above threshold; no human review | trains at weight 0.3 in SFT only; never calibrates rewards; feeds the human-review queue |
| pending-repair | an automatic check failed: PII check, contradictory labels, low attribution confidence, contamination trip, suspected tool-contract bug (goes to a bug ticket, not training data) | repair lane: never trains until reworked and re-tiered |

Triage is three rules, checked in order:

1. An engineer correction is present -> human-reviewed.
2. Signals are consistent (clean success, or failure with a tool error code or
   user correction text) -> auto-attributed.
3. Automatic checks failed (unexplained outcome, PII check, contradictory
   labels, suspected tool bug) -> pending-repair.

### Repair lane: dirty rows are reworked, not buried

A tier is the current state of a row, not a permanent grade. Dirty data can
become good data; what it cannot do is skip the work that makes it good:

- **pending-repair -> auto-attributed**: rework at the cause - re-label the
  transcript, fix the tool contract and replay the call, re-run the failed
  check - then re-tier. The row must then pass the same signal-consistency
  rule as any fresh row.
- **auto-attributed -> human-reviewed**: promotion always needs an engineer
  sign-off (the review queue). Auto checks alone never promote.
- **human-reviewed -> pending-repair**: a regression or a reproduced bad case
  re-opens the row; the signature stays, the row is reworked again.
- **Drop, not repair**: rows whose cause is unfixable (PII that cannot be
  desensitized, corrupt audio, license violation) are dropped with a reason
  code, not carried as dirty.

So the answer to "can bad data train" is no, and the answer to "can bad data
become good data" is yes - through the repair lane, at the cost of the rework,
never by lowering the bar.

PII is desensitized before any log enters the flywheel (`docs/safety-playbook.md`).

## Review quality

Review is sampled, seeded and accountable. Only the human-review queue sees a
human; the queue is drawn from auto-attributed rows that already passed the
automatic checks, so review means confirm / reject / fix, never annotate from
scratch.

- **Seeded traps**: 5% of queue items are known-answer rows; a reviewer who
  approves a wrong seed or rejects a right one is flagged and their recent
  items are resampled.
- **Double-blind overlap**: 10% of items are independently reviewed twice;
  per-reviewer agreement (Cohen's kappa >= 0.7, plan value) is tracked.
- **Time and behavior telemetry**: per-item review time is logged; submissions
  below the calibrated reading floor, approve-all runs and zero-edit runs are
  drift signals, not verdicts, and trigger resampling.
- **Downstream accountability**: every human-reviewed row is signed (reviewer id,
  timestamp, decision). If the fix trained on it regresses or the bad case
  recurs, the batch is re-audited and that reviewer's queue share is
  resampled at 2x. Fix-hold rate is the final judge of review quality.
- **Calibration rounds**: monthly, all reviewers label the same small set;
  disagreements settle into the rubric as concrete accept / reject examples.

Reviewers are never ranked by throughput alone: that farms rubber-stamping.
Review-quality signals are rubric-bounded like every other gate in this repo.

## Synthesis QC: three preventions

`hkvoiceagent/data/synthetic_audio_quality_checks.py` gates every synthetic / augmented batch:

| Prevention | Check | Bound |
|---|---|---|
| anti-distortion | transcript edit similarity vs reference | >= 0.85 (and <= max when tightened) |
| anti-distribution-shift | KL of length-bin + langID histograms vs release | <= 0.15 each |
| anti-answer-contamination | 8-gram overlap vs eval pool | <= 0.2 |

Long-tail coverage targets: scenario noise, barge-in / interruption, multi-zone
capture, accents, multi-turn anaphora, ambiguous commands, trilingual
code-switching (yue / zh / en segments inside one turn). Code-switch synthesis
covers all four pair classes on quota - yue-en / zh-yue / yue-zh-en / zh-en
(shares in `docs/dataset-budget.md`) - because real corpora cover only yue-en
and zh-en. Synthesis uses the CosyVoice2 line (native `yue` and `zh/en`
code-switch tokens); its documented native mixing covers zh-en, while
yue-containing intra-utterance mixes (zh-yue, yue-zh-en) clear the three gates
above like every other synthetic row or are dropped. Augmented clips keep the
reference transcript or a gated paraphrase, never free-form rewrites.
Segment-level langID labels follow the trilingual inventory
(`docs/language-policy.md`).

## Sample schema

One manifest row: `id`, `source`, `audio_path`, `duration_s`, `sample_rate`,
`lang`, `transcript`, `alignment` (word timestamps), `snr_db`, `zone`,
`noise_profile`, `license_ref`, `release_version`. Trajectory pools use
`hkvoiceagent/harness/trajectory_schema.py` instead. SFT / RL views are generated from the release,
never hand-edited.

## Known gaps

- The funnel is specified, not yet executed at corpus scale; counters and
  thresholds are the contract the first run must report against.
- SNR estimation without a clean reference is heuristic; the floor is
  calibrated per source on a listening sample before the first release.