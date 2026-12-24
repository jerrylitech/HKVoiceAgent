# Harness and sandbox

> 中文版: [harness-sandbox.zh.md](harness-sandbox.zh.md)

The harness makes voice-agent behavior reproducible: a seeded scenario
simulator, a tool-calling sandbox, and one trajectory schema shared by
online logs, RL rollouts and eval.

## Scenario simulator (`hkvoiceagent/harness/scenario_simulator.py`)

Pure python, no audio: it emits event scripts that an audio renderer (plan
step) later turns into waveforms.

- **Scenario families**: daily / office / cockpit - each family carries its
  own mic zones and a trilingual task pool, so the cockpit is one family
  among many rather than the product's scope.
- **Noise profiles**: idle / city / highway / rain / windows_open, each with
  an SNR range; the episode draws one SNR value.
- **Multi-zone mic arrays**: per-family zones (e.g. driver /
  front_passenger / rear_left / rear_right for cockpit); the active zone has
  gain 1.0, others 0.1-0.4 leakage.
- **Barge-in events**: seeded timestamps inside the episode, from a
  non-active zone, 0.5-2.5 s each - the interruption the agent must recover
  from.
- **Trilingual turns**: `generate_trilingual_turns` emits Hong Kong trilingual
  user turns (yue / zh / en segments, mixed inside one turn) and
  `simulate_trilingual_trajectory` runs the response-language policy over
  them, recording the reply-language decision log
  (docs/language-policy.md).
- **Seeded RNG**: same seed -> identical script, so every regression is
  replayable bit-for-bit at the script level.

## Tool / function-calling sandbox

`deploy/sandbox/compose.yml` plans a replica pool exposing a tool-call /
return API over seeded fake state (vehicle, office and daily domains):
climate, navigation, media, calendar, email, translate, payment, recommend.
Calls are deterministic given the episode seed; timeouts and
error injections are scriptable so error-recovery steps get real training
signal. Replicas scale independently of GPUs.

## Memory

### Dynamic memory

Dynamic memory is separated into five stores with explicit privacy boundaries:

| store | scope | contents | write / read rule |
| --- | --- | --- | --- |
| Working session memory | per session | turns, active task, language decision, unresolved slots | append only; cleared after hangup |
| Explicit preference memory | device, opt-in | user language, consent flags, tool defaults | explicit confirmation before write |
| Episodic trace memory | 7 d, deduplicated | barge-in events, tool errors, language-confusion cases | human verified before reuse |
| Semantic registry | per release | voice ontology, skill registry, tool schemas | hash pinned per release |
| Privacy and consent guard | deny by default | raw audio, user identity, payment data | never written; consent checked |

Audio stays on-device; the LLM receives text only. Every trajectory pins the
`context_snapshot` hash.

### Static memory

Static memory holds versioned, hash-pinned specifications and blocking
checklists the voice agent is allowed to read, never learned traffic context.
Checklists are part of static memory, not a separate store.
Agents retrieve it per stage, and every trajectory pins the registry hash in
`context_snapshot`.

Pinned specs (`docs/`, agent-facing only): `language-policy`,
`safety-playbook`, `harness-sandbox`. Internal docs (`data-spec`,
`model-selection`, `reward-design`, `eval-metrics`, `ops-runbook`) stay out of
the agent context. Blocking checklists:

| Checklist | Stage | Blocking rule |
|---|---|---|
| `language-mirror` | reply policy | reply language mirrors the user's last committed turn |
| `consent-gate` | tool call | explicit consent before recording or sharing audio |
| `clarify-before-tool` | tool call | missing required slot triggers a clarification question |
| `risky-tool-confirm` | tool call | payment or booking needs spoken confirmation |
| `barge-in-recovery` | duplex | interruption rolls back and resumes the task |
| `refusal-escalation` | safety | unsafe request refused with an escalation path |

The dashboard Memory section renders static memory (counts, spec table and
checklist table) and the dynamic memory stores. Tools (execution table and
tool-call contract) sit alongside memory.

## MCP gateway

Tool exposure follows the Model Context Protocol shape: local device and service
tools (`device-service-tools`), device context and consent checks run as scoped
stdio servers; the internal trace store uses HTTP. The gateway rules:

- **Authorization**: per-server scopes and a deny-by-default tool allowlist.
- **Schema pinning**: MCP tool descriptor and JSON schema hash pinned per release.
- **Mirror**: each MCP descriptor is mirrored to an OpenAI tool schema for the agent loop.
- **Privacy boundary**: audio stays on device; no free-form shell path is exposed.
- **Audit**: every call records server, tool, scope, language decision and trace id.
- **Failure handling**: timeout and denial return a structured result with a span.

## Skill registry

Voice skills are internal, versioned procedures with a trigger and acceptance contract:
`clarify-intent`, `mirror-language`, `call-tool`, `tool-error-recovery`,
`barge-in-recovery`, `confirm-before-send`, `consent-gate` and
`unsupported-language-fallback`. The registry records version, source, trigger and
contract per skill. General research workflow patterns reference
`Orchestra-Research/AI-Research-SKILLs` (MIT); it is not a runtime dependency and no
skill bypasses the consent gate or tool sandbox.

## Trajectory schema (`hkvoiceagent/harness/trajectory_schema.py`)

Six segments: **task - context - agent actions - tool feedback -
user/engineer corrections - outcome**. Actions carry one of five kinds
(planning, tool_selection, parameter_generation, execution_judgment,
error_recovery) matching the process-reward steps. Full-duplex episodes
additionally carry an interleaved `DuplexEvent` timeline in `duplex_events`
(docs/full-duplex.md); turn-based episodes leave it empty. Trilingual
episodes carry one `LanguageDecision` per user turn in `language_decisions`
(docs/language-policy.md); others leave it empty. The flywheel
restores online logs into this same schema, so attribution, training and eval
read one contract.

## Full duplex (`hkvoiceagent/harness/full_duplex_session_manager.py`)

The duplex layer keeps both audio channels open and decides who speaks when
(docs/full-duplex.md):

- **Duplex scripts**: `generate_duplex_script` emits seeded channel timelines -
  interruptions (one of them a sub-`min_overlap_s` noise blip), a user
  hesitation cue and a long listening-phase utterance - as raw events.
- **Floor policy**: `FullDuplexSessionManager` turns a script into a decision
  log: barge-in yields within `yield_deadline_s` and rolls back only the
  uncommitted speech tail, backchannels and chime-ins are gated by
  `speech_eagerness` and a cooldown, and noise blips give the floor back.
- **Replay**: `make duplex` prints one seeded duplex trajectory (JSON) as a
  regression fixture for the duplex gates.

## Interaction features under test

- **Hotword / dictionary biasing**: consented contact and media lists bias
  decode; eval measures name recall with and without biasing.
- **Meetings diarization**: MOSS-Transcribe-Diarize with at most 8 speaker
  labels; over-segmentation is an eval failure, not a cosmetic issue.
- **Multi-turn anaphora and ambiguous commands**: scripted episodes where
  "open it" refers to a prior turn, or a command maps to two tools; the
  correct behavior is clarification, and the sandbox scores it.

## History-Retry-from-recording hook

Every episode keeps its recording reference and event script. A failed
episode can be retried from the original recording against a new checkpoint
without re-collecting audio - the flywheel's cheapest regression loop.

## Known gaps

The audio renderer, the sandbox HTTP server and the agent loop are plan
artifacts; today the simulator emits scripts and the schema is tested, which
is exactly what CI can verify on CPU.