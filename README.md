# 🎙️ HK Voice Agent

[![CI](https://github.com/jerrylitech/HKVoiceAgent/actions/workflows/ci.yml/badge.svg)](https://github.com/jerrylitech/HKVoiceAgent/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE) [![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)

English | [中文](README.zh.md)

**A subproject of [Voice Agent](https://jerrylitech.github.io/#agent-voice): an open lifecycle for multilingual (Hong Kong trilingual code-switching) voice agents.**

HK Voice Agent turns open speech corpora into a multilingual voice assistant. Every
lifecycle stage has scripts and configs in this repository, with telemetry-first
operations. The product domain is Hong Kong trilingual conversation: Cantonese (yue),
Mandarin (zh) and English (en) mixing inside a single turn ("trilingual
code-switching"), answered in the language the user expects. Scenario families (daily,
office, cockpit) treat hard conditions (noise, barge-in, multi-zone mic arrays, accents,
multi-turn reference, ambiguous commands) as product requirements. The cockpit is one
scenario family among three.

data -> model -> training -> inference -> harness -> eval -> safety -> ops

| Stage | Module | Stack |
|---|---|---|
| Data | `hkvoiceagent/data/` | Ray Data audio funnel (decode -> 16 kHz mono -> silero VAD -> segment -> forced alignment -> langID -> dedup -> SNR filter -> versioned release), license-audit gate per source, closed flywheel, synthesis three-prevention QC |
| Model | `docs/model-selection.md` | ASR: Qwen3-ASR 1.7B/0.6B (22 Chinese dialects incl. Cantonese), SenseVoice Small (yue / zh / en), MOSS-Transcribe-Diarize, Whisper-large-v3 teacher; TTS: CosyVoice2 (production; native `yue` + `zh/en` code-switch tokens), Qwen3-TTS-12Hz (smoke + A/B), Higgs Audio v3 (research-only); S2S: Qwen2.5-Omni |
| Training | `hkvoiceagent/train/configs/` | SFT + rejection sampling; ASR GRPO `R = gate(langID)*(1−CER)`; TTS SFT+DPO (UTMOS/NISQA as offline labeler); agent GRPO with trajectory + process rewards |
| Inference | `docs/inference-serving.md` | SGLang-Omni MLX on-device (Apple silicon), vLLM / faster-whisper server tiers, streaming partial commit, post-stop wait metric |
| Harness | `hkvoiceagent/harness/` | seeded scenario simulator (daily / office / cockpit families; noise, barge-in, multi-zone), trilingual turn generator + response-language policy (yue / zh / en), full-duplex session manager (floor policy, barge-in rollback), tool-calling sandbox, six-segment trajectory schema, hotword biasing, diarization ≤ 8 speakers |
| Eval | `hkvoiceagent/eval/` | WER/CER, code-switch MER/SEAME, UTMOS/DNSMOS/NISQA/seed-tts-eval, RTF, task success, tool-call accuracy, barge-in recovery, post-stop wait, duplex interaction gates, language-consistency gates, contamination checks |
| Safety | `docs/safety-playbook.md` | pre-release red/blue gates: voice-clone consent, deepfake misuse, audio prompt injection, PII desensitization, watermark checks; local-first privacy |
| Ops | `hkvoiceagent/telemetry/`, `deploy/` | OpenTelemetry, Prometheus, Grafana, SLOs, canary + rollback gates, eight-stage smoke dashboard with annotation / feedback / test tabs, local feedback collector, flywheel operations, bad-case kanban |

The red/blue safety playbook (`docs/safety-playbook.md`) passes before release; canary and
rollback gates then run in Ops.

## Quickstart

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
make funnel    # audio funnel over a manifest: decode -> 16 kHz mono -> VAD -> align -> langID -> dedup -> SNR -> release
make qc        # three-prevention QC over a synthetic batch: distortion, distribution shift, contamination
make flywheel  # closed data flywheel over online logs: restore -> attribute -> tier -> pools
make sim       # seeded scenario episode (family: daily / office / cockpit) + six-segment trajectory (JSON; no audio)
make duplex    # seeded full-duplex trajectory: barge-in, rollback, backchannel decision log (JSON)
make trilingual  # seeded trilingual turns + reply-language decision log (yue / zh / en)
make plan      # print the flywheel stage graph + five mining signals
make smoke-deterministic  # no-download CPU smoke chain + eight-stage dashboard with annotation / feedback tabs
make smoke     # small-model tier: generate audio, run pipeline, render dashboard
make qa        # ruff check + format --check + mypy + pytest (CPU only, no network)
```

`make test`, `make qa` and `make smoke-deterministic` run on CPU. The test suite covers
the funnel, synthesis QC, flywheel, scenario simulator, smoke chain, dashboard telemetry,
and feedback collector. `make smoke` adds the small-model tier. Training, serving, and
corpus-scale audio runs use `hkvoiceagent/train/configs/`, `hkvoiceagent/telemetry/`,
and `deploy/` at production kickoff; CI runs no training or serving job.

The smoke runner writes `artifacts/smoke/dashboard.html` (eight-stage tabs with ANNOTATION,
FEEDBACK, PEOPLE, DOCS and TEST tabs, an account menu with demo sign-in, account switching
and role-based tab access, and actual local smoke telemetry from this run's artifacts); the FEEDBACK tab posts to the local feedback
collector
(`python -m hkvoiceagent.harness.user_feedback_collector serve`,
`http://127.0.0.1:8788/feedback`). Verified consenting submissions export as augmentation
candidates.

## Design docs

- `docs/engineering-challenges.md` - per-stage engineering difficulties and
  pain points, key design judgments, human/AI split, acceptance criteria
- `docs/data-spec.md` - audio funnel, license audit, closed flywheel, synthesis QC
- `docs/dataset-budget.md` - subset statistics estimates (hours, utterances, storage, per-sample sizes) and mixing ratios
- `docs/model-selection.md` - ASR tiers, TTS line, end-to-end speech dialogue (S2S), speculative-decoding drafts
- `docs/training-objectives.md` - SFT / rejection sampling / GRPO / DPO ladder, ablations
- `docs/reward-design.md` - gated partial credit, process rewards, anti-hacking
- `docs/inference-serving.md` - MLX edge + server tiers, streaming partial commit, unloading
- `docs/harness-sandbox.md` - scenario simulator (daily / office / cockpit families), tool sandbox, trajectory schema
- `docs/language-policy.md` - trilingual reply-language policy, Cantonese output convention, consistency metrics
- `docs/full-duplex.md` - orchestration-level full duplex: floor policy, barge-in rollback, duplex roadmap
- `docs/eval-metrics.md` - metric definitions, automated vs human rubric, contamination
- `docs/smoke-test.md` - local smoke chain: seeded corpus, two tiers, acceptance criteria
- `docs/safety-playbook.md` - red/blue pre-release gates, privacy defaults
- `docs/ops-runbook.md` - SLOs, canary/rollback, flywheel operations, bad-case mining and response ladder, feedback collection, pre-launch checklist
- `docs/distributed.md` - Ray / verl / vLLM topology and sizing (plan-only)

Every doc has a Chinese counterpart (`*.zh.md`).

## Consumers

None yet. The scenario simulator is the only workload driver; external consumers will be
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
- Qwen Team. "Qwen3-TTS." arXiv:2601.15621 (2026). QwenLM/Qwen3-TTS; smoke-tier
  synthesis and TTS A/B contestant.
- Boson AI. "Higgs Audio v3 TTS 4B." Hugging Face model card, 2026.
  https://huggingface.co/bosonai/higgs-audio-v3-tts-4b. Research/ablation TTS candidate
  under the Boson Higgs Audio v3 Research and Non-Commercial License; production TTS
  stays CosyVoice2 (`docs/model-selection.md`, `docs/inference-serving.md`).
- SGLang Omni Team. "Voxt: streaming partial-commit speech-to-text." GitHub repository
  sgl-project/sglang-omni, 2026. https://github.com/sgl-project/sglang-omni. Public
  prior art for streaming partial commit: post-stop wait 32.3s -> 2.6s on a 4m46s
  dictation (method in Voxt `docs/eval.md`), and DFlash / Distil-Whisper speculative
  drafts (`docs/inference-serving.md`).
- Défossez, A., et al. "Moshi: a speech-text foundation model for real-time dialogue."
  arXiv:2410.00037 (2024). Time-multiplexed full-duplex streams behind the Layer-2
  native duplex roadmap (`docs/full-duplex.md`).
- OpenAI. "Introducing GPT-Live-1.2." OpenAI announcement, 2026.
  https://openai.com/index/introducing-gpt-live-1-2/. Public product reference for
  native full-duplex voice: mid-sentence interruptions, backchannels and the
  `speech_eagerness` pacing knob our policy mirrors (`docs/full-duplex.md`).
- Lee, T., et al. "WenetSpeech-Yue: A Large-Scale Cantonese Speech Corpus."
  arXiv:2509.03959 (2025). Cantonese data lineage for the yue side
  (`docs/language-policy.md`).
- Fung, P., et al. "CantoMap: a Cantonese MapTask Corpus." LREC 2020.
  https://aclanthology.org/2020.lrec-1.355/. Hong Kong Cantonese-English
  code-switching in task dialogue behind the scenario families
  (`docs/language-policy.md`).
- Chu, K. K. W., et al. "An Investigation of Modeling Units for Mandarin-English
  Code-Switching Speech Recognition Using Transformer." arXiv:1811.00241 (2018).
  Per-segment code-switching labeling behind the reply-language policy
  (`docs/language-policy.md`).

## License

MIT - see [LICENSE](LICENSE). Referenced model weights keep their own licenses
(see `docs/model-selection.md`).
