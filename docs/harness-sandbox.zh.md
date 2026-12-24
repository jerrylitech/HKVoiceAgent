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

## 动态记忆

动态记忆分为五个存储，隐私边界各自明确：

| 存储 | 作用域 | 内容 | 读写规则 |
| --- | --- | --- | --- |
| 工作会话记忆 | 每会话 | 轮次、当前任务、语言决策、未解决槽位 | 仅追加；挂断后清空 |
| 显式偏好记忆 | 设备，需选择加入 | 用户语言、同意标记、工具默认值 | 写入前显式确认 |
| 事件轨迹记忆 | 7 天，去重 | 打断事件、工具错误、语种混淆案例 | 复用前人工核验 |
| 语义注册表 | 每发布 | 语音本体、Skill 注册表、工具 schema | 按发布钉死 hash |
| 隐私与同意防护 | 默认拒绝 | 原始音频、用户身份、支付数据 | 永不写入；先查同意 |

音频留在设备端，LLM 仅接收文本。每条轨迹钉死 `context_snapshot` hash。

### 静态记忆

静态记忆包含带版本、hash 固定的规范与阻塞 checklist，只包含语音 agent 应当看到的
内容，而不是从流量中学到的上下文。checklist 属于静态记忆，不再单独设存储。Agent 按阶段
检索，每条轨迹在 `context_snapshot` 钉死注册表 hash。

固定规范（`docs/`，仅 agent 可见）：`language-policy`、`safety-playbook`、
`harness-sandbox`。内部文档（`data-spec`、`model-selection`、`reward-design`、
`eval-metrics`、`ops-runbook`）不进入 agent 上下文。阻塞 checklist：

| Checklist | 阶段 | 阻塞规则 |
|---|---|---|
| `language-mirror` | 回答语言策略 | 回答语言镜像用户最后一个已提交轮次 |
| `consent-gate` | 工具调用 | 录音或共享音频前取得显式同意 |
| `clarify-before-tool` | 工具调用 | 缺少必填槽位时先追问澄清 |
| `risky-tool-confirm` | 工具调用 | 支付或预订需要口头确认 |
| `barge-in-recovery` | 全双工 | 打断后回退并恢复原任务 |
| `refusal-escalation` | 安全 | 拒绝不安全请求并给出升级路径 |

看板 Memory 区块同时展示静态记忆（计数、规范表与 checklist 表）与动态记忆各存储。
工具（工具执行表与工具调用契约）与记忆并列展示。

## MCP 网关

工具暴露遵循 Model Context Protocol 形态：本地设备与服务工具
（`device-service-tools`）、设备上下文与同意检查作为分 scope 的 stdio 服务运行；
内部 trace store 使用 HTTP。网关规则：

- **鉴权**：按服务划分 scope，工具白名单默认拒绝。
- **Schema 钉死**：每次发布钉死 MCP 工具描述与 JSON schema hash。
- **镜像**：每个 MCP 描述镜像为 OpenAI 工具 schema 供 agent loop 使用。
- **隐私边界**：音频留在设备端；不暴露自由 shell 路径。
- **审计**：每次调用记录服务、工具、scope、语言决策与 trace id。
- **失败处理**：超时与拒绝返回带 span 的结构化结果。

## Skill 注册表

语音 Skill 为内部版本化流程，带触发条件与验收契约：`clarify-intent`、
`mirror-language`、`call-tool`、`tool-error-recovery`、`barge-in-recovery`、
`confirm-before-send`、`consent-gate`、`unsupported-language-fallback`。
注册表按 Skill 记录版本、来源、触发与契约。研究工程工作流模式参考
`Orchestra-Research/AI-Research-SKILLs`（MIT）；不是运行时依赖，任何 Skill
都不绕过同意门或工具沙盒。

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