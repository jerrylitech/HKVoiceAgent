# Inference and serving

> 中文版: [inference-serving.zh.md](inference-serving.zh.md)

Two deployment tiers and one latency doctrine: the user-perceived tail after
they stop talking matters more than average throughput.

## Tiers

| Tier | Runtime | Models | Where |
|---|---|---|---|
| on-device | SGLang-Omni MLX | Qwen3-ASR 0.6B (4bit), small TTS | Apple silicon, local-first |
| edge-pro / server | vLLM | Qwen3-ASR 1.7B (8bit), S2S bases | server GPU |
| server fast path | faster-whisper | Whisper-family fallback | server CPU/GPU |
| teacher only | vLLM | Whisper-large-v3 | never shipped |

The on-device tier is the privacy default: audio never leaves the device
unless the user opts into server re-scoring, and even then only text
transcripts go to the LLM, never audio (`docs/safety-playbook.md`).

## Streaming partial commit and post-stop wait

Long-recording dictation classically buffers everything until the user
stops, then decodes: the post-stop wait grows with recording length. Voxt
([sgl-project/sglang-omni](https://github.com/sgl-project/sglang-omni))
reports post-stop wait dropping from 32.3 s to 2.6 s on a 4m46s dictation
via streaming partial commit (method in Voxt `docs/eval.md`): decode
continuously, commit stable prefixes, revise only the unstable tail.

We adopt the same design and make **post-stop wait latency** (seconds from
speech stop to final committed transcript) a first-class metric: it is
aggregated by `hkvoiceagent/eval/speech_metrics.py:post_stop_wait`, alerted at p95 > 3 s
(`hkvoiceagent/telemetry/alerts.yml`), and reported next to RTF in every eval run.

The commit boundary (`commit_lag_s`) is shared with the full-duplex rollback
policy (docs/full-duplex.md): a barge-in discards only the uncommitted tail and
keeps the committed prefix, so transcript state cannot diverge between
speaking and being interrupted.

## Speculative decoding

DFlash / Distil-Whisper drafts (public, from Voxt) accelerate the server
tier. Acceptance rate is measured per language before enabling; a draft
below break-even is disabled.

## Research-only TTS candidate

Higgs Audio v3 (`bosonai/higgs-audio-v3-tts-4b`) can be served for ablations
with SGLang-Omni: `sgl-omni serve --model-path bosonai/higgs-audio-v3-tts-4b`
(cookbook `higgs_tts`). The Boson Higgs Audio v3 Research and Non-Commercial
License keeps it out of every production tier; the shipped TTS line remains
CosyVoice2 (`docs/model-selection.md`).

## Lifecycle and integrity

- **10-min idle unload**: tiers unload weights after 10 minutes without
  requests; reload is lazy on the next request and its cold-start latency is
  tracked separately so it never pollutes warm-path SLOs.
- **SHA-256-pinned downloads**: every model artifact is fetched against a
  pinned digest; a mismatch aborts startup instead of serving silently.
- Hotword / dictionary biasing is applied at decode time from the user's
  consented contact and media lists, on-device.

## Honest gaps

- The MLX runtime path and the partial-commit reviser are specified, not
  implemented here; the Voxt numbers are their measurements, not ours.
- Cold-start after idle unload on Apple silicon needs measurement before
  the 10-minute constant is trusted.