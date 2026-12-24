# Smoke 测试

> English: [smoke-test.md](smoke-test.md)

本地 smoke 用小数据和小模型把整条语音链路跑通，验证接线与延迟量级。它不验证
质量门：WER / CER、方言切片与反作弊需要语料规模和 GPU（`docs/eval-metrics.zh.md`）。
两条命令：`make smoke`（小模型档）与 `make smoke-deterministic`（无下载，可进 CI）。

## 项目难点与麻烦点

- 本地跑不出质量数字。smoke 通过不代表 WER 证据，smoke 听感差也不代表 WER 回归。
- 链路跨三层依赖：funnel 与策略是纯 CPU，VAD 与 ASR 是小模型，TTS 是 0.6B
  模型。缺依赖必须响亮地报错，不能悄悄降级成 stub。
- 粤语是产品核心，而小 TTS 模型没有文档化的 yue 音色。smoke 判不了粤语自然度。
- 模型档第一次跑要下载权重，时间预算必须写明。

## 关键设计判断

- 一条链路形状，两档。阶段顺序恒为种子音频 -> funnel -> ASR -> 回答语言策略 ->
  TTS -> trajectory JSON；两档挂同一套接口（funnel 的 `vad` 可调用对象、六段
  trajectory schema）。
- 确定性档：能量 VAD + manifest 转写 + tone-stub TTS。固定随机种子让种子 WAV
  跨运行逐字节一致；无网络、纯 CPU。
- 模型档：silero VAD（`snakers4/silero-vad`，声学判停，
  `docs/model-selection.zh.md`）+ 小 ASR（CPU 上的
  `Systran/faster-whisper-tiny`；Qwen3-ASR 0.6B MLX 是计划中的端侧路径）+
  Qwen3-TTS-12Hz-0.6B-CustomVoice（`Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice`；
  QwenLM/Qwen3-TTS，arXiv:2601.15621，2026，Apache-2.0）。TTS 出音频是硬要求：
  回复 WAV 属于验收项。
- 种子语料：三条合成音频各约 10 秒，覆盖三语核心（yue / zh / en），16 kHz
  单声道，即训练与推理共享的输入采样率（`docs/data-spec.zh.md`）。合成音，
  CC0；由 `data/smoke/generate_smoke_audio.py` 按需生成，不入库。
- 验收是接线级：链路跑完、trajectory schema 合法、回复音频存在、各阶段墙钟
  时间有记录。质量阈值绝不卡 smoke。

## 人与AI分工

- 人：跑 `make smoke`，试听回复 WAV 的基本可懂度，对照 profile 预算检查
  `smoke-report.json` 的阶段耗时，决定模型档是否值得进正式评测套件。
- AI：维护种子生成器与 smoke profile，写验收断言，按公开规格更新模型适配器。

## 期望结果与验收条件

- `make smoke-deterministic` 无网络访问退出码 0。测试套件
  （`tests/test_smoke_voice_pipeline.py`）在每次 `make qa` 断言同一组验收项。
- funnel 保留全部三条种子音频，回答语言决策逐条镜像种子语言（yue / zh / en）。
- `artifacts/smoke/` 含 funnel 发布物（`manifest-smoke.jsonl`、
  `counters-smoke.json`）、六段 `trajectory.json`、每条音频一个 `reply-*.wav`，
  以及带各阶段耗时的 `smoke-report.json`。
- `artifacts/smoke/dashboard.html` 是本次运行渲染的临时 dashboard，固定标题
  "HK Voice Agent Dashboard"，八阶段布局（数据 / 模型 / 训练 / 推理 / Harness /
  评测 / 安全 / 运维）加 ANNOTATION、FEEDBACK、PEOPLE、SMOKE 标签，做成横向
  可点击的标签卡，不带阶段序号（每次只显示一个面板），地球图标语言菜单可选择
  English / 中文，地球图标右侧的人形图标账号按键弹出登录 / 切换账号 /
  退出登录 / 重置示例角色与权限操作，切换账号展开可切换用户列表。
  登录弹窗提供三个示例用户：陈杰（管理员）、林雨（标注员）、王浩（体验官）。
  登录会话、角色覆盖、人员权限与语言选择保存在浏览器 `localStorage`；当前静态
  dashboard 未接入服务端数据库。当前标签写入 URL hash，刷新后恢复；吸顶标签栏
  会把当前标签滚动到可视区域，切换标签后阶段面板对齐在标签栏下方。角色默认权限：管理员逐项列出全部标签；
  研究员：data、model、training、inference、harness、eval、safety、smoke；
  运维员：inference、harness、eval、safety、ops、feedback、smoke；审核员：
  data、annotation、eval；标注员：data、annotation；体验官：feedback。人员管理
  为每个用户按权限项直接渲染可编辑 checkbox；角色默认权限初始勾选，所有权限项
  都可独立切换。
  退出登录后隐藏全部标签并显示登录提示；已登录账号权限被全部移除后显示无权限
  提示并提供重置按键；键盘切换标签（ArrowLeft / ArrowRight / Home / End）。DATA 标签
  只保留数据集画像与可筛选样本浏览器（支持审核人筛选、审核人与审核状态字段，
  点击行打开详情弹窗）；ANNOTATION 标签独立承载标注平台（按标注人员或角色
  筛选，查看标注成员与任务完成标注）；OPS 标签承载反馈看板与运维指标；PEOPLE
  标签（仅管理员）管理人员身份权限，包含用户表（角色选择、权限、状态）
  与角色权限矩阵，不包含切换账号或退出登录操作。操作按键可复制重跑命令、播放回复音频、打开产物、展开 / 收起
  trajectory JSON。SMOKE 标签聚合各阶段单次 smoke 结果，并为每个阶段提供单独
  运行按键。CLI 把它的 `file://` 链接打印到终端，现代终端可直接点击打开。每次
  运行重新生成，已 git 忽略。
- `site/dashboard.html` 是同一 dashboard 的已提交 demo 快照，由项目主页的
  Dashboard 标签打开；dashboard 或遥测变更后运行 `make site-dashboard` 刷新。
- FEEDBACK 标签内置反馈表单，提交到本地采集器
  `http://127.0.0.1:8788/feedback`（`docs/ops-runbook.zh.md`）；发送失败时
  存进 `localStorage`（`hk-feedback-queue`）以便重试，并可把当前队列下载为
  JSONL；OPS 标签呈现反馈看板。表单不采集音频或凭据，只记录分类、严重级别、
  阶段、场景、语种、摘要、详情、期望行为与显式数据增强同意。
- 页面旁边同时写出 `artifacts/smoke/scale-telemetry.json`，即基于
  `data/dataset-budget.yaml` 与 docs 规划值的确定性参考规模快照（种子
  `20261224`、采样 40,000 条会话、24 小时窗口）。各标签呈现各自的参考指标，
  SMOKE 标签单独呈现本地运行证据：数据语料 / 多分布画像 / 带审核人筛选的样本
  浏览器 / 漏斗 / 配比（时长、语种、场景类型、难度、许可状态；样本可点开详情
  弹窗；漏斗阶段用绿色保留条与红色丢弃条展示，条后紧跟具体数值，保留数量
  逐层减少），标注平台，模型管理表（每个检查点一行：状态、基座 / 许可、用途、训练、
  评测证据、局限、安全门、产物、负责人 / 状态）与服务分档，
  训练 TensorBoard 标量卡
  （loss、学习率、梯度范数、tokens/s、MFU、GPU 利用率 / 显存、reward、KL、
  clip ratio、通过率）及 sparkline 与检查点，推理 p50 / p95 / p99 / max 延迟表
  （TTFT、停说后等待、ASR RTF、TTS 首音、打断停止、端到端）、直方图与 24 小时
  序列，Harness 编排 / 全双工指标 / 工具（工具指标与工具调用契约）/ 记忆
  （静态记忆的规范与 checklist 加动态记忆各存储）/ MCP / Skill，
  评测质量表与检查点趋势、自动失败分析（预检作弊标记、模型 / harness / grader
  故障占比、失败模式、证据回执、修补路径）与失败检测器质量、安全门禁与红队套件，
  运维 SLI / SLO、带负责人的告警、按场景 / 分区 / 语种的尾延迟、坏例看板、服务
  健康、资源、24 小时图表、保留策略与回滚。
- 遥测表格使用标准化的键值 schema（`scale-telemetry.json`
  `meta.schema_version = "1"`）：每张表都带 `columns` 与 `rows`，键在多次运行
  间保持稳定、值随测量变化，双语单元格使用 `<key>_en` / `<key>_zh`，渲染器
  强制每行单元格数量一致。表格内容按阶段对齐 `docs/engineering-challenges.zh.md`：
  九段漏斗与合成门禁、分词器 / 教师 / 分档证据与投机不变式、奖励诊断与反作弊、
  流式 / 加速 / 分档护栏、确定性场景与全双工契约、静态记忆知识库 / 动态记忆 /
  MCP / Skill 注册表 / Tool 契约各层、自动失败分析与检测器质量、MER 口径与
  人工分歧门、默认不出音频与已接受攻击回归 Episode、
  按切片尾延迟、带核验状态的用户反馈计数、
  五类挖掘信号与完整回路追踪。
- `make smoke` 在 profile 预算内完成（`data/smoke/smoke_profile.yaml`，
  首次含权重下载 15 分钟，缓存后 5 分钟），回复 WAV 由 Qwen3-TTS 合成。
- 模型档验收是接线级的：ASR 已执行、漏斗 VAD 阶段覆盖每个 clip、回答语言策略
  逐轮决策、trajectory 与回复 WAV 已写出。
- `smoke-report.json` 的阶段耗时是墙钟量级。p50 / p95 延迟画像来自
  `docs/eval-metrics.zh.md` 的套件，绝不来自 smoke。

## 相关文档与代码

- `data/smoke/generate_smoke_audio.py` - 种子语料生成器
- `data/smoke/smoke_profile.yaml` - smoke profile
- `hkvoiceagent/harness/smoke_voice_pipeline.py` - 链路 runner
- `hkvoiceagent/harness/smoke_dashboard.py` - HTML dashboard 渲染器
- `hkvoiceagent/harness/dashboard_visual_components.py` - 双语 dashboard 共享组件
- `hkvoiceagent/harness/dashboard_telemetry.py` - 确定性参考规模遥测
- `hkvoiceagent/harness/user_feedback_collector.py` - 本地反馈 HTTP 采集器、核验 CLI 与数据增强导出
- `tests/test_smoke_voice_pipeline.py` - 确定性档验收测试
- `docs/model-selection.zh.md`（VAD / TTS 选型）、`docs/eval-metrics.zh.md`
  （smoke 不测什么）、`docs/data-spec.zh.md`（输入采样率、manifest schema）、
  `docs/harness-sandbox.zh.md`（记忆、MCP、Skill 与工具沙盒）

## 已知缺口

- 模型档（silero + ASR + Qwen3-TTS）已有首次本地实测（缓存权重、Apple
  Silicon CPU 约 37 秒）；CI 仍不执行（惰性 import）。
- 种子音频是谐波 tones，不是语音：silero VAD 只切出不足 1 秒的区域（被漏斗
  2 秒下限丢弃），faster-whisper 也转不出可用文本。确定性档保留全部三条 clip；
  模型档只验证适配器接线，不对 tone 输入的漏斗保留与语言镜像做断言。
- Qwen3-TTS 的 10 种语言与方言音色中没有文档化的 yue 支持：yue 回复以 Auto
  语言选择合成，只验证接线。粤语合成质量仍在 CosyVoice2 线上评判
  （`docs/model-selection.zh.md`）。
- smoke 记录墙钟阶段耗时，本身不测 RTF 与 post-stop wait 分位数；这些分位数
  来自确定性参考规模快照，属于规划证据，不是生产运行结果。
