# Harness 与沙盒

> English: [harness-sandbox.md](harness-sandbox.md)

harness 让语音 Agent 行为可复现：带种子的场景模拟器、工具调用沙盒，以及
在线日志、RL rollout 与评测共用的一份轨迹 schema。

## 场景模拟器（`hkvoiceagent/harness/scenario_simulator.py`）

纯 python、无音频：产出事件脚本，音频渲染器（计划步骤）随后转为波形。

- **场景族**：日常 / 办公 / 座舱——每族各有自己的麦克风音区与三语任务池，
  座舱只是其中一族，不是产品范围。
- **噪声 profile**：idle / city / highway / rain / windows_open，各带 SNR
  区间；episode 抽取一个 SNR 值。
- **多音区麦克风阵列**：按场景族取音区（如座舱的 driver / front_passenger /
  rear_left / rear_right）；活跃音区增益 1.0，其余 0.1-0.4 泄漏。
- **barge-in 事件**：episode 内带种子的时间戳，来自非活跃音区，每次
  0.5-2.5 s——Agent 必须从中恢复的打断。
- **三语 turn**：`generate_trilingual_turns` 产出香港三语用户 turn（yue / zh /
  en 语段，一轮内混用），`simulate_trilingual_trajectory` 在其上运行回答语言
  策略并记录回答语言决策日志（docs/language-policy.zh.md）。
- **带种子 RNG**：同 seed -> 同脚本，每个回归在脚本层逐位可重放。

## 工具 / function-calling 沙盒

`deploy/sandbox/compose.yml` 规划一个副本池，在带种子的假状态（车辆、办公、
日常域）上暴露 tool-call / return API：空调、导航、媒体、日历、邮件、翻译、
支付、推荐。给定 episode seed 调用确定；超时与错误注入可编排，让错误恢复
步骤拿到真实训练信号。副本独立于 GPU 扩缩。

## 轨迹 schema（`hkvoiceagent/harness/trajectory_schema.py`）

六段：**task - context - agent actions - tool feedback - 用户/工程师纠正 -
outcome**。action 带五类之一（planning、tool_selection、
parameter_generation、execution_judgment、error_recovery），与过程奖励
步骤一一对应。全双工 episode 额外携带按时间交织的 `duplex_events`
（`DuplexEvent` 时间线，docs/full-duplex.zh.md）；轮流式 episode 留空。
三语 episode 在 `language_decisions` 携带每个用户 turn 的一条 `LanguageDecision`
（docs/language-policy.zh.md）；其他 episode 留空。飞轮把在线日志还原成同一
schema，归因、训练与评测读同一契约。

## 全双工（`hkvoiceagent/harness/full_duplex_session_manager.py`）

双工层让两条音频通道都开着，并决定谁在何时说话（docs/full-duplex.zh.md）：

- **双工脚本**：`generate_duplex_script` 产出带种子的通道时间线——打断
  （其中一次是不足 `min_overlap_s` 的噪声毛刺）、一次用户犹豫提示、一段
  倾听期长话语——全部为原始事件。
- **话权策略**：`FullDuplexSessionManager` 把脚本变成决策日志：barge-in 在
  `yield_deadline_s` 内让出、只回退未提交的语音尾部，backchannel 与主动
  插话由 `speech_eagerness` 与冷却时间门控，噪声毛刺交还话权。
- **重放**：`make duplex` 打印一条带种子的双工轨迹（JSON），作为双工门的
  回归夹具。

## 受测交互特性

- **热词 / 词典偏置**：已授权联系人与媒体列表偏置解码；评测对比有无偏置
  的人名召回。
- **会议说话人分离**：MOSS-Transcribe-Diarize，至多 8 个说话人标签；
  过切分是评测失败，不是外观问题。
- **多轮指代与歧义指令**：编排"打开它"指代上一轮、或一条指令映射两个
  工具的 episode；正确行为是澄清，沙盒为此打分。

## History-Retry-from-recording 钩子

每个 episode 保留录音引用与事件脚本。失败 episode 可对新 checkpoint 从
原始录音重试，无需重采音频——这是飞轮最便宜的回归闭环。

## 已知缺口

音频渲染器、沙盒 HTTP 服务与 agent loop 都是计划产物；今天模拟器产出
脚本、schema 有测试，这正是 CI 能在 CPU 上验证的部分。