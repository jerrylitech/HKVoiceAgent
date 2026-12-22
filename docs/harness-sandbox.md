# Harness and sandbox

> 中文版: [harness-sandbox.zh.md](harness-sandbox.zh.md)

The harness makes voice-agent behavior reproducible: a seeded cockpit
simulator, a tool-calling sandbox, and one trajectory schema shared by
online logs, RL rollouts and eval.

## Cockpit simulator (`voiceagent/harness/cockpit_simulator.py`)

Pure python, no audio: it emits event scripts that an audio renderer (plan
step) later turns into waveforms.

- **Noise profiles**: idle / city / highway / rain / windows_open, each with
  an SNR range; the episode draws one SNR value.
- **Multi-zone mic array**: driver / front_passenger / rear_left /
  rear_right; the active zone has gain 1.0, others 0.1-0.4 leakage.
- **Barge-in events**: seeded timestamps inside the episode, from a
  non-active zone, 0.5-2.5 s each - the interruption the agent must recover
  from.
- **Seeded RNG**: same seed -> identical script, so every regression is
  replayable bit-for-bit at the script level.

## Tool / function-calling sandbox

`deploy/sandbox/compose.yml` plans a replica pool exposing a tool-call /
return API over fake vehicle state: climate, navigation, media, phone,
vehicle. Calls are deterministic given the episode seed; timeouts and
error injections are scriptable so error-recovery steps get real training
signal. Replicas scale independently of GPUs.

## Trajectory schema (`voiceagent/harness/trajectory_schema.py`)

Six segments: **task - context - agent actions - tool feedback -
user/engineer corrections - outcome**. Actions carry one of five kinds
(planning, tool_selection, parameter_generation, execution_judgment,
error_recovery) matching the process-reward steps. The flywheel restores
online logs into this same schema, so attribution, training and eval read
one contract.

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

## Honest gaps

The audio renderer, the sandbox HTTP server and the agent loop are plan
artifacts; today the simulator emits scripts and the schema is tested, which
is exactly what CI can verify on CPU.