# 语言策略：香港三语混听混说

> English: [language-policy.md](language-policy.md)

产品定位是多语言语音 agent：面向香港三语对话——粤语（yue）、普通话（zh）、
英语（en）在同一轮话内自由混用（"三语 code-switching"）。两个能力必须同时
成立——混听（对整句做分段语言识别）和混说（用正确的语言回答，并在必要处
保留用户的语码转换模式）。座舱只是若干场景族之一
（`hkvoiceagent/harness/scenario_simulator.py`）；语言契约才是产品范围。

## 回答语言决策

决策层是确定性的，位于检测之后（`hkvoiceagent/harness/response_language_policy.py`）：

```
优先级：用户显式指定 > 本轮主导语言 > 香港默认
默认值：yue          # 本轮没有任何可用信号时的香港回退
平局规则：yue > zh > en   # 时长平局按固定语种顺序裁决
```

- **显式指定**（"用粤语答"、"reply in English"）：用户点名语言时，
  只要 `override_wins` 开启就以用户为准。超出三语清单的指定即使会被
  忽略也一律抛错。
- **镜像**：回答跟随本轮说话时长占比最高的语言；没有时长的轮次退化为
  按段数统计。混说轮因此按主导语言回答，而不是按第一个语段。
- **默认**：空轮次或无标签轮次回退 `yue`。这是香港产品默认值，不是普适
  规则；其他地区改一个 policy 字段即可。

检测留在上游：语段级 langID 由音频漏斗产出（docs/data-spec.md），本模块
只读标签。回答语言决策从不接触音频。

## 粤语输出约定

决策为 `yue` 的回答使用繁体白话文书写——这是香港用户在聊天与语音 UI 中
期待的书写形式。`zh` 回答使用标准书面中文；`en` 回答使用英语。混说轮次
可以只用主导语言回答；当回答计划保留语码转换（见下）时，回答的每个语段
沿用对应用户语段的语言。

## 一致性指标

对回答语言决策日志计算三个比率（`hkvoiceagent/eval/language_consistency_metrics.py`），
全部是对已记录决策的纯算术——从不采信模型自述：

| 指标 | 问题 | 判定范围 |
| --- | --- | --- |
| 回答语言准确率 | 回答说的是否是策略决定的语言？ | 全部轮次 |
| 语码转换保留率 | 混说轮的回答计划是否保留各语段语言？ | 仅混说轮 |
| 语言混淆率 | 单语轮是否被用另一种语言回答？ | 仅单语轮 |

混说轮与单语轮分开判定，让每个比率都有意义：混说轮由保留率判定，
单语轮由混淆率判定，准确率覆盖两者。空集返回安全值（保留率 1.0、
混淆率 0.0），仅当日志确实无内容可判时。

## 奖励

```
R = 0.5 * 回答语言准确率 + 0.3 * 语码转换保留率
    + 0.2 * (1 - 语言混淆率)
```

三个输入都来自决策日志，策略无法靠自我叙述刷奖励（docs/reward-design.md）。
与 ASR 奖励中错语种流畅度记零同理，错语种回答在这里失分。

## 发布门

语言一致性门纳入发布评测（docs/eval-metrics.md）：回答语言准确率与语言
混淆率是 rubric 有界发布门（准确率高于阈值、混淆率低于阈值），语码转换
保留率按场景族监控。具体阈值在验证集上标定，此处不做猜测。

## 诚实的差距

- 三语混说的语段级 langID 质量目前依赖漏斗阶段门；真正的 code-switching
  ASR 评测（SEAME 式）是缺失的测量环节。
- 默认 yue 与平局顺序是产品选择而非学习行为；默认值不同的地区只需改
  一个 policy 字段。
- 粤语拼音（Jyutping、"Chinglish" 拼法）不在当前清单内：三个语种，
  暂不处理罗马化。

## 公开参考

- Lee, T., et al. "WenetSpeech-Yue: A Large-Scale Cantonese Speech Corpus."
  arXiv:2509.03959 (2025). 补齐本策略 yue 侧所需数据的粤语语料。
- Fung, P., et al. "CantoMap: a Cantonese MapTask Corpus." LREC 2020
  （aclanthology.org/2020.lrec-1.355）。香港粤英 code-switching 任务对话——
  场景族所镜像的交互形态。
- Chu, K. K. W., et al. "An Investigation of Modeling Units for Mandarin-English
  Code-Switching Speech Recognition Using Transformer." arXiv:1811.00241 (2018).
  Code-switching ASR 建模单元：本策略读取的分段标注即此思路。
- SEAME：普通话-英语 code-switching 语料与评测协议，本页保留率/混淆率
  划分是其指标族在三语情形下的简化。
- SenseVoice（FunAudioLLM）：支持粤语的多语种理解模型（arXiv:2407.04051）
  ——漏斗 langID 阶段的候选骨干。
