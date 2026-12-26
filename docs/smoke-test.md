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
  ANNOTATION, FEEDBACK, PEOPLE, DOCS and TEST tabs as horizontal clickable tabs
  without stage numbers (one panel visible at a time), a globe icon language menu
  that selects English or 中文, and a person icon account button to the right of
  the globe whose menu carries sign in, switch account with a user list,
  and log out actions. The sign-in dialog
  lists three demo users: Chen Jie (admin), Lin Yu (annotator) and Wang Hao
  (Experiencer). Sessions, role overrides, per-user permissions, user status
  and language choice persist in browser `localStorage`; the static dashboard
  has no server database. The active tab is written to the URL hash and restored on reload;
  sticky tab navigation keeps the active tab in view and aligns the stage panel
  below the tab bar. Role
  defaults: admin lists every tab explicitly; researcher: data, model, training,
  inference, harness, eval, safety, test, docs; operator: inference, harness, eval,
  safety, ops, feedback, test, docs; reviewer: data, annotation, eval, docs;
  annotator: data, annotation, docs; Experiencer: feedback, docs. Personnel management renders one
  editable checkbox per permission per user; role defaults start checked and
  every checkbox can be toggled independently. Each user status is an
  Enabled / Disabled select option; there are no other status values.
  Signing out hides the tabs and shows a sign-in notice; an account whose
  permissions are all removed shows a no-access notice;
  keyboard tab navigation (ArrowLeft / ArrowRight / Home / End).
  The DATA tab carries the local corpus scale, profile histograms from
  manifest segments, a filterable sample browser (language, zone, noise,
  license) over the smoke manifest, the audio funnel, mixing table, manifest
  rows and smoke counters. The ANNOTATION tab carries the clip-level manifest
  queue awaiting review; no simulated annotator roster is rendered. The OPS tab
  carries local smoke timings, the verified feedback dashboard, configured
  scrape jobs and configured alerts, with report/config artifacts rendered
  inline. The PEOPLE tab (admin only) manages demo user roles with a user table
  (role selector, permissions, status) and a role permission matrix; no account
  switch or logout actions live in PEOPLE. Action buttons copy rerun commands,
  play reply audio, and show / hide trajectory JSON; artifact and config
  contents are rendered inline in their panels instead of external "open" links.
  The DOCS tab renders the project README and `docs/*.md` as grouped bilingual
  sub-documents under System Design and the eight lifecycle stages, with sidebar
  navigation, language-aware bodies and source links; no iframe is used. The
  TEST tab renders unit tests as a table with stage, description, test and
  result columns. Each test button is a single `Test` button that copies the
  command and creates a task named `yyyymmdd-hhmm-test`; each result cell is a
  `View` button that opens the matching lifecycle stage view. The initial smoke
  task uses the same timestamp format. The CLI prints its `file://` link to the
  terminal, clickable in modern terminals. The page is regenerated each run and
  git-ignored.
- `site/index.html` and `site/dashboard.html` are committed publishes of the same
  dashboard; `site/docs.html` preserves the previous project homepage as a
  standalone published page. Refresh them with `make site-dashboard` after
  dashboard, telemetry, or artifact changes.
- The FEEDBACK tab embeds a feedback form that posts to the local collector at
  `http://127.0.0.1:8788/feedback` (`docs/ops-runbook.md`), queues unsent
  submissions in `localStorage` (`hk-feedback-queue`) for retry, and can
  download the current queue as JSONL; the OPS tab renders the feedback
  dashboard with submission, verification and augmentation counts. The form
  never collects audio or credentials; it records category, severity, stage,
  scenario, language, summary, details, expected behavior and explicit
  augmentation consent.
- Alongside the page, `artifacts/smoke/scale-telemetry.json` is written as an
  actual local smoke telemetry snapshot (`meta.kind = actual_local_smoke_run`,
  schema version `1`). It is built from the run's `smoke-report.json`,
  `trajectory.json`, `manifest-smoke.jsonl`, `counters-smoke.json`, feedback
  artifacts and repository telemetry/training configs; no reference-scale or
  synthetic session sample is generated. The DATA tab renders local corpus
  scale, manifest profile histograms, the 9-row segment browser, audio funnel
  (green kept bars, red dropped bars with numeric counts), mixing table,
  manifest rows and smoke counters. The MODEL tab renders smoke adapters,
  profile/tier settings, training config files and inline config previews. The
  TRAINING tab reports the CPU mock step only. The INFERENCE tab renders timings,
  clip routing/replies and runtime guardrails. The HARNESS tab renders the task
  outcome, episode actions, language policy, tool feedback and inline trajectory
  JSON. The EVAL tab renders acceptance checks and stage metrics. The SAFETY tab
  renders license gates, policy boundaries and inline gate evidence; red-team is
  marked not run. The OPS tab renders timings, verified feedback, configured
  scrape jobs/alerts and inline report/config previews.
- Telemetry tables use a standardized keyed schema (`scale-telemetry.json`
  `meta.schema_version = "1"`): each table carries `columns` and `rows`, keys
  stay stable across runs while values vary, bilingual cells use `<key>_en` /
  `<key>_zh`, and the renderer enforces the same cell count per row.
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
- `hkvoiceagent/harness/dashboard_actuals.py` - actual local smoke telemetry from run artifacts and repository configs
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
  post-stop-wait percentiles. Those percentiles require the evaluation suites
  in `docs/eval-metrics.md` at corpus scale, not a smoke run.
