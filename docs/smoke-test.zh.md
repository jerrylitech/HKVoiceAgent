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
- 模型档：silero VAD（声学判停，`docs/model-selection.zh.md`）+ 小 ASR
  （CPU 上的 faster-whisper tiny；Qwen3-ASR 0.6B MLX 是计划中的端侧路径）+
  Qwen3-TTS-12Hz-0.6B-CustomVoice（QwenLM/Qwen3-TTS，arXiv:2601.15621，
  2026，Apache-2.0）。TTS 出音频是硬要求：回复 WAV 属于验收项。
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
- `make smoke` 在 profile 预算内完成（`data/smoke/smoke_profile.yaml`，
  首次含权重下载 15 分钟，缓存后 5 分钟），回复 WAV 由 Qwen3-TTS 合成。
- `smoke-report.json` 的阶段耗时是墙钟量级。p50 / p95 延迟画像来自
  `docs/eval-metrics.zh.md` 的套件，绝不来自 smoke。

## 相关文档与代码

- `data/smoke/generate_smoke_audio.py` - 种子语料生成器
- `data/smoke/smoke_profile.yaml` - smoke profile
- `hkvoiceagent/harness/smoke_voice_pipeline.py` - 链路 runner
- `tests/test_smoke_voice_pipeline.py` - 确定性档验收测试
- `docs/model-selection.zh.md`（VAD / TTS 选型）、`docs/eval-metrics.zh.md`
  （smoke 不测什么）、`docs/data-spec.zh.md`（输入采样率、manifest schema）

## 已知缺口

- 模型档（silero + ASR + Qwen3-TTS）在首次实测前是计划状态；适配器是惰性
  import，CI 不执行。
- Qwen3-TTS 的 10 种语言与方言音色中没有文档化的 yue 支持：yue 回复以 Auto
  语言选择合成，只验证接线。粤语合成质量仍在 CosyVoice2 线上评判
  （`docs/model-selection.zh.md`）。
- smoke 记录墙钟阶段耗时，不算 RTF，也不算 post-stop wait 的分位数。
