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
- Model tier: silero VAD (`snakers4/silero-vad`, acoustic endpointing,
  `docs/model-selection.md`) + a small ASR (`Systran/faster-whisper-tiny` on
  CPU; Qwen3-ASR 0.6B MLX is the planned on-device path) +
  Qwen3-TTS-12Hz-0.6B-CustomVoice (`Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice`; QwenLM/Qwen3-TTS,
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
- `artifacts/smoke/dashboard.html` is a temporary dashboard rendered from the
  run with the fixed title "HK Voice Agent Dashboard" and the eight-stage layout
  (data / model / training / inference / harness / eval / safety / ops) plus
  ANNOTATION, FEEDBACK, PEOPLE and SMOKE tabs as horizontal clickable tabs
  without stage numbers (one panel visible at a time), a globe icon language menu
  that selects English or 中文, and a person icon account button to the right of
  the globe whose menu carries sign in, switch account with a user list,
  log out, and reset demo roles and permissions actions. The sign-in dialog
  lists three demo users: Chen Jie (admin), Lin Yu (annotator) and Wang Hao
  (Experiencer). Sessions, role overrides, per-user permissions and language
  choice persist in browser `localStorage`; the static dashboard has no server
  database. The active tab is written to the URL hash and restored on reload;
  sticky tab navigation keeps the active tab in view and aligns the stage panel
  below the tab bar. Role
  defaults: admin lists every tab explicitly; researcher: data, model, training,
  inference, harness, eval, safety, smoke; operator: inference, harness, eval,
  safety, ops, feedback, smoke; reviewer: data, annotation, eval; annotator:
  data, annotation; Experiencer: feedback. Personnel management renders one
  editable checkbox per permission per user; role defaults start checked and
  every checkbox can be toggled independently.
  Signing out hides the tabs and shows a sign-in notice; an account whose
  permissions are all removed shows a no-access notice with a reset button;
  keyboard tab navigation (ArrowLeft / ArrowRight / Home / End).
  The DATA tab carries the dataset profile, filterable sample browser with
  reviewer filter, reviewer / review metadata and clickable row detail dialogs.
  The ANNOTATION tab carries the annotation platform where selecting an annotator
  or role shows annotation members and task completion. The OPS tab carries the
  feedback dashboard and operations metrics. The PEOPLE tab (admin only) manages
  demo user roles with a user table (role selector, permissions, status) and a
  role permission matrix; no account switch or logout actions live in PEOPLE. Action buttons copy rerun commands, play reply
  audio, open artifacts, and show / hide trajectory JSON. The SMOKE tab aggregates each stage's single-run smoke result and
  carries one run button per stage. The CLI prints its `file://` link to the
  terminal, clickable in modern terminals. The page is regenerated each run and
  git-ignored.
- `site/dashboard.html` is a committed demo snapshot of the same dashboard
  linked from the Dashboard tab on the project site; refresh it with
  `make site-dashboard` after dashboard or telemetry changes.
- The FEEDBACK tab embeds a feedback form that posts to the local collector at
  `http://127.0.0.1:8788/feedback` (`docs/ops-runbook.md`), queues unsent
  submissions in `localStorage` (`hk-feedback-queue`) for retry, and can
  download the current queue as JSONL; the OPS tab renders the feedback
  dashboard with submission, verification and augmentation counts. The form
  never collects audio or credentials; it records category, severity, stage,
  scenario, language, summary, details, expected behavior and explicit
  augmentation consent.
- Alongside the page, `artifacts/smoke/scale-telemetry.json` is written as a
  deterministic reference-scale snapshot (seed `20261224`, 40,000 sampled
  sessions, 24 h window) grounded in `data/dataset-budget.yaml` and the docs.
  Each tab renders its reference metrics, and the SMOKE tab renders the local
  run evidence separately:
  data corpus/multi-distribution profile/filterable sample browser with
  reviewer filter/funnel/mixing (duration, language, scenario type, difficulty,
  license; clickable sample metadata dialogs; funnel stages render green kept
  bars and red dropped bars, each followed by its numeric count, with kept
  counts decreasing layer by layer), annotation platform, model
  management table (one row per checkpoint: status, base / license, intended
  use, training, eval evidence, limitations, safety gates, artifact, owner /
  status) and serving tiers, training TensorBoard scalar cards (loss,
  learning rate, grad norm, tokens/s, MFU, GPU utilization/memory, reward, KL,
  clip ratio, pass rate) with sparklines and checkpoints, inference
  p50/p95/p99/max latency tables (TTFT, post-stop wait, ASR RTF, TTS first
  audio, barge-in stop, end-to-end), histograms and 24 h series, harness
  orchestration/duplex metrics/tools (tool metrics and tool-call
  contract)/memory (static memory specs and checklists plus dynamic memory
  stores)/MCP/Skill, eval quality tables and checkpoint
  trends, automated failure analysis (preflight flags, fault split, failure
  modes, evidence receipts, repair routes) and failure detector quality,
  safety gates and red-team suites, and ops SLIs/SLOs, alerts with owners,
  per-scenario / per-zone / per-language tails, bad-case kanban, service
  health, resources, 24 h charts, retention and rollback.
- Telemetry tables use a standardized keyed schema (`scale-telemetry.json`
  `meta.schema_version = "1"`): each table carries `columns` and `rows`, keys
  stay stable across runs while values vary, bilingual cells use `<key>_en` /
  `<key>_zh`, and the renderer enforces the same cell count per row. Table
  content is aligned with `docs/engineering-challenges.md` per stage: nine
  funnel stages and synthesis gates, tokenizer / teacher / tier evidence and
  speculative invariant, reward diagnostics and anti-hacking, streaming /
  acceleration / tier guardrails, deterministic scenario and duplex contracts,
  static memory knowledge base and dynamic memory/MCP/skill registry/tool
  contract layers, automated failure analysis and detector quality, MER basis and human disagreement gate, audio egress default and accepted
  attack regression episodes, per-slice tails, user feedback counts with
  verification status, five mining signals and one full loop trace.
- `make smoke` completes within the profile budget (`data/smoke/smoke_profile.yaml`,
  15 min first run including weight download, 5 min cached) and produces reply
  WAVs through Qwen3-TTS.
- Model-tier acceptance is wiring-level: ASR ran, the funnel VAD stage ran on
  every clip, the reply-language policy decided every turn, the trajectory and
  reply WAVs were written.
- Stage times in `smoke-report.json` are wall-clock magnitudes. The p50 / p95
  latency picture comes from `docs/eval-metrics.md` suites, never from smoke.

## Docs and code

- `data/smoke/generate_smoke_audio.py` - seed corpus generator
- `data/smoke/smoke_profile.yaml` - smoke profile
- `hkvoiceagent/harness/smoke_voice_pipeline.py` - chain runner
- `hkvoiceagent/harness/smoke_dashboard.py` - HTML dashboard renderer
- `hkvoiceagent/harness/dashboard_visual_components.py` - shared bilingual dashboard components
- `hkvoiceagent/harness/dashboard_telemetry.py` - deterministic reference-scale telemetry
- `hkvoiceagent/harness/user_feedback_collector.py` - local feedback HTTP collector, verification CLI and augmentation export
- `tests/test_smoke_voice_pipeline.py` - deterministic-tier acceptance tests
- `docs/model-selection.md` (VAD / TTS choices), `docs/eval-metrics.md`
  (what smoke does not measure), `docs/data-spec.md` (input rate, manifest schema),
  `docs/harness-sandbox.md` (memory, MCP, skills and tool sandbox)

## Known gaps

- The model tier (silero + ASR + Qwen3-TTS) has a first measured local run
  (37 s wall with cached weights on Apple Silicon CPU); CI still skips it
  (lazy imports).
- The synthetic seed clips are harmonic tones, not speech: silero VAD only
  finds sub-second regions (dropped by the funnel's 2 s minimum) and
  faster-whisper transcribes nothing usable. The deterministic tier keeps all
  three clips; the model tier exercises the adapters but does not assert
  funnel retention or language mirroring on tone input.
- Qwen3-TTS has no documented yue support among its 10 languages and dialect
  voice profiles: yue replies synthesize with Auto language selection and are
  checked for wiring only. Cantonese synthesis quality stays on the CosyVoice2
  line (`docs/model-selection.md`).
- Smoke records wall-clock stage times; it does not itself measure RTF or
  post-stop-wait percentiles. Those percentiles come from the deterministic
  reference-scale snapshot, which is planning evidence, not a production run.
