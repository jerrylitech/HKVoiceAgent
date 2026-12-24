# Evaluation metrics

> 中文版: [eval-metrics.zh.md](eval-metrics.zh.md)

Every promotion (base, quantization, objective, draft) must beat the recorded
baseline on the gated suites. Metrics split into automated arithmetic and a
human rubric; neither alone promotes a model.

## Recognition

| Metric | Definition | Where |
|---|---|---|
| WER | word-level edit distance / reference words | `hkvoiceagent/eval/speech_metrics.py:wer` |
| CER | character-level, whitespace-insensitive | `hkvoiceagent/eval/speech_metrics.py:cer` |
| MER | code-switch mixed units: CJK per char, Latin per word; the designated metric for the code-switch (混说) slice | `hkvoiceagent/eval/speech_metrics.py:mer` (documented approximation) |
| SEAME | official code-switch scorer on the SEAME corpus | plan: external scorer, leaderboard authority |

WER and CER report monolingual slices. The code-switch slice is scored with
MER, never with WER or CER over blended text: mixed-unit counting is exactly
what a mixed sentence needs, and a blended WER hides which language broke.
Dialect slices (22 Chinese dialects for the Qwen3-ASR family) are reported
per slice, never averaged away; accent slices come from Common Voice. The
trilingual core reports yue / zh / en slices plus a code-switch slice
(`docs/language-policy.md`), so Cantonese quality is never hidden inside a
blended Chinese number.

## VAD and endpointing

| Metric | Definition | Where |
|---|---|---|
| Boundary F1 | onset / offset within 200 ms of the reference boundary | plan: `hkvoiceagent/eval/vad_metrics.py` |
| Frame accuracy | speech / silence frame decision vs reference | plan: same |
| Endpoint decision latency | decision time minus reference boundary; p50/p95/max | plan: same |

Reference truth is seeded scenario audio with known boundaries
(`hkvoiceagent/harness/scenario_simulator.py`) plus MFA alignment boundaries on
real corpora. silero VAD (acoustic endpointing) is the default VAD and one
contestant; Qwen-Audio-Jev-Tiny (semantic endpointing, one decision per 160 ms)
is the candidate evaluator and the A/B contestant (`docs/model-selection.md`).
Evaluator readouts never replace the reference truth above.

## Synthesis

UTMOS, DNSMOS, NISQA (predicted MOS) and seed-tts-eval (speaker similarity,
WER of synthesized speech re-transcribed). Predicted MOS is a trend metric;
promotion additionally requires the human rubric below.

## Interaction and latency

- **Task success rate**, **tool-call accuracy** (name + arguments),
  **multi-task completion** from the six-segment outcome.
- **Barge-in recovery rate**: fraction of scripted interruptions after which
  the agent completes the original or corrected task.
- **RTF**: decode time / audio duration, per tier.
- **End-to-end latency**: speech stop -> first system audio.
- **Post-stop wait**: speech stop -> final committed transcript; p50/p95/max
  via `hkvoiceagent/eval/speech_metrics.py:post_stop_wait`. First-class, alerted, never buried
  inside an average.
- **Full-duplex gates** (docs/full-duplex.md): barge-in stop latency
  (p50/p95/max), interruption correctness (yielded in time **and** rollback
  accounting ran), double-talk resolution (every overlap window closes with a
  floor decision), chime-in timing and backchannel coverage - all via
  `hkvoiceagent/eval/duplex_interaction_metrics.py` over the duplex event log.
  Chime-in and backchannel rates are rubric-bounded, not maximized.
- **Language-consistency gates** (docs/language-policy.md): response-language
  accuracy, code-switch preservation and language confusion rate via
  `hkvoiceagent/eval/language_consistency_metrics.py` over the reply-language
  decision log - release gates on accuracy and confusion, monitored per
  scenario family on preservation. Rubric-bounded, not maximized: an agent
  that answers everything in one language must not farm the confusion term.

## Automated failure analysis and repair routing

Failure analysis follows the AutoFA pattern. Every failed episode passes a
preflight cheating check before judging; flagged episodes are counted
separately and never train. The judge labels one failure mode per failed
episode at the earliest non-recovered step and attributes the outcome cause to
model, harness or grader. Each label carries an evidence receipt: `trace`,
`verifier`, `artifacts` and `raw_outcome` are each marked included or absent;
missing evidence is recorded as absent, never guessed, and an under-evidenced
failure makes the judge abstain with `outcome_cause_unavailable`.

Repair suggestions map each fault to the incremental ladder in
`docs/ops-runbook.md`: Rung 1 harness / verifier repair with no training,
Rung 2 incremental SFT, Rung 3 DPO for TTS voice only, Rung 4 GRPO. TTS
quality is never optimized with RL, and UTMOS / NISQA stay offline labelers,
never RL rewards. Unattributed failures never enter training.

A failure detector is promotable only when it covers more than 1% of failures,
reaches `ppv_at_pi0` >= 70%, keeps judge adherence >= 90% in completed
review, and comes from at least 5 distinct source tasks; repeated rollouts of
one task count once. Dashboard EVAL renders automated failure analysis (KPIs,
failure modes with evidence receipts and repair routes) and failure detector
quality separately from quality trends.

## Automated vs human rubric

Automated gates run on every candidate. The human rubric (blind A/B,
naturalness, interruption handling, clarification appropriateness, reply
language fit) runs on
the promotion slice: 5% of DPO pairs audited during labeling, and a fixed
200-episode scenario-family suite before release. Disagreement between automated
gain and human preference blocks promotion and opens a bad-case cluster.

## Contamination checks

Every training pool passes `hkvoiceagent/data/synthetic_audio_quality_checks.py` answer-contamination against
the eval suites (8-gram overlap <= 0.2). Eval transcripts are hashed into a
release-pinned blocklist; a pool that trips the gate is quarantined, and the
flywheel records which mining signal produced it.

## Known gaps

- MER here is the designated code-switch metric but a documented
  approximation of the mixed-unit counting; the official SEAME scorer is the
  authority for leaderboard claims.
- The 200-episode human suite and baseline files are plan artifacts; the
  first measured run records them.