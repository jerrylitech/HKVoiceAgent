# 全双工

> English: [full-duplex.md](full-duplex.md)

全双工指用户与 agent 的音频通道同时保持打开：agent 能边听边说、在句中让出话语权
处理打断、用反馈词或主动插话介入、并自我控制开口节奏——而不是单方持有话语权
直到说完的轮式循环。公开参照：OpenAI GPT-Live 的全双工架构及其 `speech_eagerness`
节奏参数（见参考文献）。

## 两层结构

1. **编排层（本仓库，纯 CPU 可测）**：在现有流式 ASR / LLM / TTS 级联之上，
   由会话管理器决定谁在何时说话。管线保持模块化，双工行为全部落在话语权策略里。
2. **原生端到端双工（路线图）**：单模型在交错的输入/输出音频流上自行决定开口
   时机（含静音）。今天不做——见下文"路线图"。

## 编排层

| 组件 | 模块 | 契约 |
|---|---|---|
| 话语权策略 | `hkvoiceagent/harness/full_duplex_session_manager.py` | barge-in -> 在 `yield_deadline_s` 内让出话语权；只回滚未提交的尾部（`commit_lag_s`），绝不回滚已提交前缀；反馈词与插话由 `speech_eagerness` + 冷却期门控；低于 `min_overlap_s` 的噪声毛刺自动还回话语权 |
| 事件时间线 | `hkvoiceagent/harness/trajectory_schema.py` | 交错的 user / agent / system `DuplexEvent` 挂在六段轨迹上（`duplex_events`），线上日志与仿真 episode 读同一契约 |
| 场景剧本 | `hkvoiceagent/harness/scenario_simulator.py` | 基于场景族（日常 / 办公 / 座舱）的种子化双工剧本：若干插话（其一为噪声毛刺）、一次犹豫提示、一段听侧长语音；`make duplex` 回放一个固定件 |
| 指标 | `hkvoiceagent/eval/duplex_interaction_metrics.py` | barge-in 停止延迟、打断正确率、双讲收束、插话时机、反馈词覆盖 |
| 奖励 | `hkvoiceagent/train/reward.py` | `R = 0.5 * 打断正确率 + 0.3 * 双讲收束 + 0.2 * 反馈词覆盖`，从事件日志判分，绝不自报 |

### 回滚语义

流式部分提交（`docs/inference-serving.md`）已经把说出的语音切成稳定已提交前缀
和不稳定尾部。发生 barge-in 时只丢弃尾部：用户已经听到的内容保留在上下文里
（已提交），从未离开管线的部分在打断之后重新生成。两个机制共用同一条
`commit_lag_s` 边界，说话与打断之间的转写状态不会分叉。

### 节奏：speech_eagerness

取值 [0, 1] 的单一旋钮，即 GPT-Live `speech_eagerness` 的编排层对应物：
值越高，反馈词延迟越短、主动插话门槛越低。这是产品面参数——话痨是失败模式，
所以标定目标是人评量规，而不是插话率最大化。

## 发布门

- barge-in 停止延迟 p95 <= `yield_deadline_s`（默认 0.3 秒）。
- 脚本套件上打断正确率 = 1.0：每次打断都**及时让出**并**跑完回滚记账**。
- 双讲收束 = 1.0：每个重叠窗口都以明确的话语权决策收尾，绝不悬空。
- 插话/反馈词比例落在量规区间内（要得体，不是最大化）。

## 路线图：原生全双工

- 交错的时间复用音频流、静音即 token、模型自行决定开口时机（Moshi 式并行流）。
- 训练数据：合成重叠——把用户插话混入语料里 agent 的语音——因为真实双工
  对话语料稀缺。
- 双工级 RL 奖励作用于交互结果（打断是否处理好、时机），扩展
  `docs/reward-design.md` 的奖励阶梯。
- 视频/屏幕流以同样方式交错接入（GPT-Live-1.2 的方向）。

## 已知缺口

- 声学回声消除（AEC）是启动时钉死的音频通路依赖：TTS 输出灌回麦克风是现实
  隐患，事件日志仿真只建模话语权逻辑，不建模回声。
- 编排层有管线延迟地板，原生双工没有；0.2 秒的 `stop_latency_s` 是方案默认值，
  不是实测值。
- 本文所有阈值都是契约默认值；第一次实测运行按
  `docs/reward-design.md` 的方式统一标定。

## 参考文献

- OpenAI. "Introducing GPT-Live-1.2 with full-duplex video." openai.com,
  2026 年 12 月. https://openai.com/index/introducing-gpt-live-1-2/
  （GPT-Live-1 提出全双工音频架构；`speech_eagerness` 节奏参数）。
- Défossez, A., et al. "Moshi: a speech-text foundation model for real-time
  dialogue." arXiv:2410.00037 (2024)。原生全双工的公开先行工作：
  并行时间复用音频流、模型自决说话轮次。
