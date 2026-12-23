# Full duplex

> 中文版: [full-duplex.zh.md](full-duplex.zh.md)

Full duplex means the user and agent audio channels stay open at the same time:
the agent can listen while it speaks, yield mid-sentence to an interruption,
chime in with a backchannel or a proactive remark, and pace itself - instead of
a turn loop where one side holds the floor until done. Public reference: the
OpenAI GPT-Live full-duplex architecture and its `speech_eagerness` pacing
parameter (see References).

## Two layers

1. **Orchestration layer (this repository, CPU-testable)**: a session manager
   over the existing streaming ASR / LLM / TTS cascade decides who speaks when.
   The pipeline stays modular; duplex behavior lives in the floor policy.
2. **Native end-to-end duplex (roadmap)**: one model on interleaved input /
   output audio streams deciding its own speaking moments, silence included.
   Out of scope today - see "Roadmap" below.

## Orchestration layer

| Piece | Module | Contract |
|---|---|---|
| Floor policy | `hkvoiceagent/harness/full_duplex_session_manager.py` | barge-in -> yield within `yield_deadline_s`; roll back only the uncommitted tail (`commit_lag_s`), never the committed prefix; backchannel and chime-in gated by `speech_eagerness` + cooldown; sub-`min_overlap_s` noise blips restore the floor |
| Event timeline | `hkvoiceagent/harness/trajectory_schema.py` | interleaved user / agent / system `DuplexEvent`s ride on the six-segment trajectory (`duplex_events`), so online logs and simulated episodes read one contract |
| Scenario scripts | `hkvoiceagent/harness/scenario_simulator.py` | seeded duplex scripts over the scenario families (cockpit / office / daily): interruptions (one is a noise blip), a hesitation cue, a long listening-phase utterance; `make duplex` replays a fixture |
| Metrics | `hkvoiceagent/eval/duplex_interaction_metrics.py` | barge-in stop latency, interruption correctness, double-talk resolution, chime-in timing, backchannel coverage |
| Reward | `hkvoiceagent/train/reward.py` | `R = 0.5 * interruption_correctness + 0.3 * double_talk_resolution + 0.2 * backchannel_coverage`, graded from the event log, never self-reported |

### Rollback semantics

Streaming partial commit (`docs/inference-serving.md`) already splits a spoken
utterance into a stable committed prefix and an unstable tail. A barge-in
discards only the tail: what the user has already heard stays in the context
(committed), what never left the pipeline is regenerated after the interruption.
The same `commit_lag_s` boundary governs both, so transcript state cannot
diverge between speaking and interrupting.

### Pacing: speech_eagerness

One knob in [0, 1], the orchestration analogue of GPT-Live's `speech_eagerness`:
higher eagerness shortens the backchannel delay and lowers the bar for
proactive chime-ins. It is a product-facing parameter - over-chatty is a
failure mode, so calibration targets the human rubric, not maximum interjection
rate.

## Promotion gates

- barge-in stop latency p95 <= `yield_deadline_s` (0.3 s default).
- interruption correctness = 1.0 on the scripted suite: yield in time **and**
  rollback accounting runs on every interruption.
- double-talk resolution = 1.0: every overlap window closes with a clear floor
  decision, never left dangling.
- chime-in / backchannel rates within rubric bounds (appropriateness, not
  maximization).

## Roadmap: native full-duplex

- Interleaved time-multiplexed audio streams with silence as a token; the model
  decides its own speaking moments (Moshi-style parallel streams).
- Training data: synthesized overlap - mix user interruptions into agent speech
  from the existing corpus - because real duplex dialogue corpora are scarce.
- Duplex-level RL rewards on interaction outcomes (interruptions handled,
  timing), extending the ladder in `docs/reward-design.md`.
- Video / screen streams interleaved the same way (the GPT-Live-1.2 direction).

## Honest gaps

- Acoustic echo cancellation is an audio-path dependency pinned at kickoff: TTS
  output leaking into the mic is the real-world hazard, and the event-log
  simulator models floor logic, not echo.
- The orchestration layer has a pipeline latency floor that native duplex does
  not; the 0.2 s `stop_latency_s` is a plan default, not a measurement.
- Every threshold here is a contract default; the first measured run calibrates
  them the same way as the reward weights (`docs/reward-design.md`).

## Public references

- OpenAI. "Introducing GPT-Live-1.2 with full-duplex video." openai.com,
  December 2026. https://openai.com/index/introducing-gpt-live-1-2/ (GPT-Live-1
  introduced the full-duplex audio architecture; `speech_eagerness` pacing).
- Défossez, A., et al. "Moshi: a speech-text foundation model for real-time
  dialogue." arXiv:2410.00037 (2024). Public prior art for native full-duplex:
  parallel time-multiplexed audio streams, model-decided speaking turns.
