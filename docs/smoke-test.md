# Smoke test

> 中文版: [smoke-test.zh.md](smoke-test.zh.md)

Local smoke runs small data and small models through the whole voice pipeline to
validate wiring and latency magnitude. It does not validate quality gates: WER /
CER, dialect slices and anti-hacking need corpus scale and GPU
(`docs/eval-metrics.md`). Two commands: `make smoke` (small-model tier) and
`make smoke-deterministic` (no downloads, CI-safe).

## Challenges and pain points

- Local runs cannot produce quality numbers. A smoke run that "looks good" is
  not WER evidence, and a smoke run that sounds bad is not a WER regression.
- The chain crosses three dependency tiers: funnel and policy are pure CPU,
  VAD and ASR are small models, TTS is a 0.6B model. A missing import must fail
  loudly, never silently degrade to a stub.
- Cantonese is the product core, and small TTS models carry no documented yue
  profile. Smoke cannot judge Cantonese naturalness.
- The first model-tier run downloads weights; the time budget must be explicit.

## Key design judgments

- One chain shape, two tiers. The stage order is always seed audio -> funnel ->
  ASR -> reply-language policy -> TTS -> trajectory JSON, and both tiers plug
  into the same interfaces (the funnel's `vad` callable, the six-segment
  trajectory schema).
- Deterministic tier: energy VAD + manifest transcripts + tone-stub TTS. Seeded
  RNG makes the seed WAVs byte-identical across runs; no network, pure CPU.
- Model tier: silero VAD (acoustic endpointing, `docs/model-selection.md`) +
  a small ASR (faster-whisper tiny on CPU; Qwen3-ASR 0.6B MLX is the planned
  on-device path) + Qwen3-TTS-12Hz-0.6B-CustomVoice (QwenLM/Qwen3-TTS,
  arXiv:2601.15621, 2026, Apache-2.0). TTS output is mandatory: the reply WAV is
  part of the acceptance.
- Seed corpus: three synthesized clips of ~10 s, one per trilingual core
  language (yue / zh / en), 16 kHz mono, the single input rate shared by
  training and inference (`docs/data-spec.md`). Synthesized tones, CC0;
  generated on demand by `data/smoke/generate_smoke_audio.py` and not committed.
- Acceptance is wiring-level: the chain completes, the trajectory schema is
  valid, reply audio exists, per-stage wall times are recorded. Quality
  thresholds never gate a smoke run.

## Human / AI split

- Human: run `make smoke`, listen to the reply WAVs for basic intelligibility,
  check `smoke-report.json` stage times against the profile budget, and decide
  whether the model tier is worth feeding into the real eval suites.
- AI: maintain the seed generator and the smoke profile, write the acceptance
  assertions, and keep the model adapters aligned with public specs.

## Expected outcomes and acceptance criteria

- `make smoke-deterministic` exits 0 with no network access. The test suite
  (`tests/test_smoke_voice_pipeline.py`) asserts the same acceptance set on
  every `make qa`.
- The funnel keeps all three seeded clips, and the reply-language decision
  mirrors each clip's seed language (yue / zh / en).
- `artifacts/smoke/` contains the funnel release (`manifest-smoke.jsonl`,
  `counters-smoke.json`), the six-segment `trajectory.json`, one `reply-*.wav`
  per clip, and `smoke-report.json` with per-stage timings.
- `make smoke` completes within the profile budget (`data/smoke/smoke_profile.yaml`,
  15 min first run including weight download, 5 min cached) and produces reply
  WAVs through Qwen3-TTS.
- Stage times in `smoke-report.json` are wall-clock magnitudes. The p50 / p95
  latency picture comes from `docs/eval-metrics.md` suites, never from smoke.

## Docs and code

- `data/smoke/generate_smoke_audio.py` - seed corpus generator
- `data/smoke/smoke_profile.yaml` - smoke profile
- `hkvoiceagent/harness/smoke_voice_pipeline.py` - chain runner
- `tests/test_smoke_voice_pipeline.py` - deterministic-tier acceptance tests
- `docs/model-selection.md` (VAD / TTS choices), `docs/eval-metrics.md`
  (what smoke does not measure), `docs/data-spec.md` (input rate, manifest schema)

## Known gaps

- The model tier (silero + ASR + Qwen3-TTS) is planned until the first measured
  run; its adapters are lazy imports and unexercised by CI.
- Qwen3-TTS has no documented yue support among its 10 languages and dialect
  voice profiles: yue replies synthesize with Auto language selection and are
  checked for wiring only. Cantonese synthesis quality stays on the CosyVoice2
  line (`docs/model-selection.md`).
- Smoke records wall-clock stage times; it does not compute RTF or the
  post-stop-wait percentiles.
