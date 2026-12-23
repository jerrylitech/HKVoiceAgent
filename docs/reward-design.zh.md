# 奖励设计：门控部分分 + 过程奖励

> English: [reward-design.md](reward-design.md)

四族奖励，一个原则：外层硬门、内层连续部分分，让 G=8 的 GRPO 组在全组
不完美时仍保有组内方差。零方差意味着零 advantage、零梯度——本设计就是
为避开这个失败模式而存在。

## ASR 奖励

```
R = gate(langID) * (1 - CER)
阶段门：decode -> align -> langID，全部先于打分
```

- decode 或对齐失败的 rollout 记 0：畸形音频路径绝不拿分。
- 语言错误无论 CER 多低都记 0：用错误语言流利转写是这里的经典 hack。
- 门内 CER 给连续分：两条不完美转写仍可排序，组内产生可用的 advantage
  序。

## 语音 Agent 奖励

```
R = 0.5 * R_trajectory + 0.5 * R_process + min(bonus, 0.1) * barge_in_recovered
R_process = 0.1 * (planning + tool_selection + parameter_generation
                   + execution_judgment + error_recovery)
```

- 轨迹级：任务成功与多任务完成，来自六段 outcome（`hkvoiceagent/harness/trajectory_schema.py`）。
- 过程级：每类步骤对照沙盒判定与还原参考轨迹评分；信用分配逐步进行，
  不是一个标量抹平整段 episode。
- 任务失败把 R 封顶在任何成功任务之下：过程分买不到成功，barge-in 加分
  绝不覆盖任务失败。

## 双工交互奖励（全双工 episode）

```
R = 0.5 * interruption_correctness + 0.3 * double_talk_resolution
    + 0.2 * backchannel_coverage
```

- 三项输入都是 [0, 1] 内的比率，由 `hkvoiceagent/eval/duplex_interaction_metrics.py`
  从双工事件日志算出（docs/full-duplex.zh.md）——由 harness 打分，绝不让
  agent 自报。
- interruption correctness 把时序门（在 `yield_deadline_s` 内让出）与回退
  记账（只丢弃未提交尾部）捆在一起：快但丢转写的停止不得分。
- backchannel coverage 奖励的是回应机会，不是多发声；话痨策略在晋升时被
  人工 rubric 封住。

## 三语一致性奖励

```
R = 0.5 * 回答语言准确率 + 0.3 * 语码转换保留率
    + 0.2 * (1 - 语言混淆率)
```

- 三项输入都是 [0, 1] 内的比率，由 `hkvoiceagent/eval/language_consistency_metrics.py`
  从回答语言决策日志算出（docs/language-policy.zh.md）——对已记录决策打分，
  绝不采信模型自述"我本来想用哪种语言"。
- 混淆率以补数进入：把粤语轮用英语回答是需要扣掉的错误，不是加分项。
- 混说轮按保留率判定（回答计划保留各语段语言），单语轮按混淆率判定；
  准确率覆盖两者——回避混说的策略刷不到保留率的分。

## TTS：为何 UTMOS / NISQA 不做奖励

MOS 预测器是带可利用盲区的代理模型；在线 RL 循环会找到它们。它们只在
离线为冻结的 DPO 偏好对打标，设最小分差并人工抽检。rollout 时不计算任何
TTS 奖励。

## 防 hacking 层

1. 打分前的阶段门（decode / align / langID）。
2. 语言门清零错语流利度。
3. 过程奖励封顶在任务成功之下。
4. 每个训练池做评测集污染检查（`hkvoiceagent/data/synthetic_audio_quality_checks.py`）。
5. 双工奖励由 harness 侧事件日志打分，绝不采信 agent 自报：日志由会话
   管理器产生或从录音还原，策略无法给自己叙述打断。三语一致性奖励同理：
   它读回答语言决策日志，不读模型对自己语言选择的陈述。
6. 奖励遥测：每条打分 rollout 发出其门、CER 与逐步分数；看板聚类
   高奖励失败的可疑样本。

## 公开引用

- Shao, Z., et al. "DeepSeekMath: Pushing the Limits of Mathematical Reasoning
  in Open Language Models." arXiv:2402.03300 (2024)。组内相对优势：我们的
  逐步过程奖励以同样方式分解轨迹。
- Amodei, D., et al. "Concrete Problems in AI Safety." arXiv:1606.06565 (2016)。
  reward hacking 与负面副作用：上述叠加门。
- Sheng, G., et al. "HybridFlow: A Flexible and Efficient RLHF Framework."
  arXiv:2409.19256 (2024)。verl 的 rollout/trainer 解耦；异步拓扑是候选
  （`docs/distributed.zh.md`）。

我们保留的差异：不做奖励重归一化，先同步 rollout。

## 已知缺口

权重（0.5 / 0.5、每步 0.1）与 CER 阈值是默认值，不是实测值。生产 RL 前
在校验集上校准：奖励必须对任务成功与转写质量单调排序；调到满足为止。