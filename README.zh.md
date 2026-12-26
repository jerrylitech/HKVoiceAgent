# HK Voice Agent

[![CI](https://github.com/jerrylitech/HKVoiceAgent/actions/workflows/ci.yml/badge.svg)](https://github.com/jerrylitech/HKVoiceAgent/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE) [![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)

[English](README.md) | 中文

**[Voice Agent](https://jerrylitech.github.io/#agent-voice) 的派生子项目：面向多语言（香港三语混听混说）语音 Agent 的开放生命周期。**

HK Voice Agent 把开放语音语料变成多语言语音助手。生命周期每个阶段都在本仓库提供脚本与配置，
运维以 telemetry 为本。产品域是香港三语对话：粤语（yue）、普通话（zh）、英语（en）
在同一轮话内自由混用（"三语 code-switching"），用用户期待的语言回答。场景族（日常、办公、
座舱）把硬性条件（噪声、barge-in 打断、多音区麦克风阵列、口音、多轮指代与歧义指令）
作为产品需求处理。座舱是三个场景族之一。

data -> model -> training -> inference -> harness -> eval -> safety -> ops

| 阶段 | 模块 | 技术栈 |
|---|---|---|
| 数据 | `hkvoiceagent/data/` | Ray Data 音频漏斗（解码 -> 16 kHz 单声道 -> silero VAD -> 切分 -> 强制对齐 -> langID -> 去重 -> SNR 过滤 -> 版本化发布），逐源 license 审计门，数据闭环飞轮，合成三防 QC |
| 模型 | `docs/model-selection.zh.md` | ASR：Qwen3-ASR 1.7B/0.6B（22 种汉语方言含粤语）、SenseVoice Small（yue / zh / en）、MOSS-Transcribe-Diarize、Whisper-large-v3 教师；TTS：CosyVoice2（生产；原生 `yue` 与 `zh/en` code-switch token）、Qwen3-TTS-12Hz（smoke + A/B）、Higgs Audio v3（仅研究）；S2S：Qwen2.5-Omni |
| 训练 | `hkvoiceagent/train/configs/` | SFT + 拒绝采样；ASR GRPO `R = gate(langID)*(1−CER)`；TTS SFT+DPO（UTMOS/NISQA 仅作离线偏好标注）；agent GRPO 轨迹级 + 过程奖励 |
| 推理 | `docs/inference-serving.zh.md` | SGLang-Omni MLX 端侧（Apple silicon）、vLLM / faster-whisper 服务端分层、流式部分提交、post-stop wait 指标 |
| Harness | `hkvoiceagent/harness/` | 带种子的场景模拟器（日常 / 办公 / 座舱场景族；噪声、barge-in、多音区）、三语 turn 生成 + 回答语言策略（yue / zh / en）、全双工会话管理器（话权策略、打断回退）、工具调用沙盒、六段轨迹 schema、热词偏置、说话人分离 ≤ 8 人 |
| 评测 | `hkvoiceagent/eval/` | WER/CER、混说 MER/SEAME、UTMOS/DNSMOS/NISQA/seed-tts-eval、RTF、任务成功率、工具调用准确率、barge-in 恢复率、post-stop wait、双工交互门、语言一致性门、污染检查 |
| 安全 | `docs/safety-playbook.zh.md` | 发布前红蓝对抗门：声音克隆授权、深伪滥用、音频提示注入、PII 脱敏、水印检查；本地优先隐私默认 |
| 运维 | `hkvoiceagent/telemetry/`、`deploy/` | OpenTelemetry、Prometheus、Grafana、SLO、金丝雀 + 回滚门、带标注 / 反馈 / SMOKE 标签的八阶段 smoke dashboard、本地反馈采集器、飞轮运营、坏例看板 |

发布前先过红蓝安全手册（`docs/safety-playbook.zh.md`）；金丝雀与回滚门随后落在运维。

## 快速开始

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
make funnel    # 音频漏斗跑 manifest：解码 -> 16 kHz 单声道 -> VAD -> 对齐 -> langID -> 去重 -> SNR -> 发布
make qc        # 合成批次三防 QC：防失真、防分布漂移、防答案污染
make flywheel  # 闭环飞轮跑在线日志：还原 -> 归因 -> 分层 -> 训练池
make sim       # 带种子场景事件（场景族：日常 / 办公 / 座舱）+ 六段轨迹（JSON；无音频）
make duplex    # 带种子全双工轨迹：打断、回退、backchannel 决策日志（JSON）
make trilingual  # 带种子三语 turn + 回答语言决策日志（yue / zh / en）
make plan      # 打印飞轮阶段图 + 五类挖掘信号
make smoke-deterministic  # 无下载 CPU smoke 链路 + 带标注 / 反馈标签的八阶段 dashboard
make smoke     # 小模型档：生成音频、运行链路、渲染 dashboard
make qa        # ruff check + format --check + mypy + pytest（仅 CPU，无网络）
```

`make test`、`make qa` 与 `make smoke-deterministic` 可在 CPU 上运行。测试套件覆盖音频漏斗、
合成 QC、飞轮、场景模拟器、smoke 链路、dashboard 遥测与反馈采集器。`make smoke` 增加小模型档。
模型训练、服务与语料级音频运行在生产启动时使用 `hkvoiceagent/train/configs/`、
`hkvoiceagent/telemetry/` 与 `deploy/`；CI 不运行任何训练或服务任务。

smoke runner 写出 `artifacts/smoke/dashboard.html`（带 ANNOTATION、FEEDBACK、PEOPLE、
SMOKE、DOCS 标签、示例账号登录、账号切换与按角色限制标签权限的账号菜单、本轮本地 smoke 实测遥测的八阶段标签页）；
FEEDBACK 标签提交到本地反馈采集器
（`python -m hkvoiceagent.harness.user_feedback_collector serve`，
`http://127.0.0.1:8788/feedback`）。已核验且同意的提交导出为数据增强候选。

## 设计文档

- `docs/engineering-challenges.zh.md` - 逐阶段项目难点与麻烦点、关键设计判断、
  人与AI分工、期望结果与验收条件
- `docs/data-spec.zh.md` - 音频漏斗、license 审计、数据闭环飞轮、合成 QC
- `docs/dataset-budget.zh.md` - 子集统计估算（小时、条数、内存、单条大小）与配比方法
- `docs/model-selection.zh.md` - ASR 分层、TTS 线、端到端语音对话（S2S）、投机解码草稿
- `docs/training-objectives.zh.md` - SFT / 拒绝采样 / GRPO / DPO 阶梯与消融
- `docs/reward-design.zh.md` - 门控部分分、过程奖励、防 hacking
- `docs/inference-serving.zh.md` - MLX 端侧 + 服务端分层、流式部分提交、卸载
- `docs/harness-sandbox.zh.md` - 场景模拟器（日常 / 办公 / 座舱场景族）、工具沙盒、轨迹 schema
- `docs/language-policy.zh.md` - 三语回答语言策略、粤语输出约定、一致性指标
- `docs/full-duplex.zh.md` - 编排层全双工：话权策略、打断回退、双工路线图
- `docs/eval-metrics.zh.md` - 指标定义、自动 vs 人工评分、污染检查
- `docs/smoke-test.zh.md` - 本地 smoke 链路：种子语料、两档、验收条件
- `docs/safety-playbook.zh.md` - 红蓝发布前门、隐私默认
- `docs/ops-runbook.zh.md` - SLO、金丝雀/回滚、飞轮运营、坏例挖掘与响应阶梯、反馈采集、上线前检查清单
- `docs/distributed.zh.md` - Ray / verl / vLLM 拓扑与规模测算（仅计划）

每篇文档都有英文对应版（`*.md`）。

## 消费者

暂无。场景模拟器是唯一负载来源；真正对外服务后，外部消费者将作为普通
OpenAI-compatible 客户端接入。

## 引用

- Shao, Z., et al. "DeepSeekMath: Pushing the Limits of Mathematical Reasoning in Open
  Language Models." arXiv:2402.03300 (2024)。组内相对优势（GRPO）支撑我们的门控组奖励
  （`docs/reward-design.zh.md`）。
- Amodei, D., et al. "Concrete Problems in AI Safety." arXiv:1606.06565 (2016)。
  reward-hacking 分类支撑叠加防 hacking 门（`docs/reward-design.zh.md`）。
- Sheng, G., et al. "HybridFlow: A Flexible and Efficient RLHF Framework."
  arXiv:2409.19256 (2024)。verl 的 rollout/trainer 解耦；异步 server 模式是候选拓扑而非
  默认（`docs/distributed.zh.md`）。
- Du, Z., et al. "CosyVoice 2: Scalable Streaming Speech Synthesis with Large Language
  Models." arXiv:2412.10117 (2024)。生产流式 TTS 线。
- Qwen Team. "Qwen2.5-Omni Technical Report." arXiv:2503.20215 (2025)。公开 S2S 基座。
- Qwen Team. "Qwen3-TTS." arXiv:2601.15621 (2026)。QwenLM/Qwen3-TTS；smoke 档
  合成器与 TTS A/B 对拍方。
- Boson AI. "Higgs Audio v3 TTS 4B." Hugging Face model card, 2026.
  https://huggingface.co/bosonai/higgs-audio-v3-tts-4b。研究/消融 TTS 候选，受 Boson
  Higgs Audio v3 Research and Non-Commercial License 约束；生产 TTS 仍为 CosyVoice2
  （`docs/model-selection.zh.md`、`docs/inference-serving.zh.md`）。
- SGLang Omni Team. "Voxt: streaming partial-commit speech-to-text." GitHub repository
  sgl-project/sglang-omni, 2026. https://github.com/sgl-project/sglang-omni。流式
  部分提交的公开先行工作：4 分 46 秒听写上 post-stop wait 从 32.3s 降到 2.6s（方法见
  Voxt `docs/eval.md`），以及 DFlash / Distil-Whisper 投机草稿
  （`docs/inference-serving.zh.md`）。
- Défossez, A., et al. "Moshi: a speech-text foundation model for real-time dialogue."
  arXiv:2410.00037 (2024)。时分复用全双工流，支撑第 2 层原生双工路线图
  （`docs/full-duplex.zh.md`）。
- OpenAI. "Introducing GPT-Live-1.2." OpenAI 公告, 2026.
  https://openai.com/index/introducing-gpt-live-1-2/。原生全双工语音的公开产品
  参照：句中打断、backchannel 与 `speech_eagerness` 节奏旋钮，我们的策略与之
  对应（`docs/full-duplex.zh.md`）。
- Lee, T., et al. "WenetSpeech-Yue: A Large-Scale Cantonese Speech Corpus."
  arXiv:2509.03959 (2025)。yue 侧的粤语数据脉络（`docs/language-policy.zh.md`）。
- Fung, P., et al. "CantoMap: a Cantonese MapTask Corpus." LREC 2020.
  https://aclanthology.org/2020.lrec-1.355/。香港粤英 code-switching 任务对话，
  场景族所镜像的交互形态（`docs/language-policy.zh.md`）。
- Chu, K. K. W., et al. "An Investigation of Modeling Units for Mandarin-English
  Code-Switching Speech Recognition Using Transformer." arXiv:1811.00241 (2018)。
  分段级 code-switching 标注，回答语言策略所读取的形态（`docs/language-policy.zh.md`）。

## 许可证

MIT——见 [LICENSE](LICENSE)。引用的模型权重各自保留其原有许可证
（见 `docs/model-selection.zh.md`）。
