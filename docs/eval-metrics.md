# Evaluation metrics

> 中文版: [eval-metrics.zh.md](eval-metrics.zh.md)

Every promotion (base, quantization, objective, draft) must beat the recorded
baseline on the gated suites. Metrics split into automated arithmetic and a
human rubric; neither alone promotes a model.

## Recognition

| Metric | Definition | Where |
|---|---|---|
| WER | word-level edit distance / reference words | `voiceagent/eval/speech_metrics.py:wer` |
| CER | character-level, whitespace-insensitive | `voiceagent/eval/speech_metrics.py:cer` |
| MER | code-switch mixed units: CJK per char, Latin per word | `voiceagent/eval/speech_metrics.py:mer` (documented approximation) |
| SEAME | official code-switch scorer on the SEAME corpus | plan: external scorer, leaderboard authority |

Dialect slices (22 Chinese dialects for the Qwen3-ASR family) are reported
per slice, never averaged away; accent slices come from Common Voice.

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
  via `voiceagent/eval/speech_metrics.py:post_stop_wait`. First-class, alerted, never buried
  inside an average.

## Automated vs human rubric

Automated gates run on every candidate. The human rubric (blind A/B,
naturalness, interruption handling, clarification appropriateness) runs on
the promotion slice: 5% of DPO pairs audited during labeling, and a fixed
200-episode cockpit suite before release. Disagreement between automated
gain and human preference blocks promotion and opens a bad-case cluster.

## Contamination checks

Every training pool passes `voiceagent/data/synthetic_audio_quality_checks.py` answer-contamination against
the eval suites (8-gram overlap <= 0.2). Eval transcripts are hashed into a
release-pinned blocklist; a pool that trips the gate is quarantined, and the
flywheel records which mining signal produced it.

## Honest gaps

- MER here is an approximation; the official SEAME scorer is the authority
  for leaderboard claims.
- The 200-episode human suite and baseline files are plan artifacts; the
  first measured run records them.