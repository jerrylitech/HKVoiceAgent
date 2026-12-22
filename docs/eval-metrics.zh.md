# 评测指标

> English: [eval-metrics.md](eval-metrics.md)

任何晋升（基座、量化、目标、草稿）都必须在门控套件上优于记录基线。指标
分为自动算术与人工评分两部分；任何单一部分都不能独自晋升模型。

## 识别

| 指标 | 定义 | 位置 |
|---|---|---|
| WER | 词级编辑距离 / 参考词数 | `voiceagent/eval/speech_metrics.py:wer` |
| CER | 字符级，忽略空白 | `voiceagent/eval/speech_metrics.py:cer` |
| MER | code-switch 混合单位：CJK 按字、拉丁按词 | `voiceagent/eval/speech_metrics.py:mer`（明示近似） |
| SEAME | SEAME 语料上的官方 code-switch 打分器 | 计划：外部打分器，榜单权威 |

方言切片（Qwen3-ASR 族的 22 种中文方言）逐片上报，绝不被平均抹掉；口音
切片来自 Common Voice。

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
  `voiceagent/eval/speech_metrics.py:post_stop_wait` 计算。一等指标、有告警，绝不埋进
  平均值。

## 自动 vs 人工评分

自动门跑每个候选。人工评分（盲测 A/B、自然度、打断处理、澄清恰当性）跑
晋升切片：标注期抽检 5% DPO 配对，发布前跑固定 200 episode 座舱套件。
自动增益与人工偏好不一致时阻断晋升，并开坏例聚类。

## 污染检查

每个训练池经 `voiceagent/data/synthetic_audio_quality_checks.py` 对评测套件做答案污染检查（8-gram 重叠
<= 0.2）。评测转写哈希进随发布钉住的黑名单；触门的池隔离，飞轮记录产生
它的挖掘信号。

## 诚实缺口

- 此处 MER 是近似；榜单口径以官方 SEAME 打分器为权威。
- 200 episode 人工套件与基线文件是计划产物；首次实测时记录。