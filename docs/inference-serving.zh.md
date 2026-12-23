# 推理与服务

> English: [inference-serving.md](inference-serving.md)

两个部署层，一条延迟信条：用户说完之后可感知的尾延迟，比平均吞吐更重要。

## 分层

| 层 | 运行时 | 模型 | 位置 |
|---|---|---|---|
| 端侧 | SGLang-Omni MLX | Qwen3-ASR 0.6B（4bit）、小 TTS | Apple silicon，本地优先 |
| edge-pro / 服务端 | vLLM | Qwen3-ASR 1.7B（8bit）、S2S 基座 | 服务端 GPU |
| 服务端快路径 | faster-whisper | Whisper 系兜底 | 服务端 CPU/GPU |
| 仅教师 | vLLM | Whisper-large-v3 | 不随产品发布 |

端侧层是隐私默认：除非用户选择服务端重打分，音频绝不离开设备；即便如此
也只有文本转写进 LLM，音频绝不进（`docs/safety-playbook.zh.md`）。

## 流式部分提交与 post-stop wait

长录音听写经典做法是全部缓存到用户停止再解码：post-stop wait 随录音时长
增长。Voxt（[sgl-project/sglang-omni](https://github.com/sgl-project/sglang-omni)）
报告在 4 分 46 秒听写上，流式部分提交把 post-stop wait 从 32.3 s 降到
2.6 s（方法见 Voxt `docs/eval.md`）：持续解码、提交稳定前缀、只修订不稳定
尾部。

我们采用同一设计，并把 **post-stop wait 延迟**（语音停止到最终提交转写的
秒数）列为一等指标：由 `hkvoiceagent/eval/speech_metrics.py:post_stop_wait` 聚合，p95 > 3 s
告警（`hkvoiceagent/telemetry/alerts.yml`），每次评测与 RTF 并列上报。

提交边界（`commit_lag_s`）与全双工回退策略共享（docs/full-duplex.zh.md）：
打断只丢弃未提交尾部、保留已提交前缀，转写状态不会在"正在说"与"被打断"
之间分叉。

## 投机解码

DFlash / Distil-Whisper 草稿（公开，来自 Voxt）加速服务端层。启用前逐语言
测接受率；低于盈亏点的草稿停用。

## 仅研究的 TTS 候选

Higgs Audio v3（`bosonai/higgs-audio-v3-tts-4b`）可用 SGLang-Omni 服务做消融：
`sgl-omni serve --model-path bosonai/higgs-audio-v3-tts-4b`（cookbook
`higgs_tts`）。Boson Higgs Audio v3 Research and Non-Commercial License 使其
不得进入任何生产层；出货 TTS 线仍为 CosyVoice2（`docs/model-selection.zh.md`）。

## 生命周期与完整性

- **10 分钟空闲卸载**：10 分钟无请求即卸载权重；下次请求懒加载，冷启动
  延迟单独跟踪，绝不污染热路径 SLO。
- **SHA-256 钉住下载**：每个模型产物按钉住的摘要拉取；不匹配则中止启动，
  不静默服务。
- 热词 / 词典偏置在解码时应用，来自用户已授权的联系人与媒体列表，在端侧
  完成。

## 诚实缺口

- MLX 运行时路径与部分提交修订器在此仅有规范、没有实现；Voxt 数字是他们
  的实测，不是我们的。
- Apple silicon 上空闲卸载后的冷启动需要先实测，10 分钟常数才可信。