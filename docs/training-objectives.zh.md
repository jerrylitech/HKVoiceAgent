# 训练目标

> English: [training-objectives.md](training-objectives.md)

每类模型一个阶梯，全部落在 `hkvoiceagent/train/configs/` 下的 verl / ms-swift 风格配置。
配置是计划产物：确切 trainer key 在启动时钉住，本仓库不执行任何训练目标。

## ASR 阶梯

1. **SFT**（`sft_asr.yaml`）- Qwen3-ASR 1.7B 在发布三语混合上训练：开放语料
   （yue / zh / en，逐源过 license 门）加经门控的合成长尾数据。prompt = 音频
   manifest，目标 = 对齐转写。
2. **拒绝采样** - best-of-n 转写仅在相对强制对齐参考的 CER 低于 0.10 且
   langID 门通过时保留；保留池喂第二轮 SFT。
3. **GRPO**（`grpo_asr.yaml`）- `R = gate(langID) * (1 − CER)`，打分前先过
   decode -> align -> langID 阶段门。连续部分分让全组不完美时组内方差仍
   存活（`docs/reward-design.zh.md`）。
4. **OPD 选项** - Whisper-large-v3 作在线蒸馏教师；先跑 KL 差距审计，
   差距接近零就跳过 OPD。

## TTS 阶梯

1. **SFT**（`dpo_tts.yaml` 的 `sft_stage`）- CosyVoice2 在已授权、经
   license 审计的说话人池上训练。
2. **DPO** - 偏好对由 UTMOS / NISQA 离线标注，设最小分差并做 5% 人工
   抽检。MOS 预测器是标注器，绝不做 RL 奖励：它们是可被 hack 的代理，
   冻结配对上的 DPO 无法在线追逐它们。

## 语音 Agent 阶梯

1. **SFT** 在人审还原轨迹上（六段 schema）。
2. **GRPO**（`grpo_agent.yaml`）- 轨迹级奖励（任务成功、多任务完成）加
   过程奖励，覆盖规划、工具选择、参数生成、执行判断、错误恢复五步；
   权重 0.5 / 0.5，过程每步 0.1。
3. **S2S 后训练** - 同一配方落在 Qwen2.5-Omni；晋升以级联为
   门（`docs/model-selection.zh.md`）。
4. **全双工 episode** - 双工运行叠加
   `R = 0.5 * interruption_correctness + 0.3 * double_talk_resolution + 0.2 * backchannel_coverage`，
   由 harness 侧事件日志打分（`docs/full-duplex.zh.md`）。
5. **三语 episode** - 回答语言决策叠加
   `R = 0.5 * 回答语言准确率 + 0.3 * 语码转换保留率 + 0.2 * (1 − 语言混淆率)`，
   由回答语言决策日志打分（`docs/language-policy.zh.md`）。

## 参考真值与验证锚点

HK Voice Agent 没有黄金 RTL；每类模型都有可审计的参考锚点：

- **ASR**：强制对齐与种子转写锚定拒绝采样（CER < 0.10 加 langID）与 GRPO
  （`R = gate(langID) * (1 − CER)`）。
- **TTS**：已授权参考音频锚定 zero-shot 合成；合成 QC 检查编辑相似度 >= 0.85、
  直方图 KL <= 0.15、8-gram 重叠 <= 0.2；UTMOS / NISQA 只离线标注 DPO 配对，
  绝不作 RL 奖励。
- **语音 Agent**：带种子的场景脚本与沙盒判定给 episode 打分；过程奖励读取六段轨迹、
  双工事件日志与回答语言决策日志。
- smoke 夹具仅验证接线，不是质量门。

## 消融行（计划，非默认）

| 行 | 问题 |
|---|---|
| PPO + 学习型 RM | 奖励模型是否胜过规则过程奖励？ |
| 仅稀疏结果奖励 | 过程奖励到底买到多少？ |
| 二值门 vs 部分分 | 困难音频上的方差与收敛速度 |
| DPO vs 仅 SFT 的 TTS | 偏好增益 vs 额外管线成本 |

## 公开先行工作

组内相对优势（GRPO；Shao et al.，arXiv:2402.03300，2024）支撑逐步过程奖励；
reward-hacking 分类（Amodei et al.，arXiv:1606.06565，2016）支撑我们的叠加门；
verl 的 rollout/trainer 解耦（Sheng et al.，arXiv:2409.19256，2024）使异步
server 模式成为候选而非默认——我们的规模测算（`docs/distributed.zh.md`）
从同步起步。

## 已知缺口

本仓库尚无任何运行训练过任何东西。学习率、奖励权重与 CER 阈值是契约
默认值；首次实测必须先在校验集上校准，才谈晋升。