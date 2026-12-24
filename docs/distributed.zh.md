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

## 预设 GPU 集群与负载落点

`deploy/infra-baseline.yaml` 规定了统一的 8 台物理机基线（256 vCPU / 1 TiB CPU 池 + 16× H100 训练池 + 16× H100 推理池），`deploy/ray/cluster.yaml` 按节点标签将 KubeRay 池映射到对应物理池：

| 物理节点池 | 服务器数 | 单台规格 | 总资源 | 网络与存储 |
|---|---|---|---|---|
| `cpu-pool` | 4 | 64 vCPU / 256 GiB / 0 GPU | 256 vCPU / 1 TiB | 25GbE；2 TB NVMe |
| `gpu-train-pool` | 2 | 96 vCPU / 800 GiB / 8× H100-80G | 192 vCPU / 1.6 TiB / 16× H100 | 200G+ IB/RoCE + NVLink；>= 20 TB 共享存储 |
| `gpu-serve-pool` | 2 | 64 vCPU / 512 GiB / 8× H100-80G | 128 vCPU / 1 TiB / 16× H100 | 25GbE+；共享只读模型权重盘 |

预设集群包含用于控制、漏斗、沙盒与遥测的 CPU 节点组，以及用于训练与服务的 GPU 节点组：

| 池 | Kubernetes 落点 | 单节点 CPU / 内存 | GPU | 副本 |
|---|---|---|---|---|
| head | CPU 节点组 | 8 CPU / 32 GiB | 无 | 1 |
| cpu-workers | CPU 节点组，Ray Data 音频漏斗 | 16 CPU / 64 GiB | 无 | 2-16 |
| gpu-workers | GPU 节点组，verl actor / ref / rollout | 96 CPU / 800 GiB | 8x H100-80G（`nvidia.com/gpu`） | 单任务 1-2 节点 |
| serving | 推理 GPU 节点组 | 32 CPU / 256 GiB | 单副本 4-8 H100 | ASR 6 GPU，TTS 4 GPU，S2S 候选 8 GPU |
| sandbox | CPU 节点组，Compose 或 Kubernetes | 单副本 4 CPU / 8 GiB | 无 | 模拟器 1，tool-sandbox 4 |

| 负载 | 运行时 / 镜像 | 落点 | GPU 分配 | 扩缩规则 |
|---|---|---|---|---|
| 数据漏斗 | Ray Data `map_batches` | cpu-workers | 无 GPU | 按队列自动扩缩 |
| ASR SFT / RFT | verl FSDP | gpu-workers，整节点 | 1 节点 = 8 H100 | 整组申请 8 GPU |
| ASR / Agent RL | verl GRPO + vLLM rollout | gpu-workers | 2 节点 = 16 H100 | 整节点分配 |
| TTS DPO | verl DPO | gpu-workers | 1 节点 = 8 H100 | 整节点分配 |
| 服务 | vLLM ASR / TTS / S2S | 推理 GPU 节点组 | 单副本 4-8 H100 | 与训练隔离 |
| 模拟器与工具沙盒 | Docker `venv-sim` / `tool-sandbox` | CPU 沙盒池 | 无 GPU | 按 HTTP 队列扩副本 |
| 端侧设备推理 | 设备端 MLX | 集群之外 | 无集群 GPU | 随应用更新发布 |
| 遥测 | OTel / Prometheus / Grafana | CPU 节点组 | 无 GPU | 固定小规模 |

训练与服务 Pod 申请 `nvidia.com/gpu`，固定在 GPU 节点组；漏斗、模拟器、tool-sandbox
与遥测 Pod 只申请 CPU 与内存。工具沙盒通过 HTTP 访问，不占 GPU 配额，因此可以独立于
训练与服务扩缩。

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

rollout 与 trainer 解耦、policy lag 有界的异步拓扑（verl 异步 server 模式；
Sheng et al.，arXiv:2409.19256，2024）在同步单步变为沙盒受限后是候选，
不是默认。

## 失败模式

- Ray head 重启：GCS 容错，或成文的重启 runbook。
- 音频批次撑爆 object store：提高 object_store_memory、降逐 stage 并发；
  溢出风险是音频张量，不是文本。
- 沙盒落后者：单调用 timeout 约束尾部；先扩副本，再扩 Ray worker。
- 权重同步停摆：verl 原生同步；checkpoint 恢复是兜底。

## 已知缺口

以上全部估计是算术，不是实测。首次 smoke 运行在任何扩容决策前用实测
数字替换每个估计。