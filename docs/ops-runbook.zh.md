# 运维 runbook

> English: [ops-runbook.md](ops-runbook.md)

telemetry 为本的运维：每个会话是一棵 span 树，每个门是一个 counter，
飞轮是有 owner 的运营闭环，不是一张图。

## 技术栈

OpenTelemetry trace -> trace store（Parquet）；Prometheus counter /
histogram（`hkvoiceagent/telemetry/prometheus.yml`）；Grafana 看板；Alertmanager 路由
（`hkvoiceagent/telemetry/alerts.yml`）。Pushgateway 接收训练侧指标。

## SLO（初始目标，计划值）

| SLO | 目标 | 告警 |
|---|---|---|
| ASR RTF p95（服务端层） | < 0.5 | RealTimeFactorHigh |
| post-stop wait p95 | < 3.0 s | PostStopWaitHigh |
| barge-in 恢复率 | > 90% | BargeInRecoveryLow |
| 任务成功率 | > 85% | TaskSuccessDrop |
| 飞轮发布节奏 | >= 1 / 7 天 | FlywheelLag |
| 金丝雀错误率 | < 2% | CanaryErrorBudgetBurn |
| PII 脱敏失败 | 0 | PiiDesensitizationFailures |

## 金丝雀与回滚

1. 安全签核已记录（`docs/safety-playbook.zh.md`）——前置条件。
2. 金丝雀切片：5% 会话跑新 checkpoint，按音区与噪声 profile 分层。
3. 错误预算：金丝雀错误率 < 2% 且 24 h 无 SLO 回退 -> 晋升 50%，再 100%。
4. 任何 critical 告警 -> 自动回滚到上一 checkpoint 与上一评测基线；发布
   manifest 记录两者摘要。

## 飞轮运营

- 每日：挖掘作业还原轨迹、归因失败、分层样本；PII 脱敏失败立即呼人。
- 每周：复核 gold/silver 池、重跑合成 QC 门、提出训练候选；一周无发布
  且无显式跳过决策则 FlywheelLag 触发。
- 每次发布注明由哪些信号类供给，回归可追溯到挖掘规则。

## 坏例挖掘看板

失败或被纠正轨迹的聚类，按失败步骤（规划 / 工具 / 参数 / 判断 / 恢复）、
音区与噪声 profile 分组。每个聚类成为带 repro（episode seed + 录音引用）、
trace id 与假设的 issue。被接受的 issue 加数据规则与回归探针；漏斗与
评测门重跑。History-Retry-from-recording 让回归很便宜
（`docs/harness-sandbox.zh.md`）。

## 保留与隐私

原始音频默认留在端侧；服务端选择开启的音频在转写提交后删除，除非用户
同意捐赠飞轮——此时先脱敏再版本化。日志只保留遮蔽后的文本。

## 已知缺口

看板、挖掘作业与金丝雀控制器是计划产物；SLO 表与告警规则是它们必须
实现的契约。