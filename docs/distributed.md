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

The async RL topology in the MiMo-V2.6 report
([arXiv:2610.11959](https://arxiv.org/abs/2610.11959)) - decoupled rollout
and trainer with bounded policy lag - is a candidate once synchronous steps
become sandbox-bound; it is not the default.

## Failure modes

- Ray head restart: GCS fault tolerance or a documented restart runbook.
- Object store spill from audio batches: raise object_store_memory, lower
  per-stage concurrency; audio tensors are the spill risk, not text.
- Sandbox stragglers: per-call timeout bounds the tail; scale replicas
  before scaling Ray workers.
- Weight-sync stall: verl native sync; checkpoint resume is the recovery.

## Honest gaps

All estimates above are arithmetic, not measurements. The first smoke run
replaces every estimate with a measured number before any scale-up decision.