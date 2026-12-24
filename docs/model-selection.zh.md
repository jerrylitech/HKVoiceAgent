# 模型选型

> English: [model-selection.md](model-selection.md)

三类模型：ASR 分层、TTS 线、端到端语音对话（S2S）。全部基座为公开开放权重；
模型下载以 SHA-256 钉住（`docs/inference-serving.zh.md`）。

## ASR 分层

| 模型 | 角色 | 语言 | 服务层 |
|---|---|---|---|
| Qwen3-ASR 1.7B（8bit） | 精度层 | 30 语言 + 22 种中文方言 | 服务端 / edge-pro |
| Qwen3-ASR 0.6B（4bit） | 端侧层 | 同族更小 | 端侧 MLX |
| SenseVoice Small | 快速多语 | zh / yue / en / ja / ko | 服务端低延迟 |
| MOSS-Transcribe-Diarize | 会议 | zh / en 多说话人 | 服务端，≤ 8 个说话人标签 |
| Whisper-large-v3 | OPD 教师 | 多语 | 仅服务端，不随产品发布 |

路由：端侧层先答；服务端层对低置信片段重打分。Whisper-large-v3 是精度层的
蒸馏教师，不作生产 endpoint；其延迟画像不符合实时交互预算。三语核心每层
都有覆盖：SenseVoice 原生支持粤语（FunAudioLLM，arXiv:2407.04051），
Qwen3-ASR 家族的中文方言覆盖粤语（`docs/language-policy.zh.md`）。

## TTS 线

CosyVoice2 做流式合成：zero-shot 说话人 prompt 仅来自已授权参考音频
（`docs/safety-playbook.zh.md`），支持风格指令，分块流式让首音频延迟保持在
交互预算内。其 tokenizer 带原生 `yue` 与 `zh/en` / `en/zh` code-switch 语言
token（FunAudioLLM/CosyVoice `tokenizer.py`），粤语回答与混语片段无需单独的
方言模型即可合成。偏好调优为 SFT + DPO，UTMOS / NISQA 仅作离线配对标注
（`docs/reward-design.zh.md` 解释为何绝不作 RL 奖励）。

Higgs Audio v3（`bosonai/higgs-audio-v3-tts-4b`，Boson AI，Hugging Face model
card，2026）仅作研究/消融候选：对话表现力、zero-shot 克隆与内联情绪/韵律标签
值得与 CosyVoice2 对照测量，但 Boson Higgs Audio v3 Research and Non-Commercial
License 禁止生产使用，故生产线仍为 CosyVoice2（Apache-2.0）。

Qwen3-TTS-12Hz（`Qwen/Qwen3-TTS-12Hz-*`，QwenLM/Qwen3-TTS，arXiv:2601.15621，
2026）是本地 smoke 的合成器，也是 TTS A/B 对拍方：0.6B / 1.7B 开放权重
（Apache-2.0）、10 种语言、流式合成。其方言音色没有文档化的 yue 支持，
故不替代 CosyVoice2 合成粤语回复；smoke 的粤语回复以 Auto 语言选择合成，
只验证接线（`docs/smoke-test.zh.md`）。

## 端到端语音对话（S2S）

在公开基座 Qwen2.5-Omni（Qwen Team，arXiv:2503.20215，2025）上后训练。S2S 保留级联
ASR -> LLM -> TTS 路径丢掉的副语言上下文（语气、迟疑、barge-in）。它与
agent GRPO 配方共用训练（`hkvoiceagent/train/configs/grpo_agent.yaml`），必须在任务
成功率与 barge-in 恢复率上胜过级联才能替换任何级联层。今天 S2S 基座在纯文本
工具推理上更弱，这道门不可省。

## VAD 与判停

silero VAD 保持默认 VAD：声学判停、体积很小、漏斗各规模都能跑
（`docs/data-spec.zh.md`）。候选新增 Qwen-Audio-Jev（`QwenAudio/Qwen-Audio-Jev`，
arXiv:2610.21614，2026）：Qwen-Audio-3.1-Jev-Tiny 每 160 ms 对一个音频窗口返回
一次结构化判定，覆盖语义判停与滚动 SNR，可跑 CPU。它先进入 VAD 评测器与
A/B 对拍方（`docs/eval-metrics.zh.md`）；晋升默认以这些指标为门。权重保留
上游许可证，采用前过 license 门。

## 投机解码草稿

DFlash 与 Distil-Whisper 草稿，公开先行工作来自
[sgl-project/sglang-omni](https://github.com/sgl-project/sglang-omni)（Voxt）。
草稿是可选加速器：启用前逐层测接受率；接受率低于盈亏平衡点的草稿直接
停用，不再调参。

## 检查点与模型管理

每次完成的训练或优化任务登记一条检查点记录：检查点 id、基座模型、阶段、步数、数据版本、
评测门禁结果、产物路径与 SHA-256 摘要、状态。看板状态为 `superseded`、`kept`、
`promoted`、`smoke`。晋升要求 `docs/eval-metrics.zh.md` 的 eval gate 优于记录基线并
通过发布 checklist；金丝雀检查点在切片上运行到流量门通过。注册表保留当前晋升检查点与
历史晋升检查点，用于一步回滚（`docs/ops-runbook.zh.md`）。

模型管理是一张表，每个检查点一行：状态、基座与许可、用途、训练数据版本、评测证据、
局限、安全门、产物摘要、负责人 / 状态。smoke 检查点标注仅验证接线，不是质量门。
看板模型栏用这张模型管理表呈现检查点注册表，不再拆成卡片布局。

## 选型规则

- 任何更换（基座、量化、草稿）必须先优于记录的评测基线才能晋升；门在
  `docs/eval-metrics.zh.md`。
- 量化层逐语言验证：4bit 不得让方言 CER 回退超出约定预算。
- 已知缺口：分层路由阈值与草稿接受率盈亏点在首次实测前都是计划值。