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
- Weekly: gold/silver pools reviewed, synth QC gates rerun, training
  candidate proposed; FlywheelLag fires if a week passes without a release
  or an explicit skip decision.
- Every release notes which signal classes fed it, so a regression can be
  traced back to a mining rule.

## Bad-case mining kanban

Clusters of failed or corrected trajectories, grouped by failure step
(planning / tool / params / judgment / recovery), zone and noise profile.
Each cluster becomes an issue with repro (episode seed + recording
reference), trace id and hypothesis. Accepted issues add a data rule and a
regression probe; the funnel and eval gate rerun. History-Retry-from-
recording makes the regression cheap (`docs/harness-sandbox.md`).

## Retention and privacy

Raw audio stays on-device by default; server-side opt-in audio is deleted
after transcript commit unless the user consents to flywheel donation, in
which case it is desensitized and versioned. Logs retain masked text only.

## Honest gaps

Dashboards, the mining job and the canary controller are plan artifacts;
the SLO table and alert rules are the contract they must implement.