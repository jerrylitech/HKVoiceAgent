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
- 每周：复核人审 / 自动归因池、重跑合成 QC 门、提出训练候选；一周无发布
  且无显式跳过决策则 FlywheelLag 触发。
- 每次发布注明由哪些信号类供给，回归可追溯到挖掘规则。

## 坏例挖掘看板

失败或被纠正轨迹的聚类，按失败步骤（规划 / 工具 / 参数 / 判断 / 恢复）、
音区与噪声 profile 分组。每个聚类成为带 repro（episode seed + 录音引用）、
trace id 与假设的 issue。被接受的 issue 加数据规则与回归探针；漏斗与
评测门重跑。History-Retry-from-recording 让回归很便宜
（`docs/harness-sandbox.zh.md`）。

## 难例响应阶梯

线上难例按失败归因选择修复方式，不是一种训练模式打天下。升级有序；只有
下一级做完、失败仍复现，才开上一级。

选 SFT 还是 RL 看失败形态，不看口味。SFT 的遗忘真实存在，但被回放锚、
砍 LR、逐切片早停约束住；RL 的漂移被 KL 锚按构造限制，且它优化结果而不是
照抄某条纠正转写。所以：缺知识（模型从未产出过正确形式）走增量 SFT——
policy gradient 注入不了策略支撑集之外的词汇与工具语义。会但不稳（正确形式
在支撑集内、出现频率不对）且奖励可机械验证、任务有池子规模的，RL 优先。
几十条原始坏例上开 RL 就是背那几十条，所以 RL 在任务池规模或模板化变体上
才开，绝不对着二十条原始坏例开。偏好型走 DPO；系统 bug 不训练。

| 级别 | 修复类别 | 时机 | 成本 |
|---|---|---|---|
| 1. 数据规则 / 提示 / 工具契约 | 错标、缺热词、工具签名 bug | 永远先做 | 小时级，不训练 |
| 2. 增量 SFT | 知识型缺口（粤语词汇、回答语言风格、工具使用模式） | 一级后仍复现 | 一次 SFT，人审层 + 回放配比 |
| 3. DPO | 偏好型失败（措辞差、语域错、澄清笨拙），有人评对子 | rubric 发现而门漏掉的失败 | 一次 DPO，过审对子 |
| 4. RL（GRPO） | 探索 / 信用分配型失败，奖励可机械验证（任务结果、langID 门、CER） | 能力型，奖励可查 | 在挖掘 episode 上一个 RL 周期 |

- 绝不训练未归因的失败；每条挖掘行都带失败步骤与信号类
  （`docs/data-spec.zh.md` 飞轮）。
- 增量 SFT 把挖掘的人审数据压在配比 30% 以内，其余做回放，一批坏例重写不了
  模型（`docs/dataset-budget.zh.md`）。自动归因行按 0.3 权重训练；待修行走
  修复道，绝不原样训练（`docs/data-spec.zh.md` 修复道）。
- TTS 失败永不进 RL：UTMOS / NISQA 只作离线标注器，偏好型语音修复走 DPO
  （`docs/training-objectives.zh.md`）。
- 难例 episode 以 2x 采样权重进 RL 池，一个周期后回落 1x
  （`data/dataset-budget.yaml`）。
- 每个训练修复必须过逐切片 eval 门（yue / zh / en / 混说）与 rubric 封顶门
  且不回退其他切片；拿粤语质量换普通话的修复不是修复。

### 增量训练参数

| 级别 | 新 : 旧 配比 | 轮次 | 停止 |
|---|---|---|---|
| 增量 SFT | 挖掘人审 <= 30% : 回放 >= 70%，按 `data/dataset-budget.yaml` 配比 | 1-2 epoch，LR 为基座 SFT 的 1/3-1/5 | 逐切片 eval 早停 |
| DPO | 新过审对子 <= 50% 与回放对子池混合 | 1 epoch，小 LR | rubric 抽样不再偏好该失败模式 |
| RL（GRPO） | 难例 episode 在现有池内 2x 权重一个周期，之后回落 1x | 一个周期：从当前 checkpoint 续跑 100-300 steps，G=8、KL 锚定 | 奖励平台期或切片回退 |

ASR 增量 SFT 保留拒绝采样过滤（kept = CER < 0.10）；TTS 增量只走 SFT + DPO，
永不进 RL（`docs/training-objectives.zh.md`）。回放按当前配比文档采样，不是
均匀采样：它是防遗忘的锚。同一聚类连续两个周周期复现，退回第 1 级——修复
类别判错了。每个晋升周期重写评测基线，增量轮绝不对着旧基线训练。

## 上线前检查清单

1. **数据**：漏斗计数已记录；许可证审计干净（release 中无
   `license_status: pending` 来源，`docs/data-spec.zh.md`）；合成 QC 三防
   对每批合成数据通过；污染门干净（8-gram <= 0.2）；飞轮样本上 PII 脱敏
   已验证；`data/dataset-budget.yaml` 与实测小时数对账。
2. **评测**：门控套件逐切片优于记录基线（WER / CER 按语言切片、混说切片用
   MER）；smoke 层绿；固定 200 episode 人评套件跑完且自动 vs 人评无未决
   分歧；全双工门与语言一致性门通过（`docs/eval-metrics.zh.md`）。
3. **安全**：红蓝对抗门签核（声音克隆授权、深伪滥用、音频提示注入、PII
   提取，`docs/safety-playbook.zh.md`）。
4. **运维**：SLO 看板与告警路由在线（`hkvoiceagent/telemetry/`）；金丝雀
   计划按音区与噪声 profile 分层；回滚演练做过（上一 checkpoint + 上一
   基线恢复已测）；PII 失败呼人链路端到端测过。
5. **发布产物**：checkpoint + model card + data card + eval 报告；release
   manifest 记录 checkpoint 与基线摘要；金丝雀切片开跑前安全签核已记录。

## 保留与隐私

原始音频默认留在端侧；服务端选择开启的音频在转写提交后删除，除非用户
同意捐赠飞轮——此时先脱敏再版本化。日志只保留遮蔽后的文本。

## 用户反馈采集与核验

- smoke dashboard 的运维面板把反馈提交到本地采集器
  `http://127.0.0.1:8788/feedback`。启动命令：
  `python -m hkvoiceagent.harness.user_feedback_collector serve`；记录写入
  `artifacts/user-feedback.jsonl`（可用 `--store` 覆盖）。
- 发送失败或离线时，提交留在浏览器 `localStorage` 的 `hk-feedback-queue`，
  下次加载 dashboard 自动重试；表单也可把当前队列下载为 JSONL。每条提交包含
  分类、严重级别、阶段、场景、语种、摘要、详情、期望行为、可选的 trace /
  gate 引用与显式数据增强同意。不采集音频与凭据。
- HTTP 契约：`POST /feedback`（新建返回 201，重复 `feedback_id` 返回 200）、
  `GET /healthz`、`GET /feedback/summary`；超过 64 KiB 的请求被拒绝。
- 核验与导出：
  `python -m hkvoiceagent.harness.user_feedback_collector status --id <feedback_id> --status verified --note "<note>"`、
  `... summary`、`... export --out artifacts/feedback-augmentation.jsonl`。
  状态为 `submitted`、`triaged`、`verified`、`rejected`；只有 `verified` 且
  同意的记录会导出为数据增强候选。
- 导出的候选带着 `trace_ref` 进入数据增强或回归队列；未核验反馈绝不直接训练。

## 已知缺口

看板、挖掘作业与金丝雀控制器是计划产物；SLO 表与告警规则是它们必须
实现的契约。