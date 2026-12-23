# 数据规范

> English: [data-spec.md](data-spec.md)

HK Voice Agent 由两套数据系统供给：开放语料音频漏斗与在线日志闭环飞轮。两者都写
版本化发布；任何未版本化的数据池都不进入训练。

## 音频漏斗（Ray Data）

各阶段以 `map_batches` 算子运行，逐阶段并发：

1. **decode** - 容器解码为 PCM；损坏文件丢弃并计数。
2. **resample** - 16 kHz 单声道，响度归一。训练与推理共用这一个输入采样率；
   其他采样率的来源只在此处重采样一次，下游不再重采样。
3. **VAD** - silero VAD 提取语音区间（声学判停，默认）；纯音乐与静音丢弃。
   Qwen-Audio-Jev-Tiny 是候选的语义判停实现，同时作 VAD 评测器
   （`docs/eval-metrics.zh.md`）；两者走同一个 `vad` callable 签名
   （`hkvoiceagent/data/audio_funnel.py`）。
4. **segment** - 在 VAD 边界切成 2-30 s 语句。
5. **align** - whisperX / MFA 强制对齐；没有可信词级时间戳的片段隔离，
   不静默保留。
6. **langID** - 逐片段语言标注，覆盖三语清单（yue / zh / en）；混合片段进
   code-switch 池，不误标为单语（`docs/language-policy.zh.md`）。
7. **dedup** - 音频精确 SHA-256，再转写 MinHash LSH（0.8）。
8. **SNR filter** - 估计 SNR 低于来源下限的丢弃。
9. **release** - 版本化 manifest + Parquet 视图；每阶段写 kept/dropped/小时
   计数，公开数字可复算。

## license 审计门

`hkvoiceagent/data/sources.yaml` 列出每个准入语料的 license、状态与用途。
`license_status: pending` 的来源绝不进入发布。原始音频不再分发；发布只含
manifest 与派生特征。WenetSpeech 音频条款需按片段来源逐一审查后才翻门。
yue / code-switching 语料（WenetSpeech-Yue、CantoMap、SEAME）走同一道门：
香港三语数据稀缺所以它们有用，但只有逐片段条款过审后才准入。

## 数据闭环飞轮

`hkvoiceagent/data/online_log_feedback_loop.py` 端到端处理闭环（`--dry-run` 打印阶段图）：

在线日志 -> 轨迹还原 -> 失败归因 -> 质量分层过滤 -> 训练 -> 评测 ->
金丝雀发布 -> 回到在线日志。

五类挖掘信号：**失败任务**、**复杂任务**（多轮、多工具、多音区）、
**低置信样本**、**显式用户纠正**、**隐式负反馈**（重复、改述、响应后立即
中止）。分层：gold（工程师复核）参与训练并校准奖励；silver（自动归因）
降权训练；bronze 隔离。任何日志进入飞轮前先做 PII 脱敏
（`docs/safety-playbook.zh.md`）。

## 合成 QC：三防

`hkvoiceagent/data/synthetic_audio_quality_checks.py` 对每个合成 / 增广批次设门：

| 防 | 检查 | 界限 |
|---|---|---|
| 防失真 | 转写与参考的编辑相似度 | >= 0.85（收紧时 <= max） |
| 防分布漂移 | 时长分桶 + langID 直方图相对发布的 KL | 各 <= 0.15 |
| 防答案污染 | 与评测池的 8-gram 重叠 | <= 0.2 |

长尾覆盖目标：场景噪声、barge-in / 打断、多音区拾音、口音、多轮指代、
歧义指令、三语 code-switching（一轮内 yue / zh / en 语段混用）。合成用
CosyVoice2 线（原生 `yue` 与 `zh/en` code-switch token）；增广片段保留参考
转写或经门控的改写，绝不自由重写。语段级 langID 标注遵循三语清单
（`docs/language-policy.zh.md`）。

## 样本 schema

一行 manifest：`id`、`source`、`audio_path`、`duration_s`、`sample_rate`、
`lang`、`transcript`、`alignment`（词级时间戳）、`snr_db`、`zone`、
`noise_profile`、`license_ref`、`release_version`。轨迹池改用
`hkvoiceagent/harness/trajectory_schema.py`。SFT / RL 视图由发布生成，绝不手改。

## 已知缺口

- 漏斗已定规范、尚未在语料规模上执行；计数与阈值是首次运行必须对照上报
  的契约。
- 无干净参考的 SNR 估计是启发式；下限在首次发布前按来源用试听样本校准。