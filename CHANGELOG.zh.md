# 变更日志

[English](CHANGELOG.md) | 中文

格式遵循 [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)。

## [Unreleased]

### 新增
- 本地 smoke 测试方案（`docs/smoke-test.zh.md`、`make smoke` /
  `make smoke-deterministic`）：16 kHz 三语种子语料生成器（`data/smoke/`）、
  以回复 WAV 与六段 trajectory JSON 收口的两档 smoke 链
  （`hkvoiceagent/harness/smoke_voice_pipeline.py`）、smoke profile 配置与
  确定性档测试。Qwen3-TTS-12Hz 记入 `docs/model-selection.zh.md`，作为 smoke
  合成器与 TTS A/B 对拍方。
- VAD / 判停分工记入 `docs/model-selection.zh.md`、`docs/data-spec.zh.md` 与
  `docs/eval-metrics.zh.md`：silero（声学判停）保持默认；Qwen-Audio-Jev-Tiny
  （语义判停）进入候选 VAD 评测器与 A/B 对拍方，配套边界 F1、帧准确率与
  判停延迟指标。漏斗 resample 阶段写明共享 16 kHz 输入采样率策略。
- 全双工会话管理器（`hkvoiceagent/harness/full_duplex_session_manager.py`）：
  基于时间戳通道事件的话权策略、barge-in 让出期限、只回退未提交语音尾部、
  由 speech-eagerness 门控的 backchannel 与主动插话。
- 双工交互指标（`hkvoiceagent/eval/duplex_interaction_metrics.py`）：barge-in
  停止延迟、打断正确率、双 talk 解决率、插话时机、backchannel 覆盖率——以及
  基于这些比率的 0.5/0.3/0.2 双工 RL 奖励。
- 场景模拟器中的带种子双工脚本与双工轨迹、`make duplex` 重放目标，以及
  `docs/full-duplex.zh.md`（含英文版）与第 2 层原生双工路线图。
- 三语回答语言策略（`hkvoiceagent/harness/response_language_policy.py`）：
  显式指定 > 主导话轮语言 > 香港默认（yue），在 yue / zh / en 清单上
  确定性平票裁决。
- 语言一致性指标（`hkvoiceagent/eval/language_consistency_metrics.py`）：
  回答语言准确率、语码转换保留率、语言混淆率——以及基于这些比率的
  0.5/0.3/0.2 三语 RL 奖励。
- 场景模拟器中的带种子三语话轮与回答语言决策日志（`make trilingual`）、
  `docs/language-policy.zh.md`（含英文版），以及 `hkvoiceagent/data/sources.yaml`
  中的粤语 / 语码转换语料条目（WenetSpeech-Yue、CantoMap、SEAME——与所有
  来源一样走许可证门）。
- `docs/engineering-challenges.zh.md`（含英文版）：逐阶段项目难点与麻烦点、
  关键设计判断、人与AI分工、期望结果与验收条件、相关文档与代码，覆盖
  八阶段生命周期。

### 变更
- 项目更名为 **HK Voice Agent**（仓库 `jerrylitech/HKVoiceAgent`，Python 包
  `voiceagent` -> `hkvoiceagent`）；定位为 Voice Agent 的派生子项目（基类：
  Voice Agent，见个人主页的类卡片）。
- 定位从座舱语音 agent 改为多语言（香港三语混听混说）语音 agent：座舱
  降级为场景模拟器的一个场景族（日常 / 办公 / 座舱，模拟器由
  `cockpit_simulator.py` 更名为 `hkvoiceagent/harness/scenario_simulator.py`），
  所有文档、配置与站点页面同步更新。
- 音频漏斗 langID 现在标注三语清单（yue / zh / en），带粤语标记词启发式
  兜底（`hkvoiceagent/data/audio_funnel.py`）。
- 文档改为平实的工程师文风：去掉比喻（"腿"改"类模型"）与格言句；场景族
  顺序统一为日常 / 办公 / 座舱。站点页逐阶段改为五段组织（项目难点与麻烦点、
  关键设计判断、人与AI分工、期望结果与验收条件、相关文档与代码）；字符画
  架构图在站点改为 SVG、在文档改为 mermaid。

## [0.1.0] - 2026-12-22

### 新增
- 首个公开 plan-only 版本：八阶段生命周期契约、脚本、配置、双语文档、
  纯 CPU CI（lint、格式、类型、测试）。
- MIT 许可证、贡献指南、安全政策、issue/PR 模板。

### 变更
- 收拢为单一顶层包（`hkvoiceagent/`），模块文件名改为描述性命名；
  所有 import、文档与站点链接同步更新。
