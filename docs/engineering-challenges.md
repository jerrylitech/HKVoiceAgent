# Engineering challenges by lifecycle stage

> 中文版: [engineering-challenges.zh.md](engineering-challenges.zh.md)

The product behind this repository is a Hong Kong edition of the everyday
consumer voice assistant — think of it as "Doubao for Hong Kong": Cantonese
(yue), Mandarin (zh) and English (en) mixed inside one conversation, answered in
the language the user expects, fast, interruptible and private by default.
Cockpit / office / daily are scenario families under that one product.

This doc records, for each lifecycle stage (data -> model -> training ->
inference -> harness -> eval -> safety -> ops), five things: the engineering
difficulties and pain points, the key design judgments we made against them,
how work splits between humans and AI, the expected outcome with acceptance
criteria, and where each item lives in the repo. Thresholds stated here are
contracts the first runs must report against, not results already achieved.

## 01 / DATA - gated audio data flywheel

### Challenges and pain points

- **HK trilingual data scarcity.** Public Cantonese speech is scarce
  (WenetSpeech-Yue is the largest public yue corpus; CantoMap is hours-scale
  task dialogue; SEAME is Mandarin-English code-switching, not yue), and almost
  no public corpus contains genuine yue/zh/en mixing inside a single turn — the
  product's core phenomenon must be constructed, not merely collected.
- **License terms decide what ships.** The useful corpora are exactly the license-gated ones
  (ELRA / LDC / mixed CC terms). Raw audio cannot be redistributed and some
  sources may never enter a release. Getting this wrong is a legal risk.
- **yue needs explicit tooling support.** langID models routinely fold
  Cantonese into zh; forced alignment and text normalization must handle
  traditional-character Cantonese written vernacular (繁体白话文) plus Latin
  words inside one utterance; a cut at the wrong code-switch boundary corrupts
  both word timestamps and language labels.
- **Funnel attrition accounting.** Every stage drops files (corrupt, music-only,
  unaligned, duplicate, low SNR); without kept/dropped/hours counters per
  stage, published numbers cannot be recomputed and per-stage regressions go
  unnoticed.
- **The long tail has to be manufactured.** Scenario noise, barge-in, multi-zone
  capture, accents, multi-turn anaphora, ambiguous commands and trilingual mixing
  are near-unobtainable as recordings at scale. Synthesis is the only way to
  produce them, and uncontrolled synthesis poisons the pool (distortion,
  distribution drift, answer leakage into eval).
- **Measuring data value before training.** Diversity, accuracy, difficulty
  distribution and task coverage must be measured before use; SFT and RL want
  different slices of the same release.

### Key design judgments

- **License gate first, hours second.** `hkvoiceagent/data/sources.yaml` records
  license, status and use per source; `license_status: pending` never enters a
  release; releases ship manifests and derived features, never raw audio.
- **Segment-level langID over the trilingual inventory** (yue / zh / en), with
  a Cantonese marker heuristic (嘅咗唔喺冇佢嘢嚟咁咩啱嘅) as a CPU-testable
  fallback; mixed segments go to the code-switch pool instead of being forced
  monolingual.
- **One funnel, nine explicit stages** (decode -> resample -> VAD -> segment ->
  align -> langID -> dedup -> SNR -> release) with counters at each; segments
  without confident word timestamps are quarantined, never silently kept.
- **Synthesis behind three prevention gates**: anti-distortion (edit similarity
  vs reference >= 0.85), anti-distribution-shift (KL of length and langID
  histograms vs release <= 0.15 each), anti-answer-contamination (8-gram
  overlap with the eval pool <= 0.2). Augmented clips keep the reference
  transcript or a gated paraphrase — never free-form rewrites.
- **SFT / RL views are generated from the release, never hand-edited.** SFT
  takes human-reviewed demonstrations with correct reply language; RL takes
  failure-diverse pools fed by the five mining signals (failed, complex,
  low-confidence, corrected, implicit-negative).

### Human / AI split

- **Human owns** which corpora get in and under what terms (license decisions),
  human-reviewed acceptance (engineer review), and the scenario long-tail list.
- **Automation owns** funnel stages, dedup and QC arithmetic, langID tagging
  and counters. AI (teacher models) proposes annotations; deterministic
  filters decide.

### Expected outcomes and acceptance criteria

- Every admitted source has a license record; zero `pending` sources in any
  release; raw audio never redistributed.
- langID covers yue / zh / en + code_switch deterministically on CPU tests; a
  yue slice never hides inside a blended Chinese average.
- Published funnel numbers recomputable from stage counters.
- Synthetic batches pass all three prevention gates before mixing; contamination
  <= 0.2 against the eval pool.

### Related docs and code

`docs/data-spec.md`, `docs/language-policy.md`, `docs/safety-playbook.md`;
`hkvoiceagent/data/sources.yaml`, `hkvoiceagent/data/audio_funnel.py`,
`hkvoiceagent/data/synthetic_audio_quality_checks.py`,
`hkvoiceagent/data/online_log_feedback_loop.py`.

## 02 / MODEL - Cantonese support at every tier

### Challenges and pain points

- **Base selection is an evidence task.** Many strong public ASR / TTS models
  quietly support zh / en and treat yue as optional or absent. Claims must be
  checked at the tokenizer / model-card level before committing a line (we
  verified CosyVoice2 carries native `yue` and `zh/en` code-switch tokens
  before adopting it).
- **Edge/server contradiction.** The product wants on-device privacy and low
  latency (Apple silicon, memory budget) while the accuracy tier wants
  1.7B-class weights; a two-tier router is required and its thresholds are
  easy to set by feel and wrong by usage.
- **Teacher asymmetry.** Whisper-large-v3 is a strong teacher for
  distillation-style training but its Cantonese / accent behavior is uneven;
  distillation must not inherit the teacher's weak slice.
- **TTS voice consent.** Zero-shot voice cloning is a consent-infrastructure
  problem before it is a capability problem; code-switch TTS must switch
  prosody at language boundaries without sounding like two engines glued
  together.
- **S2S vs cascade is a product decision.** An end-to-end speech model is
  simpler at demo time but weaker at tool reasoning; replacing the cascade
  must be gated on measurements, not taste.

### Key design judgments

- **Public open weights only**, pinned by SHA-256, per-model licenses recorded;
  Higgs Audio v3 is research-only (non-commercial license) — production TTS
  stays CosyVoice2.
- **ASR tiers**: Qwen3-ASR 1.7B (8-bit) accuracy tier / 0.6B (4-bit MLX) edge
  tier; SenseVoice Small carries native yue at the edge; MOSS-Transcribe-
  Diarize for diarization <= 8 speakers; Whisper-large-v3 is a teacher, never
  shipped.
- **S2S (Qwen2.5-Omni) supplements the cascade**: it may replace
  the cascade only if it beats it on task success and barge-in recovery inside
  the latency budget.
- **Speculative drafts must not change outputs**: drafts (DFlash /
  Distil-Whisper style) are acceptable only with identical outputs with and
  without speculation.

### Human / AI split

- **Human owns** base + license decisions, memory and latency budgets, the
  tier split and router thresholds.
- **AI owns** transcribing, planning and speaking; draft models speculate,
  the target model verifies.

### Expected outcomes and acceptance criteria

- Per-tier, per-language CER budget recorded; the 4-bit edge tier must not
  regress yue CER against the recorded baseline.
- yue supported at every tier — no tier may drop Cantonese to save memory.
- Identical outputs with and without speculative drafts.
- Every model carries name, revision, license and SHA-256 in the configs.

### Related docs and code

`docs/model-selection.md`, `docs/inference-serving.md`,
`hkvoiceagent/train/configs/`.

## 03 / TRAINING - rewards and anti-hacking

### Challenges and pain points

- **Reward hacking is the default failure of voice-agent RL.** An agent that
  answers everything in one language farms language-consistency terms; an
  agent can learn to claim "task complete"; loudness games fool MOS-style
  labelers. Every reward needs an anti-hacking probe or it will be hacked.
- **Credit assignment across six-segment trajectories.** A failed task may come
  from ASR, planning, tool choice, tool parameters, execution judgment or the
  reply language; outcome-only reward spreads credit too thin and never says
  which segment failed.
- **Different stages need different data.** SFT wants human-reviewed, diverse, correctly
  labeled demonstrations; RL wants failure-diverse hard and boundary cases;
  on-policy distillation wants teacher outputs at scale; preference tuning
  wants pairs whose difference is exactly the property you care about
  (prosody, code-switch naturalness). A pool that satisfies one starves
  another.
- **Trilingual reward subtleties.** Reply-language correctness is a policy
  question (explicit override > dominant turn language > HK default yue,
  tie-break yue > zh > en); the reward must read the decision log, never model
  self-report, and vacuous cases must not inflate scores (a monolingual turn
  has no code-switching to "preserve").
- **Learned reward models drift.** A learned RM for task success gets gamed;
  rule-gated arithmetic is auditable but harder to design than plugging in an
  RM.

### Key design judgments

- **A ladder, not one recipe**: SFT + rejection sampling -> ASR GRPO
  `R = gate(langID) · (1 − CER)` -> TTS SFT + DPO (UTMOS / NISQA as offline
  labelers only, never an online reward) -> agent GRPO with trajectory-level
  and process rewards.
- **Trilingual reward** `R = 0.5·accuracy + 0.3·preservation + 0.2·(1−confusion)`,
  rubric-bounded so farming the confusion term is a regression, and confusion
  is never invented on monolingual turns. Four reward families in total (ASR,
  voice-agent, duplex, trilingual), all pinned in code with unit tests.
- **GRPO over PPO as default**: group-relative advantage needs no learned
  value model and fits verifiable reward arithmetic; PPO stays as an ablation
  switch. Gated rule rewards stand in for a learned reward model by design.
- **Anti-hacking probes on every reward curve**; promotion only on gated
  suites against a recorded baseline; ablations hold data, harness and eval
  gate constant.

### Human / AI split

- **Human owns** baseline sign-off, reward weights and gates, human-reviewed tier review,
  engineer corrections, and acceptance of each mined issue.
- **AI owns** training runs, bad-case clustering, paraphrase candidates;
  deterministic gates decide promotion.

### Expected outcomes and acceptance criteria

- Reward arithmetic unit-tested on CPU, including anti-hacking probes and
  vacuous-case behavior.
- No promotion without passing gated suites vs the recorded baseline; the
  ablation matrix is defined before the first run.
- SFT / RL pools traceable to release versions; no hand-edited views.

### Related docs and code

`docs/training-objectives.md`, `docs/reward-design.md`,
`hkvoiceagent/train/reward.py`, `hkvoiceagent/train/configs/`.

## 04 / INFERENCE - tails, streaming and acceleration

### Challenges and pain points

- **The tail is the product.** A 30-second stall once per hundred turns
  destroys trust while the average looks fine; post-stop wait (end of user
  speech -> committed final text / response start) is what users feel and most
  pipelines never measure.
- **Full-duplex streaming.** Both channels stay open: the system must yield to
  barge-in within a deadline, roll back only the uncommitted speech tail, and
  hold the first-audio latency budget; naive pipelines freeze or double-talk.
- **On-device constraints.** MLX on Apple silicon with a memory budget forces
  unload-after-idle; tunnel and multi-zone audio degrade routing; every tier
  must behave under degraded conditions.
- **Acceleration must not change outputs.** Quantization, distillation and
  speculative decoding are acceptable only if outputs do not change (or
  change within an agreed, measured bound).

### Key design judgments

- **Local-first privacy as architecture**: no audio leaves the device by
  default; the LLM stage receives text only; secrets in Keychain-style
  storage; no analytics.
- **Streaming partial commit** (Voxt-style public prior art: post-stop wait
  32.3s -> 2.6s on a 4m46s dictation): commit stable prefixes early, roll back
  the uncommitted tail on barge-in, and treat post-stop wait as a first-class
  metric with p95 alerting.
- **Tiers**: SGLang-Omni MLX on the edge (0.6B 4-bit) vs vLLM /
  faster-whisper server (1.7B 8-bit); router thresholds are recorded plan
  values, not feel.
- **Never trade correctness for latency**: identical outputs with/without
  speculation; the quantized tier holds the dialect CER budget.

### Human / AI split

- **Human owns** the tier split, SLOs, memory budget and the pinned model
  manifest. **AI owns** transcribing, planning and speaking; drafts speculate,
  the target verifies.

### Expected outcomes and acceptance criteria

- post-stop wait p95 recorded per tier; first-audio latency budget recorded
  per scenario family; RTF < 1 on the edge tier.
- Identical outputs under speculation; quantized tier within CER budget.
- Every tier rollable back with one documented step.

### Related docs and code

`docs/inference-serving.md`, `docs/distributed.md`,
`hkvoiceagent/eval/speech_metrics.py`.

## 05 / HARNESS - deterministic scenario simulation

### Challenges and pain points

- **Reproducibility vs realism.** Noise, barge-in, multi-zone gains, accents,
  anaphora, ambiguous commands — if episodes are not seeded and reproducible,
  every regression argument ends in "works on my audio". Live recordings must
  never be replayed as eval (contamination + privacy); History-Retry-from-
  recordings is a trap.
- **Genuine trilingual turns.** Mixing yue/zh/en inside one turn — not three
  monolingual turns in a trenchcoat — with correct reply-language labels, plus
  seeded faults (missing override, wrong reply language, mixed-plan collapse)
  so the policy's failure modes are exercised in training.
- **Duplex event discipline.** Floor decisions, overlap windows, backchannel
  vs chime-in timing, eagerness gating: an ungated chatty assistant is as
  broken as a mute one, and the decision log must be complete enough to score
  interruption correctness afterwards.
- **One contract for sim and online.** The six-segment trajectory (task,
  context, actions, feedback, corrections, outcome) must carry both simulator
  episodes and restored online logs, or offline and online analyses diverge.
- **Tool safety under pressure.** The agent must call tools aggressively in
  scenarios without ever getting free-form shell; the sandbox needs a closed
  action set with deterministic gates, not an LLM's promise to behave.
- **State outlives a turn.** Language preferences, consent flags, barge-in
  traces and tool errors must persist across turns without turning the LLM
  into an audio or PII store; memory needs explicit layers and write gates.

### Key design judgments

- **Determinism over lucky realism**: seeded episodes with distinct RNG
  streams per concern (scenario / duplex / trilingual); same seed -> same
  episode. Realism comes from scenario families (daily / office / cockpit)
  with per-family zones and task pools, not from randomness.
- **Six-segment trajectory schema as the single contract**
  (`hkvoiceagent/harness/trajectory_schema.py`), with `LanguageDecision` rows
  feeding language metrics directly.
- **Reply-language policy is explicit**: override > dominant turn language >
  HK default (yue); tie-break yue > zh > en; yue output follows the
  traditional-character written-vernacular convention.
- **Closed tool set** (climate, navigation, media, calendar, email, translate,
  payment, recommend) — no free-form shell in any scenario; hotword biasing
  and diarization <= 8 speakers are ordinary features.
- **Memory / MCP / skills are separate systems**
  (`docs/harness-sandbox.md`): five memory stores with explicit consent and
  privacy boundaries, an MCP gateway with scoped local stdio servers and the
  internal HTTP trace store, and a versioned internal skill registry with a
  trigger and acceptance contract per skill.
- **Seeded fault injection** in the trilingual sims (30% override / 15% wrong
  reply / 20% mixed-plan collapse) keeps failure modes present in every run.
  In the cockpit family the assistant is the orchestrator (master-agent role)
  dispatching vehicle-control / navigation / entertainment / service tools
  with multi-task orchestration under safety bounds.

### Human / AI split

- **Human owns** which scenarios matter, the episode library, schema changes
  and sandbox isolation. **AI owns** planning, tool selection and recovery;
  its trajectories become human-reviewed only after engineer review.

### Expected outcomes and acceptance criteria

- Same seed -> byte-identical episode; active-zone gain 1.0 in multi-zone sims;
  barge-ins land inside episodes as scored events.
- Four `LanguageDecision` rows per trilingual trajectory feed the metrics
  without reserialization.
- Tool calls always inside the closed set; every episode serializes to the six
  segments.

### Related docs and code

`docs/harness-sandbox.md`, `docs/full-duplex.md`, `docs/language-policy.md`;
`hkvoiceagent/harness/scenario_simulator.py`,
`hkvoiceagent/harness/full_duplex_session_manager.py`,
`hkvoiceagent/harness/response_language_policy.py`,
`hkvoiceagent/harness/trajectory_schema.py`.

## 06 / EVAL - metrics and anti-hacking

### Challenges and pain points

- **Code-switching metrics are ill-defined.** A yue/zh/en turn mixes Han
  characters and Latin words; WER/CER across scripts is a judgment call. MER
  (mixed-unit counting: CJK per char, Latin per word) is the designated metric
  for the code-switch slice, itself a documented approximation; the official
  SEAME scorer is the leaderboard authority and we do not have it.
- **Blended averages hide yue regressions.** A system can improve zh, lose yue
  and look flat; per-slice reporting is mandatory or Cantonese dies quietly.
- **Metrics get farmed.** Language-consistency rewards invite "answer
  everything in one language"; duplex metrics invite dead silence (never
  interrupted -> 100% recovery). Gates must be rubric-bounded and paired with
  monitored, not optimized, terms.
- **Human vs automated judgement.** Naturalness, interaction experience and
  "was the interruption appropriate" need a listening rubric; disagreement
  between human raters and automated gates must block promotion, not average
  out.
- **Contamination.** Eval text drifting into training (through synthesis
  paraphrase or flywheel mining) invalidates every number; the 8-gram gate is
  cheap insurance that someone must run before training, not after.

### Key design judgments

- **Metric arithmetic pinned in pure Python, unit-tested on CPU**:
  `speech_metrics` (CER/WER, MER for code-switch slices, post-stop wait),
  `duplex_interaction_metrics` (barge-in stop latency p50/p95/max, interruption
  correctness, double-talk resolution, chime-in timing, backchannel coverage),
  `language_consistency_metrics` (response-language accuracy, code-switch
  preservation, language-confusion rate).
- **Release gates on accuracy + confusion**; preservation monitored per
  scenario family; every rubric metric is explicitly "bigger is not always
  better".
- **Human rubric in the loop**: 5% audit sample on DPO pairs + a 200-episode
  rubric suite before any release; disagreement blocks promotion.
- **Contamination gate runs pre-training**; per-language slices appear in
  every report; baselines are recorded files (plan artifacts until the first
  production run).

### Human / AI split

- **Human owns** the listening rubric, baseline sign-off and promote/rollback
  decisions. **AI owns** producing outputs and offline MOS/NISQA evidence —
  never its own grade.

### Expected outcomes and acceptance criteria

- One gated report per area (ASR / TTS / duplex / trilingual / task) against the
  recorded baseline.
- Every metric reproducible on any CPU from decision logs — no model
  self-report anywhere in the arithmetic.
- Contamination gate enforced before training; the yue slice always separate.

### Related docs and code

`docs/eval-metrics.md`; `hkvoiceagent/eval/speech_metrics.py`,
`hkvoiceagent/eval/duplex_interaction_metrics.py`,
`hkvoiceagent/eval/language_consistency_metrics.py`.

## 07 / SAFETY - the voice attack surface

### Challenges and pain points

- **Real misuse classes, not checkboxes**: voice-clone consent, deepfake
  misuse, audio prompt injection (noise-carried or ultrasonic instructions),
  PII riding in through online logs into the flywheel, watermark stripping.
- **Privacy defaults die by feature pressure.** "Send audio to the cloud for
  better accuracy" is the natural product move and each such cut kills the
  local-first architecture.
- **Trilingual safety specifics.** yue toxic/PII detection has far fewer
  resources than zh/en; reply-language and register fit is itself a safety
  property (sensitive content in the wrong language is a harm); code-switching
  can smuggle content past monolingual filters.
- **The flywheel is a PII highway.** Trajectory restoration of online logs is
  exactly where user speech enters training; desensitization must happen
  before any log enters, with tiered access after.

### Key design judgments

- **Safety gates precede Ops**: the red/blue playbook is a release gate;
  canary and rollback live downstream.
- **Local-first privacy enforced in architecture**: no audio leaves
  the device by default; the LLM stage sees text only; Keychain-style secrets;
  no analytics.
- **PII desensitization before flywheel ingestion**; every accepted attack
  becomes a regression episode in the harness so it can never return silently.
- **Reply-language and register checks sit in the same gates as toxicity**;
  audio-injection probes are part of the red/blue suite.

### Human / AI split

- **Human owns** consent policy, release veto, PII review and the playbook
  itself. Red-team **automation generates attacks**; deterministic filters
  decide pass/fail — never the model judging itself.

### Expected outcomes and acceptance criteria

- Playbook passes pre-release; every accepted attack exists as a regression
  episode.
- Zero audio egress by default (verified by configuration, not by claim); PII
  desensitization runs before flywheel ingestion with counters.

### Related docs and code

`docs/safety-playbook.md`; `hkvoiceagent/data/online_log_feedback_loop.py`,
`hkvoiceagent/data/synthetic_audio_quality_checks.py`.

## 08 / OPS - tails, canaries and flywheel ops

### Challenges and pain points

- **Tails again.** Latency SLOs must be p95/p99 per scenario family — a tunnel
  and a quiet office are different products; per-zone blind spots hide
  failures in room averages.
- **Canary without drama.** Voice regressions are subjective until they are
  not; error budgets and one-step rollback are the only way to ship a model
  that speaks three languages.
- **The flywheel is an operations loop.** Online logs -> restore
  -> attribute -> tier -> train -> eval -> canary needs human acceptance at the
  tiering step or noise compounds; the five mining signals (failed, complex,
  low-confidence, corrected, implicit-negative) need a bad-case kanban someone
  actually works.
- **Multilingual ops.** yue regressions are invisible in blended dashboards;
  SLO slices must include language.

### Key design judgments

- **Alert on tails and per-language slices, not on means.** OpenTelemetry +
  Prometheus + Grafana with post-stop wait, RTF, barge-in recovery and
  language-confusion rate as first-class series.
- **Canary + error budget + previous model always loadable**; big-bang
  releases forbidden.
- **Bad-case kanban with five mining signals**; human-reviewed tier needs engineer
  sign-off per issue; the loop is documented end to end (trace -> rule ->
  episode -> release).

### Human / AI split

- **Human owns** on-call, SLO definitions, issue acceptance and
  promote/rollback. **Automation owns** clustering, routing and counters.

### Expected outcomes and acceptance criteria

- Live dashboards per tier and per language; alerts route to owners; one-step
  rollback exercised; one full loop trace (mined bad case -> release)
  documented.

### Related docs and code

`docs/ops-runbook.md`; `hkvoiceagent/telemetry/`, `deploy/`.

## Known gaps

- The funnel is specified, not yet executed at corpus scale; every threshold
  above (CER budgets, router tiers, KL bounds) is a contract the first runs
  must report against and calibrate.
- The official SEAME scorer is missing; our MER numbers are the designated
  code-switch metric for internal comparisons, and leaderboard claims wait
  for the official scorer.
- The S2S gate is unproven; baseline files are plan artifacts until the first
  production run; no production vehicle or fleet exists to validate against
  yet.
- There is no knowledge-RAG module yet. Hotword biasing is the nearest
  retrieval-style conditioning; driving / VLA handoff stays out of scope.
