# Model selection

> 中文版: [model-selection.zh.md](model-selection.zh.md)

Three model families: ASR tiers, a TTS line, and end-to-end speech dialogue (S2S).
All bases are public open weights; model downloads are SHA-256-pinned
(`docs/inference-serving.md`).

## ASR tiers

| Model | Role | Languages | Serving tier |
|---|---|---|---|
| Qwen3-ASR 1.7B (8bit) | accuracy tier | 30 languages + 22 Chinese dialects | server / edge-pro |
| Qwen3-ASR 0.6B (4bit) | edge tier | same family, smaller | on-device MLX |
| SenseVoice Small | fast multilingual | zh / yue / en / ja / ko | server, low latency |
| MOSS-Transcribe-Diarize | meetings | zh / en, multi-speaker | server, ≤ 8 speaker labels |
| Whisper-large-v3 | OPD teacher | multilingual | server only, never shipped |

Routing: the edge tier answers first; the server tier re-scores low-confidence
segments. Whisper-large-v3 is a distillation teacher for the accuracy tier,
not a production endpoint - its latency profile does not fit the real-time
interaction budgets. The trilingual core is covered at every tier: SenseVoice
carries explicit yue support (FunAudioLLM, arXiv:2407.04051) and the Qwen3-ASR
family covers Cantonese among its Chinese dialects (`docs/language-policy.md`).

## TTS line

CosyVoice2 for streaming synthesis: zero-shot speaker prompts from consented
reference audio only (`docs/safety-playbook.md`), instructable style, and
chunked streaming so first-audio latency stays inside the interaction budget.
Its tokenizer carries native `yue` plus `zh/en` / `en/zh` code-switch language
tokens (FunAudioLLM/CosyVoice `tokenizer.py`), so Cantonese replies and mixed
segments are synthesized without a separate dialect model. Preference tuning is
SFT + DPO with UTMOS / NISQA as offline pair labelers
(`docs/reward-design.md` explains why they are never an RL reward).

Higgs Audio v3 (`bosonai/higgs-audio-v3-tts-4b`, Boson AI, Hugging Face model
card, 2026) is a research/ablation candidate only: conversational expressiveness,
zero-shot cloning and inline emotion/prosody tags are worth measuring against
CosyVoice2, but the Boson Higgs Audio v3 Research and Non-Commercial License bars
production use, so the production line stays CosyVoice2 (Apache-2.0).

Qwen3-TTS-12Hz (`Qwen/Qwen3-TTS-12Hz-*`, QwenLM/Qwen3-TTS, arXiv:2601.15621,
2026) is the local smoke synthesizer and a TTS A/B contestant: 0.6B / 1.7B open
weights (Apache-2.0), 10 languages, streaming generation. Its dialect voice
profiles carry no documented yue support, so it does not displace CosyVoice2 for
Cantonese replies; smoke yue replies synthesize with Auto language selection and
check wiring only (`docs/smoke-test.md`).

## End-to-end speech dialogue (S2S)

Post-training on the public base Qwen2.5-Omni (Qwen Team, arXiv:2503.20215, 2025).
S2S keeps
paralinguistic context (tone, hesitation, barge-in) that a cascaded
ASR -> LLM -> TTS path discards. It is trained with the same agent GRPO
recipe (`hkvoiceagent/train/configs/grpo_agent.yaml`) and must beat the cascade on task
success and barge-in recovery before it replaces any cascade tier. S2S bases
are weaker at text-only tool reasoning today, so the gate stays.

## VAD and endpointing

silero VAD stays the default VAD: acoustic endpointing, tiny footprint, runs in
the funnel at every scale (`docs/data-spec.md`). Qwen-Audio-Jev
(`QwenAudio/Qwen-Audio-Jev`, arXiv:2610.21614, 2026) is the candidate addition:
Qwen-Audio-3.1-Jev-Tiny returns a structured decision over an audio window every
160 ms, covering semantic endpointing and rolling SNR, CPU-capable. It enters
as the VAD evaluator and the A/B contestant first (`docs/eval-metrics.md`);
promotion to default is gated on those metrics. Weights keep their upstream
license and pass the license gate before adoption.

## Speculative decoding drafts

DFlash and Distil-Whisper drafts, as public prior art from
[sgl-project/sglang-omni](https://github.com/sgl-project/sglang-omni) (Voxt).
Drafts are optional accelerators: acceptance rate is measured per tier before
enabling, and a draft that lowers acceptance below the break-even point is
disabled.

## Checkpoint and model management

Every completed training or optimization run registers a checkpoint record:
checkpoint id, base model, stage, step, data release, eval gate result, artifact
path and SHA-256 digest, and status. Dashboard statuses are `superseded`,
`kept`, `promoted` and `smoke`. Promotion requires the eval gate in
`docs/eval-metrics.md` to beat the recorded baseline and the release checklist
to pass; a canary checkpoint stays on a slice until traffic gates clear. The
registry retains the current promoted checkpoint plus prior promoted
checkpoints for one-step rollback (`docs/ops-runbook.md`).

Model management is one table with one row per checkpoint: status, base model
and license, intended use, training data release, eval evidence, limitations,
safety gates, artifact digest, and owner / status. The smoke checkpoint is
labelled wiring only and is not a quality gate. Dashboard Model renders the
checkpoint registry as this model management table, with no separate card
layout.

## Selection rules

- Every swap (base, quantization, draft) must beat the recorded eval baseline
  before promotion; the gate lives in `docs/eval-metrics.md`.
- Quantization tiers are validated per language: 4bit must not regress
  dialect CER beyond the agreed budget.
- Known gap: tier routing thresholds and draft acceptance break-evens are
  plan values until the first measured run.