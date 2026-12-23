# 数据集预算：子集统计与配比

> English: [dataset-budget.md](dataset-budget.md)

本文档给出每个语料子集的统计估算（小时、条数、内存、token、单条大小），并定义训练
池的数据配比方法。小时数取自 `hkvoiceagent/data/sources.yaml`；由此派生的数字都是
规划估算，首次漏斗运行后以真实计数替换（`docs/data-spec.md`，每阶段写入
kept/dropped/hours 计数）。机器可读版本：`data/dataset-budget.yaml`。

## 单位与换算

- 1 小时 16 kHz 单声道音频 = 3600 s；int16 PCM 32 KB/s = 115 MB/h；
  float32 内存态 64 KB/s = 230 MB/h。
- 训练规模以小时与条数计量；token 只统计转写与轨迹文本，音频不算 token。
  单条转写均值 ~25 token（规划值）。
- 单条时长规划均值 8 s -> 450 条 / 小时。

## 子集统计（许可证门控的语料规模）

| 子集 | 语言 | 小时 | 条数（估） | int16 内存（估） | 转写 token（估） | 许可证 |
|---|---|---|---|---|---|---|
| wenetspeech | zh | 10000 | 4.5e6 | 1.15 TB | 1.1e8 | pending |
| wenetspeech_yue | yue | 12000 | 5.4e6 | 1.38 TB | 1.4e8 | pending |
| gigaspeech | en | 10000 | 4.5e6 | 1.15 TB | 1.1e8 | audited |
| common_voice | zh / en / yue / ja / ko | 2000 | 9.0e5 | 230 GB | 2.3e7 | audited |
| librispeech | en | 960 | 4.3e5 | 110 GB | 1.1e7 | audited |
| seame | zh + en 混说 | 150 | 6.8e4 | 17 GB | 1.7e6 | pending |
| aishell3 | zh | 85 | 3.8e4 | 9.8 GB | 9.6e5 | audited |
| cantomap | yue + en 混说 | 20 | 9.0e3 | 2.3 GB | 2.3e5 | pending |
| **合计** | | **35215** | **~1.6e7** | **~4.1 TB** | **~4e8** | |

audited 小计 13045 h（gigaspeech、common_voice、librispeech、aishell3）；
pending 小计 22170 h，逐条来源条款清审前永不进入 release
（`docs/data-spec.md` 许可证审计门）。漏斗保留率规划值 60-70%（VAD / 对齐 /
去重 / SNR 之后）-> 保留 2.1-2.5e4 h。

混说现实：真实混说音频只有 170 h，且只覆盖两对（seame 150 h 普英 + cantomap
20 h 粤英）；普粤与三语普粤英没有任何真实语料。训练切片由合成（CosyVoice2
原生混说 token）与过采样补齐，两者都过门控（`docs/data-spec.md` 合成 QC）。
切片按对子拆配额，没有真实语料的对子不靠碰运气：

| 对子 | 占混说切片 | 真实锚点 | 补齐方式 |
|---|---|---|---|
| 粤英 yue-en | 30% | cantomap 20 h | 合成 + 过采样 |
| 普粤 zh-yue | 25% | 无 | 合成 + 过采样 |
| 普粤英 yue-zh-en（三语） | 25% | 无 | 合成 + 过采样 |
| 普英 zh-en | 20% | seame 150 h | 合成 + 过采样 |

## 单条大小画像（漏斗后的语音条目）

| 字段 | 取值 |
|---|---|
| 时长 | 2-30 s（VAD 切分），均值 8 s，p95 20 s |
| 波形 int16 落盘 | 32 KB/s -> 均值 256 KB，最大 960 KB |
| 波形 float32 内存态 | 64 KB/s -> 均值 512 KB |
| 转写 | 均值 25 token（10-40 区间），文本 ~2 KB |
| manifest 行 | ~1 KB + 词级时间戳（~5 KB） |

TTS 行的波形画像相同，另带参考转写相似度元数据；Agent 轨迹用
`hkvoiceagent/harness/trajectory_schema.py`（单个多轮 episode ~10-50 KB）。

## 评测池（永不进训练）

| 套件 | 规模 | 角色 |
|---|---|---|
| 场景族套件 | 200 episodes（固定） | 发布门、人评（`docs/eval-metrics.md`） |
| seame | 留出切分 | 混说 MER，官方评分器权威 |
| common_voice 口音切片 | 留出 | 分切片识别，永不平均 |
| 种子场景音频 | harness 种子 | VAD / 判停参考真值 |

## 数据配比

小时占比是单个 SFT epoch 的口径；切片内部按温度 p ∝ h^0.5 采样，避免
12000 h 语料淹没 85 h 语料。以下为起始值；首次实测与消融替换。

1. **语言切片占比（小时）：** yue 35% / zh 30% / en 25% / 混说 10%。
   产品优先级是粤语优先的三语；yue 与混说野生数据稀缺，设显式下限。混说
   切片按对子拆开（占切片：粤英 30% / 普粤 25% / 普粤英 25% / 普英 20%），
   因为产品要求一轮内三语自由混用；没有真实语料的对子走合成补齐，绝不
   静默缺位。
2. **合成上限：** 合成或增广小时不超过任何切片的 40%，且每批过合成 QC 三防
   （相似度 >= 0.85、KL <= 0.15、8-gram 重叠 <= 0.2，
   `hkvoiceagent/data/synthetic_audio_quality_checks.py`）。增广条目保留参考
   转写或过门控的改写。
3. **场景族占比：** 带条件标注小时中 日常 40% / 办公 30% / 座舱 30%；
   长尾条件（噪声、barge-in、多音区、口音、指代、歧义指令）按族跟踪配额
   （`docs/data-spec.md` 长尾覆盖目标）。
4. **分层权重（Agent 轨迹）：** 人审 1.0 / 自动归因 0.3 / 待修 0.0（修复道，
   绝不原样训练）。五类挖掘信号分别计数，回归可回溯到挖掘规则。
5. **难例加权：** 挖出的人审 episode 以 2x 采样权重训练一个周期，之后回落 1x
   （`docs/ops-runbook.md` 难例响应阶梯）。
6. **任务侧配比：** 六段式场景 1:1:1:1:1:1 平衡；工具调用任务对多音区与多轮
   指代过采样到上述配额下限。
7. **污染门优先于一切配比：** 对评测套件的 8-gram 答案污染重叠 <= 0.2；触门的
   池先隔离再谈重新加权。

## 已知缺口

- 小时数是声明的语料规模，不是实测音频；VAD 与切分可让条数偏差 2x。首次漏斗
  运行钉死实际值。
- 单条 25 token 均值与 60-70% 保留率是规划值；尚无语料走过漏斗。
- 切片占比是起始消融点。混说 10% 依赖合成过 QC；各对子的回落不均——普英、
  粤英可回落到真实音频（seame / cantomap）加合法最大过采样，普粤、普粤英
  则完全没有真实回落。任何对子缺口按对子记入 release manifest。
