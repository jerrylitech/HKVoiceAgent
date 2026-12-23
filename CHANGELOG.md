# Changelog

English | [中文](CHANGELOG.zh.md)

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- Local smoke test plan (`docs/smoke-test.md`, `make smoke` /
  `make smoke-deterministic`): seeded 16 kHz trilingual corpus generator
  (`data/smoke/`), a two-tier smoke chain
  (`hkvoiceagent/harness/smoke_voice_pipeline.py`) ending in reply WAVs and a
  six-segment trajectory JSON, smoke profile config and deterministic-tier
  tests. Qwen3-TTS-12Hz joins `docs/model-selection.md` as the smoke synthesizer
  and a TTS A/B contestant.
- VAD / endpointing split recorded in `docs/model-selection.md`,
  `docs/data-spec.md` and `docs/eval-metrics.md`: silero (acoustic endpointing)
  stays the default; Qwen-Audio-Jev-Tiny (semantic endpointing) enters as the
  candidate VAD evaluator and A/B contestant, with boundary-F1, frame-accuracy
  and endpoint-latency metrics. Funnel resample stage now states the shared
  16 kHz input-rate policy.
- Full-duplex session manager (`hkvoiceagent/harness/full_duplex_session_manager.py`):
  floor policy over timestamped channel events, barge-in yield deadline,
  rollback of only the uncommitted speech tail, speech-eagerness-gated
  backchannels and chime-ins.
- Duplex interaction metrics (`hkvoiceagent/eval/duplex_interaction_metrics.py`):
  barge-in stop latency, interruption correctness, double-talk resolution,
  chime-in timing, backchannel coverage - and the duplex RL reward
  `0.5/0.3/0.2` over those rates.
- Seeded duplex scripts and duplex trajectories in the scenario simulator,
  `make duplex` replay target, and `docs/full-duplex.md` (+ Chinese) with the
  Layer-2 native duplex roadmap.
- Trilingual reply-language policy (`hkvoiceagent/harness/response_language_policy.py`):
  explicit override > dominant turn language > Hong Kong default (yue), with
  deterministic tie-breaks over the yue / zh / en inventory.
- Language-consistency metrics (`hkvoiceagent/eval/language_consistency_metrics.py`):
  response-language accuracy, code-switch preservation, language confusion
  rate - and the trilingual RL reward `0.5/0.3/0.2` over those rates.
- Seeded trilingual turns and reply-language decision logs in the scenario
  simulator (`make trilingual`), `docs/language-policy.md` (+ Chinese), and
  Cantonese / code-switching corpora entries in `hkvoiceagent/data/sources.yaml`
  (WenetSpeech-Yue, CantoMap, SEAME - license-gated like every source).
- `docs/engineering-challenges.md` (+ Chinese): per-stage engineering
  difficulties and pain points, key design judgments, human/AI split, expected
  outcomes with acceptance criteria, and related docs/code across the
  eight-stage lifecycle.

### Changed
- Project renamed to **HK Voice Agent** (repository `jerrylitech/HKVoiceAgent`,
  Python package `voiceagent` -> `hkvoiceagent`); positioned as a Voice Agent
  subproject (base class: Voice Agent, see the class card on the homepage).
- Repositioned from a cockpit voice agent to a multilingual (Hong Kong
  trilingual code-switching) voice agent: the cockpit is now one scenario
  family (daily / office / cockpit) of the scenario simulator
  (`hkvoiceagent/harness/scenario_simulator.py`, renamed from
  `cockpit_simulator.py`), and every doc, config and site page follows.
- Audio funnel langID now tags the trilingual inventory (yue / zh / en) with a
  Cantonese-marker heuristic fallback (`hkvoiceagent/data/audio_funnel.py`).
- Documentation restyled to plain engineer prose: metaphors ("legs" -> model
  families) and aphorisms removed; scenario-family order normalized to
  daily / office / cockpit everywhere. Site pages reorganized per stage into
  five parts (challenges and pain points, key design judgments, human / AI
  split, expected outcomes and acceptance criteria, docs and code); ASCII
  diagrams replaced with SVG on the site and mermaid in the docs.

## [0.1.0] - 2026-12-22

### Added
- Initial public plan-only release: eight-stage lifecycle contracts, scripts,
  configs, bilingual documentation, CPU-only CI (lint, format, types, tests).
- MIT license, contributing guide, security policy, issue/PR templates.

### Changed
- Restructured into a single top-level package (`hkvoiceagent/`) with
  descriptive module filenames; all imports, docs and site links updated.
