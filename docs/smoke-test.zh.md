# Smoke 测试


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
  评测 / 安全 / 运维）加 ANNOTATION、FEEDBACK、PEOPLE、DOCS、TEST 标签，做成横向
  可点击的标签卡，不带阶段序号（每次只显示一个面板），地球图标语言菜单可选择
  English / 中文，地球图标右侧的人形图标账号按键弹出登录 / 切换账号 /
  退出登录操作，切换账号展开可切换用户列表。
  登录弹窗提供三个示例用户：陈杰（管理员）、林雨（标注员）、王浩（体验官）。
  登录会话、角色覆盖、人员权限、人员状态与语言选择保存在浏览器 `localStorage`；当前静态
  dashboard 未接入服务端数据库。当前标签写入 URL hash，刷新后恢复；吸顶标签栏
  会把当前标签滚动到可视区域，切换标签后阶段面板对齐在标签栏下方。角色默认权限：管理员逐项列出全部标签；
  研究员：data、model、training、inference、harness、eval、safety、test、docs；
  运维员：inference、harness、eval、safety、ops、feedback、test、docs；审核员：
  data、annotation、eval、docs；标注员：data、annotation、docs；体验官：
  feedback、docs。人员管理
  为每个用户按权限项直接渲染可编辑 checkbox；角色默认权限初始勾选，所有权限项
  都可独立切换。人员状态下拉框只有启用与停用两个选项。
  退出登录后隐藏全部标签并显示登录提示；已登录账号权限被全部移除后显示无权限
  提示；键盘切换标签（ArrowLeft / ArrowRight / Home / End）。DATA 标签
  承载本地语料规模、manifest 片段分布直方图、可筛选样本浏览器（语种、场景、
  噪声、许可）、音频漏斗、配比表、manifest 行与 smoke 计数。ANNOTATION 标签
  承载等待审阅的 clip 级 manifest 队列，不渲染模拟标注员名单。OPS 标签承载本地
  smoke 耗时、已验证反馈看板、已配置抓取任务与告警，并内联展示报告与配置产物。
  PEOPLE 标签（仅管理员）管理人员身份权限，包含用户表（角色选择、权限、状态）
  与角色权限矩阵，不包含切换账号或退出登录操作。操作按键可复制重跑命令、播放
  回复音频、展开 / 收起 trajectory JSON；产物与配置内容直接内联在对应面板中，
  不再使用外部“打开”按键。DOCS 标签把项目 README 与 `docs/*.md` 按系统总体
  设计与八个生命周期阶段渲染为中英双子文档，带侧栏导航、按页面语言切换的正文
  与源码链接，不使用 iframe。TEST 标签把单元测试排成表格，表头为阶段、说明、
  测试与结果。测试列只有一个 `Test` 按键，复制命令并创建名为
  `yyyymmdd-hhmm-test` 的任务；结果列是 `View` 按键，跳转到对应生命周期阶段视图。
  初始 smoke 任务使用同样的时间戳格式。CLI 把它的 `file://` 链接打印到终端，
  现代终端可直接点击打开。每次运行重新生成，已 git 忽略。
- `site/index.html` 与 `site/dashboard.html` 是同一 dashboard 的已提交发布页；
  `site/docs.html` 作为独立发布页保留原项目主页。dashboard、遥测或产物变更后
  运行 `make site-dashboard` 刷新。
- FEEDBACK 标签内置反馈表单，提交到本地采集器
  `http://127.0.0.1:8788/feedback`（`docs/ops-runbook.zh.md`）；发送失败时
  存进 `localStorage`（`hk-feedback-queue`）以便重试，并可把当前队列下载为
  JSONL；OPS 标签呈现反馈看板。表单不采集音频或凭据，只记录分类、严重级别、
  阶段、场景、语种、摘要、详情、期望行为与显式数据增强同意。
- 页面旁边同时写出 `artifacts/smoke/scale-telemetry.json`，即本次本地 smoke
  的实际遥测快照（`meta.kind = actual_local_smoke_run`，schema 版本 `1`）。
  它由本轮 `smoke-report.json`、`trajectory.json`、`manifest-smoke.jsonl`、
  `counters-smoke.json`、反馈产物与仓库遥测 / 训练配置构建；不生成参考规模
  或合成会话样本。DATA 标签呈现本地语料规模、manifest 分布直方图、9 行片段
  浏览器、音频漏斗（绿色保留条与红色丢弃条，条后带数值）、配比表、manifest 行
  与 smoke 计数。MODEL 标签呈现 smoke 适配器、profile / 档位配置、训练配置
  文件与内联配置预览。TRAINING 标签只报告 CPU mock 单步。INFERENCE 标签呈现
  阶段耗时、clip 路由与回复、运行护栏。HARNESS 标签呈现任务结果、episode 动作、
  语言策略、工具反馈与内联 trajectory JSON。EVAL 标签呈现验收检查与阶段指标。
  SAFETY 标签呈现许可门禁、策略边界与内联门禁证据；红队标记为未运行。OPS
  标签呈现阶段耗时、已验证反馈、已配置抓取任务 / 告警与内联报告配置预览。
- 遥测表格使用标准化的键值 schema（`scale-telemetry.json`
  `meta.schema_version = "1"`）：每张表都带 `columns` 与 `rows`，键在多次运行
  间保持稳定、值随测量变化，双语单元格使用 `<key>_en` / `<key>_zh`，渲染器
  强制每行单元格数量一致。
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
- `hkvoiceagent/harness/dashboard_actuals.py` - 从本轮产物与仓库配置读取的实际本地 smoke 遥测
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
  需要 `docs/eval-metrics.zh.md` 的评测套件在语料规模上测量，不来自 smoke。
