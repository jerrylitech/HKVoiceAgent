# Reward design: gated partial credit + process rewards

> 中文版: [reward-design.zh.md](reward-design.zh.md)

Four reward families, one principle: hard gates outside, continuous partial
credit inside, so a GRPO group of G=8 rollouts keeps within-group variance
even when every sample is imperfect. Zero variance means zero advantage and
zero gradient - the failure mode this design exists to avoid.

## ASR reward

```
R = gate(langID) * (1 - CER)
stage gates: decode -> align -> langID, all before scoring
```

- A rollout that fails decode or alignment scores 0: malformed audio paths
  never earn credit.
- Wrong language scores 0 regardless of CER: fluent transcription in the
  wrong language is the classic hack here.
- Inside the gate, CER gives continuous credit: two imperfect transcripts
  still rank, so the group produces a usable advantage ordering.

## Voice-Agent reward

```
R = 0.5 * R_trajectory + 0.5 * R_process + min(bonus, 0.1) * barge_in_recovered
R_process = 0.1 * (planning + tool_selection + parameter_generation
                   + execution_judgment + error_recovery)
```

- Trajectory level: task success and multi-task completion from the
  six-segment outcome (`hkvoiceagent/harness/trajectory_schema.py`).
- Process level: each step kind is graded against the sandbox verdict and
  the restored reference trajectory; credit assignment is per step, not one
  scalar smeared over the whole episode.
- A failed task caps R below any successful task: process points cannot buy
  success, and the barge-in bonus never overrides task failure.

## Duplex interaction reward (full-duplex episodes)

```
R = 0.5 * interruption_correctness + 0.3 * double_talk_resolution
    + 0.2 * backchannel_coverage
```

- All three inputs are rates in [0, 1] computed from the duplex event log by
  `hkvoiceagent/eval/duplex_interaction_metrics.py` (docs/full-duplex.md) -
  graded by the harness, never self-reported by the agent.
- Interruption correctness bundles the timing gate (yield within
  `yield_deadline_s`) with rollback accounting (only the uncommitted tail is
  discarded), so a fast but lossy stop does not score.
- Backchannel coverage rewards answering opportunities, not emitting more;
  over-chatty policies stay bounded by the human rubric at promotion.

## Trilingual language-consistency reward

```
R = 0.5 * response_language_accuracy + 0.3 * code_switch_preservation
    + 0.2 * (1 - language_confusion_rate)
```

- All three inputs are rates in [0, 1] computed from the reply-language
  decision log by `hkvoiceagent/eval/language_consistency_metrics.py`
  (docs/language-policy.md) - graded from recorded decisions, never from the
  model's self-report about which language it "meant" to speak.
- Confusion enters as its complement: answering a Cantonese turn in English
  is an error to subtract, not a source of credit.
- Mixed turns are judged by preservation (per-segment languages kept in the
  reply plan), single-language turns by confusion; accuracy spans both, so a
  policy that avoids mixing cannot farm the preservation term.

## TTS: why UTMOS / NISQA are not rewards

MOS predictors are proxy models with exploitable blind spots; an online RL
loop would find them. They label frozen DPO preference pairs offline, with a
minimum margin and human audit. No TTS reward is computed at rollout time.

## Anti-hacking layers

1. Stage gates before scoring (decode / align / langID).
2. Language gate zeroes wrong-language fluency.
3. Process rewards capped below task success.
4. Eval-set contamination check on every training pool (`hkvoiceagent/data/synthetic_audio_quality_checks.py`).
5. Duplex rewards graded from the harness-side event log, never from agent
   self-report: the log is produced by the session manager or restored from
   recordings, so the policy cannot narrate its own interruptions. The same
   rule covers the language-consistency reward: it reads the reply-language
   decision log, not the model's account of which language it chose.
6. Reward telemetry: every scored rollout emits its gate, CER and per-step
   scores; the kanban clusters suspiciously high-reward failures.

## Public references

- Shao, Z., et al. "DeepSeekMath: Pushing the Limits of Mathematical Reasoning
  in Open Language Models." arXiv:2402.03300 (2024). Groupwise relative
  advantage: our per-step process rewards decompose the trajectory the same way.
- Amodei, D., et al. "Concrete Problems in AI Safety." arXiv:1606.06565 (2016).
  Reward hacking and negative side effects: our stacked gates above.
- Sheng, G., et al. "HybridFlow: A Flexible and Efficient RLHF Framework."
  arXiv:2409.19256 (2024). verl rollout/trainer decoupling; async topology is a
  candidate (`docs/distributed.md`).

Differences we keep: no reward renormalization, and synchronous rollout first.

## Honest gaps

Weights (0.5 / 0.5, 0.1 per step) and the CER threshold are defaults, not
measurements. Before production RL, calibrate on the val split: reward must
rank-order task success and transcript quality monotonically; adjust until
it does.