# 分布式架构与规模测算

> English: [distributed.md](distributed.md)

**仅计划：本文档没有任何内容被执行过。** 以下拓扑与测算是生产启动必须
验证的契约；每个数字都是带假设的估计。

## 拓扑

```
Ray 集群
  head：GCS + dashboard + job driver
  cpu worker：Ray Data 音频漏斗（decode/VAD/align/langID/dedup/SNR）
  gpu worker：verl actor / ref / rollout
                     |  权重同步（verl 原生）
沙盒池 <-- HTTP fan-out --> vLLM rollout（TP2）
N x tool-sandbox 副本         服务：vLLM / faster-whisper 分层
遥测：OTel -> Prometheus / Grafana；pushgateway（训练）
端侧：SGLang-Omni MLX 跑在 Apple silicon（集群之外）
```

控制面与数据面解耦：verl 调度训练与 rollout 生命周期（控制），音频批次、
轨迹与权重 blob 走 Ray object store / HTTP（数据）。沙盒副本独立于 GPU
扩缩，因为决定 episode 吞吐的是工具验证，不是 GPU。

## 并行轴

| 阶段 | 框架 | 轴 | 配置 |
|---|---|---|---|
| 音频漏斗 | Ray Data map_batches | 逐 stage actor 并发 | data-spec |
| ASR SFT / GRPO | verl FSDP | shard DP + rollout TP2 | sft_asr / grpo_asr |
| TTS SFT + DPO | ms-swift | DP + 梯度累积 | dpo_tts |
| agent GRPO | verl FSDP | DP + rollout TP2 + 沙盒副本 | grpo_agent |
| 服务 | vLLM / faster-whisper | 逐层 TP / 副本 | inference-serving |

## 规模测算（估计，假设明示）

| 负载 | 体量 | 假设 | 估计 |
|---|---|---|---|
| 漏斗一遍 | 1 万小时音频 | 单 CPU worker 20x 实时，64 worker | 约 8 h 墙钟 |
| ASR SFT | 约 2000 万语句、约 2B token | 8x H100，2 epoch | 约 2 天 |
| ASR GRPO 单步 | 64 prompt x G=8 = 512 rollout | decode 受限，TP2 | 每步分钟级 |
| agent GRPO 单步 | 512 episode x <=8 轮 | 沙盒 p95 200 ms，4 副本 | 沙盒受限 |
| TTS DPO | 5 万配对 | 8x H100，1 epoch | 小时级 |

MiMo-V2.6 报告（[arXiv:2610.11959](https://arxiv.org/abs/2610.11959)）的
异步 RL 拓扑——rollout 与 trainer 解耦、policy lag 有界——在同步单步变为
沙盒受限后是候选，不是默认。

## 失败模式

- Ray head 重启：GCS 容错，或成文的重启 runbook。
- 音频批次撑爆 object store：提高 object_store_memory、降逐 stage 并发；
  溢出风险是音频张量，不是文本。
- 沙盒落后者：单调用 timeout 约束尾部；先扩副本，再扩 Ray worker。
- 权重同步停摆：verl 原生同步；checkpoint 恢复是兜底。

## 诚实缺口

以上全部估计是算术，不是实测。首次 smoke 运行在任何扩容决策前用实测
数字替换每个估计。