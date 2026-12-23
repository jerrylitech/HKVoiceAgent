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
Tiers: gold (engineer-reviewed) trains and calibrates rewards; silver
(auto-attributed) trains with lower weight; bronze is quarantined. PII is
desensitized before any log enters the flywheel (`docs/safety-playbook.md`).

## Synthesis QC: three preventions

`hkvoiceagent/data/synthetic_audio_quality_checks.py` gates every synthetic / augmented batch:

| Prevention | Check | Bound |
|---|---|---|
| anti-distortion | transcript edit similarity vs reference | >= 0.85 (and <= max when tightened) |
| anti-distribution-shift | KL of length-bin + langID histograms vs release | <= 0.15 each |
| anti-answer-contamination | 8-gram overlap vs eval pool | <= 0.2 |

Long-tail coverage targets: scenario noise, barge-in / interruption, multi-zone
capture, accents, multi-turn anaphora, ambiguous commands, trilingual
code-switching (yue / zh / en segments inside one turn). Synthesis uses the
CosyVoice2 line (native `yue` and `zh/en` code-switch tokens); augmented clips
keep the reference transcript or a gated paraphrase, never free-form rewrites.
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