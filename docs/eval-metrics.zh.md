# 评测指标

> English: [eval-metrics.md](eval-metrics.md)

任何晋升（基座、量化、目标、草稿）都必须在门控套件上优于记录基线。指标
分为自动算术与人工评分两部分；任何单一部分都不能独自晋升模型。

## 识别

| 指标 | 定义 | 位置 |
|---|---|---|
| WER | 词级编辑距离 / 参考词数 | `hkvoiceagent/eval/speech_metrics.py:wer` |
| CER | 字符级，忽略空白 | `hkvoiceagent/eval/speech_metrics.py:cer` |
| MER | code-switch 混合单位：CJK 按字、拉丁按词；混说切片的指定指标 | `hkvoiceagent/eval/speech_metrics.py:mer`（明示近似） |
| SEAME | SEAME 语料上的官方 code-switch 打分器 | 计划：外部打分器，榜单权威 |

WER 与 CER 只报单语切片。混说（code-switch）切片用 MER 计分，绝不对混合文本
套 WER 或 CER：混合单位计数正是混合句需要的口径，混合后的 WER 会掩盖到底哪门
语言出了错。方言切片（Qwen3-ASR 族的 22 种中文方言）逐片上报，绝不被平均抹掉；
口音切片来自 Common Voice。三语核心额外上报 yue / zh / en 切片与 code-switch
切片（`docs/language-policy.zh.md`），粤语质量单列上报，不并入笼统的中文均值。

## VAD 与判停

| 指标 | 定义 | 位置 |
|---|---|---|
| 边界 F1 | 起止点落在参考边界 200 ms 内 | 计划：`hkvoiceagent/eval/vad_metrics.py` |
| 帧准确率 | 语音 / 静音逐帧判定 vs 参考 | 计划：同上 |
| 判停延迟 | 判定时刻减参考边界；p50/p95/max | 计划：同上 |

参考真值来自带种子、边界已知的场景音频（`hkvoiceagent/harness/scenario_simulator.py`）
加真实语料上的 MFA 对齐边界。silero VAD（声学判停）是默认 VAD，也是参赛者之一；
Qwen-Audio-Jev-Tiny（语义判停，每 160 ms 出一次判定）是候选评测器与 A/B 对拍方
（`docs/model-selection.zh.md`）。评测器的读数不替代上面的参考真值。

## 合成

UTMOS、DNSMOS、NISQA（预测 MOS）与 seed-tts-eval（说话人相似度、合成语音
重转写的 WER）。预测 MOS 是趋势指标；晋升还需要下方人工评分。

## 交互与延迟

- **任务成功率**、**工具调用准确率**（名称 + 参数）、**多任务完成**，
  来自六段 outcome。
- **barge-in 恢复率**：编排打断后 Agent 完成原任务或纠正任务的比例。
- **RTF**：解码时间 / 音频时长，逐层。
- **端到端延迟**：语音停止 -> 系统首音频。
- **post-stop wait**：语音停止 -> 最终提交转写；p50/p95/max 由
  `hkvoiceagent/eval/speech_metrics.py:post_stop_wait` 计算。一等指标、有告警，绝不埋进
  平均值。
- **全双工发布门**（docs/full-duplex.zh.md）：barge-in 停止延迟
  （p50/p95/max）、打断正确率（及时让出**且**回退记账已跑）、双 talk
  解决率（每个重叠窗口都以话权决策收口）、插话时机与 backchannel 覆盖率
  ——全部由 `hkvoiceagent/eval/duplex_interaction_metrics.py` 在双工事件日志
  上计算。插话与 backchannel 比率受 rubric 封顶，不追求最大化。
- **语言一致性发布门**（docs/language-policy.zh.md）：回答语言准确率、
  语码转换保留率与语言混淆率，由 `hkvoiceagent/eval/language_consistency_metrics.py`
  在回答语言决策日志上计算——准确率与混淆率是发布门，保留率按场景族监控。
  受 rubric 封顶，不追求最大化：什么都用一种语言回答的 Agent 不该刷到
  混淆率的分。

## 自动失败分析与修补路径

失败分析采用 AutoFA 模式。每条失败 episode 在评估前先过预检作弊检查；被标记的
episode 单独计数且不进入训练。评估器在最早未恢复步骤为每条失败 episode 标注
唯一失败模式，并把结果归因到模型、harness 或 grader。每条标注携带证据回执：
`trace`、`verifier`、`artifacts`、`raw_outcome` 逐项标记 included / absent；
缺失证据按 absent 记录、不猜测，证据不足时评估器以 `outcome_cause_unavailable`
弃权。

修补建议把每类故障映射到 `docs/ops-runbook.zh.md` 的增量阶梯：第 1 级 harness /
verifier 修补，不训练；第 2 级增量 SFT；第 3 级 DPO，仅用于 TTS 音色；第 4 级
GRPO。TTS 质量绝不用 RL 优化，UTMOS / NISQA 仅作离线标注器，绝不作 RL 奖励。
未归因的失败不进入训练。

失败检测器只有同时满足以下条件才可晋升：覆盖超过 1% 的失败、`ppv_at_pi0` >= 70%、
已完成复核中评估器遵循率 >= 90%、来自至少 5 个不同源任务；同一任务的重复 rollout
只计一次。看板评测栏把自动失败分析（指标、带证据回执与修补路径的失败模式）和
失败检测器质量与质量趋势分开呈现。

## 自动 vs 人工评分

自动门跑每个候选。人工评分（盲测 A/B、自然度、打断处理、澄清恰当性、
回答语言得体性）跑晋升切片：标注期抽检 5% DPO 配对，发布前跑固定
200 episode 场景族套件。自动增益与人工偏好不一致时阻断晋升，并开坏例聚类。

## 污染检查

每个训练池经 `hkvoiceagent/data/synthetic_audio_quality_checks.py` 对评测套件做答案污染检查（8-gram 重叠
<= 0.2）。评测转写哈希进随发布钉住的黑名单；触门的池隔离，飞轮记录产生
它的挖掘信号。

## 已知缺口

- 此处 MER 是混说切片的指定指标，但混合单位计数是明示近似；榜单口径以官方
  SEAME 打分器为权威。
- 200 episode 人工套件与基线文件是计划产物；首次实测时记录。