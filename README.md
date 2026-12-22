# VoiceAgent

[![CI](https://github.com/jerrylitech/VoiceAgent/actions/workflows/ci.yml/badge.svg)](https://github.com/jerrylitech/VoiceAgent/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE) [![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)

English | [中文](README.zh.md)

**A production-grade factory for cockpit voice agents.**

VoiceAgent turns open speech corpora into a cockpit-style voice assistant you can trust:
every lifecycle stage is reproducible from scripts and configs in this repository, with
telemetry-first operations. The product domain is in-vehicle
voice interaction — cabin noise, barge-in, multi-zone mic arrays, accents, multi-turn
reference and ambiguous commands — treated as ordinary hard product conditions.

data -> model -> training -> inference -> harness -> eval -> safety -> ops

| Stage | Module | Stack |
|---|---|---|
| Data | `voiceagent/data/` | Ray Data audio funnel (decode -> 16 kHz mono -> silero VAD -> segment -> forced alignment -> langID -> dedup -> SNR filter -> versioned release), license-audit gate per source, closed flywheel, synthesis three-prevention QC |
| Model | `docs/model-selection.md` | ASR: Qwen3-ASR 1.7B/0.6B, SenseVoice Small, MOSS-Transcribe-Diarize, Whisper-large-v3 teacher; TTS: CosyVoice2 (production), Higgs Audio v3 (research-only); S2S: Qwen2.5-Omni |
| Training | `voiceagent/train/configs/` | SFT + rejection sampling; ASR GRPO `R = gate(langID)·(1−CER)`; TTS SFT+DPO (UTMOS/NISQA as offline labeler); agent GRPO with trajectory + process rewards |
| Inference | `docs/inference-serving.md` | SGLang-Omni MLX on-device (Apple silicon), vLLM / faster-whisper server tiers, streaming partial commit, post-stop wait as a first-class metric |
| Harness | `voiceagent/harness/` | seeded cockpit simulator (noise, barge-in, multi-zone), tool-calling sandbox, six-segment trajectory schema, hotword biasing, diarization ≤ 8 speakers |
| Eval | `voiceagent/eval/` | WER/CER/SEAME/MER, UTMOS/DNSMOS/NISQA/seed-tts-eval, RTF, task success, tool-call accuracy, barge-in recovery, post-stop wait, contamination checks |
| Safety | `docs/safety-playbook.md` | pre-release red/blue gates: voice-clone consent, deepfake misuse, audio prompt injection, PII desensitization, watermark checks; local-first privacy |
| Ops | `voiceagent/telemetry/`, `deploy/` | OpenTelemetry, Prometheus, Grafana, SLOs, canary + rollback gates, flywheel operations, bad-case kanban |

Safety sits before Ops: nothing ships until the red/blue playbook passes; canary and
rollback gates then live in Ops.

## Quickstart

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
make funnel    # audio funnel over a manifest: decode -> 16 kHz mono -> VAD -> align -> langID -> dedup -> SNR -> release
make qc        # three-prevention QC over a synthetic batch: distortion, distribution shift, contamination
make flywheel  # closed data flywheel over online logs: restore -> attribute -> tier -> pools
make sim       # seeded cockpit episode + six-segment trajectory (JSON; no audio)
make plan      # print the flywheel stage graph + five mining signals
make qa        # ruff check + format --check + mypy + pytest (CPU only, no network)
```

The code above is the real implementation and runs on CPU: funnel, QC, flywheel
and simulator are exercised by the test suite. Model training, serving and
corpus-scale audio runs execute at the production kickoff —
`voiceagent/train/configs/`, `voiceagent/telemetry/` and `deploy/` are wired
in there, not here. No training,
serving or audio pipeline runs in CI. That gap is stated, not hidden.

## Design docs

- `docs/data-spec.md` - audio funnel, license audit, closed flywheel, synthesis QC
- `docs/model-selection.md` - ASR tiers, TTS line, S2S leg, speculative-decoding drafts
- `docs/training-objectives.md` - SFT / rejection sampling / GRPO / DPO ladder, ablations
- `docs/reward-design.md` - gated partial credit, process rewards, anti-hacking
- `docs/inference-serving.md` - MLX edge + server tiers, streaming partial commit, unloading
- `docs/harness-sandbox.md` - cockpit simulator, tool sandbox, trajectory schema
- `docs/eval-metrics.md` - metric definitions, automated vs human rubric, contamination
- `docs/safety-playbook.md` - red/blue pre-release gates, privacy defaults
- `docs/ops-runbook.md` - SLOs, canary/rollback, flywheel operations, bad-case mining
- `docs/distributed.md` - Ray / verl / vLLM topology and sizing (plan-only)

Every doc has a Chinese counterpart (`*.zh.md`).

## Consumers

None yet. The cockpit simulator is the only workload driver; external consumers will be
added as ordinary OpenAI-compatible clients once an endpoint is actually served.

## References

- Shao, Z., et al. "DeepSeekMath: Pushing the Limits of Mathematical Reasoning in Open
  Language Models." arXiv:2402.03300 (2024). Groupwise relative advantage (GRPO) behind
  our gated group rewards (`docs/reward-design.md`).
- Amodei, D., et al. "Concrete Problems in AI Safety." arXiv:1606.06565 (2016).
  Reward-hacking taxonomy behind the stacked anti-hacking gates (`docs/reward-design.md`).
- Sheng, G., et al. "HybridFlow: A Flexible and Efficient RLHF Framework."
  arXiv:2409.19256 (2024). verl rollout/trainer decoupling; async server mode is a
  candidate topology, not the default (`docs/distributed.md`).
- Du, Z., et al. "CosyVoice 2: Scalable Streaming Speech Synthesis with Large Language
  Models." arXiv:2412.10117 (2024). Production streaming TTS line.
- Qwen Team. "Qwen2.5-Omni Technical Report." arXiv:2503.20215 (2025). Public S2S base.
- Boson AI. "Higgs Audio v3 TTS 4B." Hugging Face model card, 2026.
  https://huggingface.co/bosonai/higgs-audio-v3-tts-4b. Research/ablation TTS candidate
  under the Boson Higgs Audio v3 Research and Non-Commercial License; production TTS
  stays CosyVoice2 (`docs/model-selection.md`, `docs/inference-serving.md`).
- SGLang Omni Team. "Voxt: streaming partial-commit speech-to-text." GitHub repository
  sgl-project/sglang-omni, 2026. https://github.com/sgl-project/sglang-omni. Public
  prior art for streaming partial commit: post-stop wait 32.3s -> 2.6s on a 4m46s
  dictation (method in Voxt `docs/eval.md`), and DFlash / Distil-Whisper speculative
  drafts (`docs/inference-serving.md`).

## License

MIT - see [LICENSE](LICENSE). Referenced model weights keep their own licenses
(see `docs/model-selection.md`).
