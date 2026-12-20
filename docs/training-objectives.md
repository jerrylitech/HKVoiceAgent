# Training objectives

> 中文版: [training-objectives.zh.md](training-objectives.zh.md)

One ladder per leg, all on verl / ms-swift-style configs under `train/configs/`.
Configs are plan artifacts: exact trainer keys are pinned at kickoff, and no
training target executes in this repository.

## ASR leg

1. **SFT** (`sft_asr.yaml`) - Qwen3-ASR 1.7B on the released mixture: open
   corpora plus gated synthetic cabin data. Prompt = audio manifest, target =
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

## TTS leg

1. **SFT** (`dpo_tts.yaml`, `sft_stage`) - CosyVoice2 on consented,
   license-audited speaker pools.
2. **DPO** - preference pairs labeled offline by UTMOS / NISQA with a minimum
   margin and a 5% human audit. MOS predictors are labelers, never RL
   rewards: they are hackable proxies, and DPO on frozen pairs cannot chase
   them online.

## Voice-Agent leg

1. **SFT** on gold restored trajectories (six-segment schema).
2. **GRPO** (`grpo_agent.yaml`) - trajectory-level reward (task success,
   multi-task completion) plus process rewards over planning,
   tool-selection, parameter-generation, execution-judgment and
   error-recovery steps; weights 0.5 / 0.5 with 0.1 per process step.
3. **S2S post-training** - the same recipe on Qwen2.5-Omni / MiMo-Audio;
   promotion gated against the cascade (`docs/model-selection.md`).

## Ablation rows (planned, not defaults)

| Row | Question |
|---|---|
| PPO + learned RM | does a reward model beat rule-based process rewards? |
| sparse outcome only | how much do process rewards actually buy? |
| binary gate vs partial credit | variance and convergence speed on hard audio |
| DPO vs SFT-only TTS | preference gain vs added pipeline cost |

## Public prior art

The MiMo-V2.6 RL report ([arXiv:2610.11959](https://arxiv.org/abs/2610.11959))
is cited where genuinely relevant: groupwise grading motivates per-step
process rewards; multi-layer reward-hacking defense motivates our stacked
gates; its async RL topology is a candidate, not our default - our sizing
(`docs/distributed.md`) starts synchronous.

## Honest gaps

No run in this repository has trained anything yet. Learning rates, reward
weights and the CER threshold are contract defaults; the first measured run
must calibrate them against the val split before any promotion.