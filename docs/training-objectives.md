# Training objectives

> 中文版: [training-objectives.zh.md](training-objectives.zh.md)

One ladder per model family, all on verl / ms-swift-style configs under `hkvoiceagent/train/configs/`.
Configs are plan artifacts: exact trainer keys are pinned at kickoff, and no
training target executes in this repository.

## ASR ladder

1. **SFT** (`sft_asr.yaml`) - Qwen3-ASR 1.7B on the released trilingual
   mixture: open corpora (yue / zh / en, license-gated per source) plus
   gated synthetic long-tail data. Prompt = audio manifest, target =
   aligned transcript.
2. **Rejection sampling** - best-of-n transcripts kept only when CER against
   the forced-alignment reference is below 0.10 and the langID gate passes;
   the kept pool feeds a second SFT pass.
3. **GRPO** (`grpo_asr.yaml`) - `R = gate(langID) · (1 − CER)` with stage
   gates decode -> align -> langID before scoring. Continuous partial credit
   keeps within-group variance alive even when every rollout is imperfect
   (`docs/reward-design.md`).
4. **OPD option** - Whisper-large-v3 as teacher for on-policy distillation;
   run a KL-gap audit first and skip OPD when the gap is near zero.

## TTS ladder

1. **SFT** (`dpo_tts.yaml`, `sft_stage`) - CosyVoice2 on consented,
   license-audited speaker pools.
2. **DPO** - preference pairs labeled offline by UTMOS / NISQA with a minimum
   margin and a 5% human audit. MOS predictors are used as labelers only, never
   as RL rewards: they are hackable proxies, and DPO on frozen pairs cannot chase
   them online.

## Voice-agent ladder

1. **SFT** on human-reviewed restored trajectories (six-segment schema).
2. **GRPO** (`grpo_agent.yaml`) - trajectory-level reward (task success,
   multi-task completion) plus process rewards over planning,
   tool-selection, parameter-generation, execution-judgment and
   error-recovery steps; weights 0.5 / 0.5 with 0.1 per process step.
3. **S2S post-training** - the same recipe on Qwen2.5-Omni;
   promotion gated against the cascade (`docs/model-selection.md`).
4. **Full-duplex episodes** - duplex runs add
   `R = 0.5 · interruption_correctness + 0.3 · double_talk_resolution + 0.2 · backchannel_coverage`,
   graded from the harness-side event log (`docs/full-duplex.md`).
5. **Trilingual episodes** - reply-language decisions add
   `R = 0.5 · response_language_accuracy + 0.3 · code_switch_preservation + 0.2 · (1 − language_confusion_rate)`,
   graded from the reply-language decision log (`docs/language-policy.md`).

## Reference truth and verification anchors

HK Voice Agent has no golden RTL; each family has an auditable reference anchor:

- **ASR**: forced-alignment and seed transcripts gate rejection sampling
  (CER < 0.10 plus langID) and GRPO (`R = gate(langID) · (1 − CER)`).
- **TTS**: consented reference prompts anchor zero-shot synthesis; synthesis QC
  checks edit similarity >= 0.85, histogram KL <= 0.15 and 8-gram overlap <= 0.2;
  UTMOS / NISQA label DPO pairs offline and are never RL rewards.
- **Voice agent**: seeded scenario scripts and sandbox verdicts grade episodes;
  process rewards read the six-segment trajectory, duplex event log and
  reply-language decision log.
- The smoke fixture is a wiring check only and is not a quality gate.

## Ablation rows (planned, not defaults)

| Row | Question |
|---|---|
| PPO + learned RM | does a reward model beat rule-based process rewards? |
| sparse outcome only | how much do process rewards actually buy? |
| binary gate vs partial credit | variance and convergence speed on hard audio |
| DPO vs SFT-only TTS | preference gain vs added pipeline cost |

## Public prior art

Groupwise relative advantage (GRPO; Shao et al., arXiv:2402.03300, 2024)
motivates per-step process rewards; the reward-hacking taxonomy (Amodei et al.,
arXiv:1606.06565, 2016) motivates our stacked gates; verl's rollout/trainer
decoupling (Sheng et al., arXiv:2409.19256, 2024) makes async server mode a
candidate, not our default - our sizing (`docs/distributed.md`) starts
synchronous.

## Known gaps

No run in this repository has trained anything yet. Learning rates, reward
weights and the CER threshold are contract defaults; the first measured run
must calibrate them against the val split before any promotion.