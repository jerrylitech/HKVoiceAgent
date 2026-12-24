# Ops runbook

> 中文版: [ops-runbook.zh.md](ops-runbook.zh.md)

Telemetry-first operations: every session is a span tree, every gate is a
counter, and the flywheel is an operated loop with an owner, not a diagram.

## Stack

OpenTelemetry traces -> trace store (Parquet); Prometheus counters /
histograms (`hkvoiceagent/telemetry/prometheus.yml`); Grafana dashboards; Alertmanager
routes (`hkvoiceagent/telemetry/alerts.yml`). Pushgateway receives training-side metrics.

## SLOs (initial targets, plan values)

| SLO | Target | Alert |
|---|---|---|
| ASR RTF p95 (server tier) | < 0.5 | RealTimeFactorHigh |
| post-stop wait p95 | < 3.0 s | PostStopWaitHigh |
| barge-in recovery rate | > 90% | BargeInRecoveryLow |
| task success rate | > 85% | TaskSuccessDrop |
| flywheel release cadence | >= 1 / 7 days | FlywheelLag |
| canary error ratio | < 2% | CanaryErrorBudgetBurn |
| PII desensitization failures | 0 | PiiDesensitizationFailures |

## Canary and rollback

1. Safety sign-off recorded (`docs/safety-playbook.md`) - precondition.
2. Canary slice: 5% of sessions on the new checkpoint, stratified by zone
   and noise profile.
3. Error budget: canary error ratio < 2% and no SLO regression for 24 h ->
   promote to 50%, then 100%.
4. Any critical alert -> automatic rollback to the previous checkpoint and
   previous eval baseline; the release manifest records both digests.

## Flywheel operations

- Daily: mining job restores trajectories, attributes failures, tiers
  samples; PII desensitization failures page immediately.
- Weekly: human-reviewed / auto-attributed pools reviewed, synth QC gates
  rerun, training candidate proposed; FlywheelLag fires if a week passes
  without a release or an explicit skip decision.
- Every release notes which signal classes fed it, so a regression can be
  traced back to a mining rule.

## Bad-case mining kanban

Clusters of failed or corrected trajectories, grouped by failure step
(planning / tool / params / judgment / recovery), zone and noise profile.
Each cluster becomes an issue with repro (episode seed + recording
reference), trace id and hypothesis. Accepted issues add a data rule and a
regression probe; the funnel and eval gate rerun. History-Retry-from-
recording makes the regression cheap (`docs/harness-sandbox.md`).

## Bad-case response ladder

Online hard cases are answered by failure attribution, not by one training
mode. Escalation is ordered; each rung only opens when the rung below it is
done and the failure recurs.

Choosing SFT or RL is a failure-shape question, not a taste question.
SFT forgetting is real but bounded by the replay anchor, the LR cut and
per-slice early stop; RL bounds drift by construction (KL anchor) and
optimizes outcomes instead of copying one corrected transcript. So:
missing knowledge (the model never produced the correct form) goes to
incremental SFT - policy gradient cannot inject vocabulary or tool semantics
outside the policy support. Capable-but-unstable failures (right form in
support, wrong frequency) with a mechanically checkable reward and a pool of
tasks go to RL first. Hard-case RL on a handful of episodes overfits those
episodes, so RL opens at pool scale or with templated variants, never on the
twenty raw bad cases. Preference failures go to DPO; system bugs are not
trained at all.

| Rung | Fix class | When | Cost |
|---|---|---|---|
| 1. data rule / prompt / tool contract | wrong labels, missing hotwords, tool signature bug | always first | hours, no training |
| 2. incremental SFT | knowledge-shaped gaps (yue vocabulary, reply-language style, tool usage patterns) | recurs after rung 1 | one SFT pass, human-reviewed tier + replay mix |
| 3. DPO | preference-shaped failures (bad phrasing, wrong register, clumsy clarification) with human-judged pairs | rubric failures that gates miss | one DPO pass on audited pairs |
| 4. RL (GRPO) | exploration / credit-assignment failures with verifiable reward (task outcome, langID gate, CER) | capability-shaped, reward is checkable | one RL cycle on the mined episodes |

- Never train on unattributed failures; every mined row carries its failure
  step and signal class (`docs/data-spec.md` flywheel).
- Incremental SFT caps mined human-reviewed data at 30% of the mix and keeps
  the rest as replay, so one bad-case batch cannot rewrite the model
  (`docs/dataset-budget.md`). Auto-attributed rows train at 0.3 weight;
  pending-repair rows enter the repair lane and never train as-is
  (`docs/data-spec.md` repair lane).
- TTS failures never enter RL: UTMOS / NISQA stay offline labelers, and
  preference-shaped voice fixes go through DPO (`docs/training-objectives.md`).
- Hard-case episodes join the RL pool at 2x sampling weight for one cycle,
  then decay to 1x (`data/dataset-budget.yaml`).
- Every trained fix must pass the per-slice eval gates (yue / zh / en /
  code-switch) and the rubric-bounded gates without regressing other slices;
  a fix that trades Cantonese quality for Mandarin is not a fix.

### Incremental training parameters

| Rung | new : old mix | rounds | stop |
|---|---|---|---|
| incremental SFT | mined human-reviewed <= 30% : replay >= 70% at the `data/dataset-budget.yaml` mix | 1-2 epochs, LR 1/3-1/5 of base SFT | per-slice eval early stop |
| DPO | new audited pairs <= 50% with the replayed pair pool | 1 epoch, small LR | rubric sample no longer prefers the failure mode |
| RL (GRPO) | hard-case episodes 2x weight in the existing pool for one cycle, then 1x | one cycle: 100-300 steps from the current checkpoint, G=8, KL-anchored | reward plateaus or a slice regresses |

ASR incremental SFT keeps the rejection-sampling filter (kept = CER < 0.10);
TTS incremental work is SFT + DPO only, never RL
(`docs/training-objectives.md`). Replay follows the current mixing doc, not a
uniform sample: it is the anchor against forgetting. The same cluster
recurring in two consecutive weekly cycles returns to rung 1 - the fix class
was wrong. Every promoted cycle rewrites the eval baseline, so an incremental
pass never trains against a stale baseline.

## Pre-launch checklist

1. **Data**: funnel counters recorded; license-audit clean (no
   `license_status: pending` source in the release,
   `docs/data-spec.md`); synthesis-QC three preventions pass on every
   synthetic batch; contamination gate clean (8-gram <= 0.2); PII
   desensitization verified on the flywheel sample; `data/dataset-budget.yaml`
   reconciled against measured hours.
2. **Eval**: gated suites beat the recorded baseline per slice (WER / CER by
   language slice, MER on the code-switch slice); smoke tier green; the fixed
   200-episode human rubric suite done with no unresolved automated-vs-human
   disagreement; full-duplex gates and language-consistency gates pass
   (`docs/eval-metrics.md`).
3. **Safety**: red/blue gates signed off (voice-clone consent, deepfake
   misuse, audio prompt injection, PII extraction,
   `docs/safety-playbook.md`).
4. **Ops**: SLO dashboards and alert routes live
   (`hkvoiceagent/telemetry/`); canary plan stratified by zone and noise
   profile; rollback drill done (previous checkpoint + previous baseline
   restore tested); PII failure page path tested end to end.
5. **Release artifacts**: checkpoint + model card + data card + eval report;
   release manifest records checkpoint and baseline digests; safety sign-off
   recorded before the canary slice opens.

## Retention and privacy

Raw audio stays on-device by default; server-side opt-in audio is deleted
after transcript commit unless the user consents to flywheel donation, in
which case it is desensitized and versioned. Logs retain masked text only.

## User feedback collection and verification

- The smoke dashboard ops panel posts feedback to the local collector at
  `http://127.0.0.1:8788/feedback`. Start it with
  `python -m hkvoiceagent.harness.user_feedback_collector serve`; records land
  in `artifacts/user-feedback.jsonl` (override with `--store`).
- Failed or offline submissions stay in browser `localStorage` under
  `hk-feedback-queue` and retry on the next dashboard load. The form can also
  download the queue as JSONL. Each submission carries category, severity,
  stage, scenario, language, summary, details, expected behavior, optional
  trace/gate references and explicit augmentation consent. Audio and
  credentials are not collected.
- HTTP contract: `POST /feedback` (201 on create, 200 on duplicate
  `feedback_id`), `GET /healthz`, `GET /feedback/summary`; requests over 64 KiB
  are rejected.
- Triage and export:
  `python -m hkvoiceagent.harness.user_feedback_collector status --id <feedback_id> --status verified --note "<note>"`,
  `... summary`, and
  `... export --out artifacts/feedback-augmentation.jsonl`. Statuses are
  `submitted`, `triaged`, `verified` and `rejected`; only `verified` records with
  consent are exported as augmentation candidates.
- Exported candidates enter the augmentation or regression queue with their
  `trace_ref`; unverified feedback never trains directly.

## Known gaps

Dashboards, the mining job and the canary controller are plan artifacts;
the SLO table and alert rules are the contract they must implement.