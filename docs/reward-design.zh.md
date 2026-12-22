# 奖励设计：门控部分分 + 过程奖励

> English: [reward-design.md](reward-design.md)

两族奖励，一个原则：外层硬门、内层连续部分分，让 G=8 的 GRPO 组在全组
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

- 轨迹级：任务成功与多任务完成，来自六段 outcome（`voiceagent/harness/trajectory_schema.py`）。
- 过程级：每类步骤对照沙盒判定与还原参考轨迹评分；信用分配逐步进行，
  不是一个标量抹平整段 episode。
- 任务失败把 R 封顶在任何成功任务之下：过程分买不到成功，barge-in 加分
  绝不覆盖任务失败。

## TTS：为何 UTMOS / NISQA 不做奖励

MOS 预测器是带可利用盲区的代理模型；在线 RL 循环会找到它们。它们只在
离线为冻结的 DPO 偏好对打标，设最小分差并人工抽检。rollout 时不计算任何
TTS 奖励。

## 防 hacking 层

1. 打分前的阶段门（decode / align / langID）。
2. 语言门清零错语流利度。
3. 过程奖励封顶在任务成功之下。
4. 每个训练池做评测集污染检查（`voiceagent/data/synthetic_audio_quality_checks.py`）。
5. 奖励遥测：每条打分 rollout 发出其门、CER 与逐步分数；看板聚类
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

## 诚实缺口

权重（0.5 / 0.5、每步 0.1）与 CER 阈值是默认值，不是实测值。生产 RL 前
在校验集上校准：奖励必须对任务成功与转写质量单调排序；调到满足为止。