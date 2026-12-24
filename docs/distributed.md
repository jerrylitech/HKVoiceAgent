# Distributed architecture and sizing

> 中文版: [distributed.zh.md](distributed.zh.md)

**Plan-only: nothing in this document has been executed.** The topology and
sizing below are the contract the production kickoff must validate; every
number is an estimate with its assumption stated.

## Topology

```
Ray cluster
  head: GCS + dashboard + job driver
  cpu workers: Ray Data audio funnel (decode/VAD/align/langID/dedup/SNR)
  gpu workers: verl actor / ref / rollout
                     |  weight sync (verl native)
sandbox pool <-- HTTP fan-out --> vLLM rollout (TP2)
N x tool-sandbox replicas         serving: vLLM / faster-whisper tiers
telemetry: OTel -> Prometheus / Grafana; pushgateway (train)
edge: SGLang-Omni MLX on Apple silicon (outside the cluster)
```

Control and data planes are decoupled: verl schedules training and rollout
lifecycle (control), while audio batches, trajectories and weight blobs move
over Ray object store / HTTP (data). Sandbox replicas scale independently of
GPUs because tool verification, not the GPU, sets episode throughput.

## Preset GPU cluster and workload placement

`deploy/infra-baseline.yaml` pins the shared 8-server physical cluster baseline (256 vCPU / 1 TiB CPU pool + 16x H100 training pool + 16x H100 serving pool), and `deploy/ray/cluster.yaml` maps KubeRay pools onto those node labels:

| Physical pool | Nodes | Per-node spec | Total pool | Network / storage |
|---|---|---|---|---|
| `cpu-pool` | 4 | 64 vCPU / 256 GiB / 0 GPU | 256 vCPU / 1 TiB | 25GbE; 2 TB NVMe |
| `gpu-train-pool` | 2 | 96 vCPU / 800 GiB / 8x H100-80G | 192 vCPU / 1.6 TiB / 16x H100 | 200G+ IB/RoCE + NVLink; >= 20 TB shared |
| `gpu-serve-pool` | 2 | 64 vCPU / 512 GiB / 8x H100-80G | 128 vCPU / 1 TiB / 16x H100 | 25GbE+; shared read-only weights |

The preset cluster has a CPU node group for control, funnel, sandbox and
telemetry, and a GPU node group for training and serving:

| Pool | Kubernetes placement | CPU / memory per node | GPU | Replicas |
|---|---|---|---|---|
| head | CPU node group | 8 CPU / 32 GiB | none | 1 |
| cpu-workers | CPU node group, Ray Data audio funnel | 16 CPU / 64 GiB | none | 2-16 |
| gpu-workers | GPU node group, verl actor / ref / rollout | 96 CPU / 800 GiB | 8x H100-80G (`nvidia.com/gpu`) | 1-2 nodes per job |
| serving | serving GPU node group | 32 CPU / 256 GiB | 4-8 H100 per replica | ASR 6 GPU, TTS 4 GPU, S2S candidate 8 GPU |
| sandbox | CPU node group, Compose or Kubernetes | 4 CPU / 8 GiB per replica | none | simulator 1, tool-sandbox 4 |

| Workload | Runtime / image | Placement | GPU allocation | Scaling rule |
|---|---|---|---|---|
| Data funnel | Ray Data `map_batches` | cpu-workers | no GPU | autoscaled by queue |
| ASR SFT / RFT | verl FSDP | gpu-workers, one whole node | 1 node = 8 H100 | gang allocate 8 GPUs |
| ASR / agent RL | verl GRPO + vLLM rollout | gpu-workers | 2 nodes = 16 H100 | whole-node allocation |
| TTS DPO | verl DPO | gpu-workers | 1 node = 8 H100 | whole-node allocation |
| Serving | vLLM ASR / TTS / S2S | serving GPU node group | 4-8 H100 per replica | separate from training |
| Simulator and tool sandbox | Docker `venv-sim` / `tool-sandbox` | CPU sandbox pool | no GPU | scale replicas by HTTP queue |
| Edge on-device inference | MLX on device | outside cluster | no cluster GPU | shipped via app update |
| Telemetry | OTel / Prometheus / Grafana | CPU node group | no GPU | fixed small footprint |

Training and serving pods request `nvidia.com/gpu` and are pinned to the GPU
node group; funnel, simulator, tool-sandbox and telemetry pods request CPU and
memory only. The tool sandbox is reached over HTTP and never consumes GPU
quota, so it scales independently of training and serving.

## Parallelism axes

| Stage | Framework | Axis | Config |
|---|---|---|---|
| audio funnel | Ray Data map_batches | per-stage actor concurrency | data-spec |
| ASR SFT / GRPO | verl FSDP | shard DP + rollout TP2 | sft_asr / grpo_asr |
| TTS SFT + DPO | ms-swift | DP + grad accumulation | dpo_tts |
| agent GRPO | verl FSDP | DP + rollout TP2 + sandbox replicas | grpo_agent |
| serving | vLLM / faster-whisper | TP / replicas per tier | inference-serving |

## Sizing (estimates, assumptions explicit)

| Workload | Volume | Assumption | Estimate |
|---|---|---|---|
| funnel pass | 10k hours audio | 20x realtime per CPU worker, 64 workers | ~8 h wall |
| ASR SFT | ~20M utterances, ~2B tokens | 8x H100, 2 epochs | ~2 days |
| ASR GRPO step | 64 prompts x G=8 = 512 rollouts | decode-bound, TP2 | ~minutes/step |
| agent GRPO step | 512 episodes x <=8 turns | sandbox p95 200 ms, 4 replicas | sandbox-bound |
| TTS DPO | 50k pairs | 8x H100, 1 epoch | ~hours |

Async rollout/trainer decoupling with bounded policy lag (verl async server
mode; Sheng et al., arXiv:2409.19256, 2024) is a candidate once synchronous
steps become sandbox-bound; it is not the default.

## Failure modes

- Ray head restart: GCS fault tolerance or a documented restart runbook.
- Object store spill from audio batches: raise object_store_memory, lower
  per-stage concurrency; audio tensors are the spill risk, not text.
- Sandbox stragglers: per-call timeout bounds the tail; scale replicas
  before scaling Ray workers.
- Weight-sync stall: verl native sync; checkpoint resume is the recovery.

## Known gaps

All estimates above are arithmetic, not measurements. The first smoke run
replaces every estimate with a measured number before any scale-up decision.