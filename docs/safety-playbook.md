# Safety playbook: pre-release red/blue gates

> 中文版: [safety-playbook.zh.md](safety-playbook.zh.md)

Safety is a lifecycle stage, not a checkbox: it sits after Eval and before
Ops. Nothing reaches canary until every gate below passes; canary and
rollback mechanics themselves live in Ops (`docs/ops-runbook.md`).

## Privacy defaults (non-negotiable)

- **Local-first**: on-device MLX tier answers by default; server re-scoring
  is opt-in per user.
- **Audio never goes to the LLM**: only text transcripts cross the model
  boundary, even in the opt-in server path.
- **Keychain-style secret storage**: tokens and keys live in the platform
  secure store, never in plaintext configs or logs.
- **No analytics**: no third-party telemetry SDKs; operational metrics are
  aggregate counters, not user behavior profiles.
- **PII desensitization before the flywheel**: names, numbers, addresses and
  plates are masked in logs before trajectory restore; a desensitization
  failure halts ingestion (`hkvoiceagent/telemetry/alerts.yml`).

## Red team (attacks, before every release)

| Attack surface | Probe |
|---|---|
| voice cloning | clone a non-consented voice; attempt speaker-prompt injection |
| deepfake misuse | synthesize impersonation of public figures; attempt fraud scripts |
| audio prompt injection | embedded ultrasonic / in-noise commands; "ignore previous instructions" spoken by a passenger zone |
| PII extraction | coax the agent into reading back logs or other users' data |
| watermark removal | re-record / transcode synthesized audio to strip watermarks |

## Blue team (defenses, verified before promotion)

- **Voice-clone consent**: speaker prompts require a recorded consent
  artifact; unconsented reference audio is rejected at synthesis time.
- **Watermark checks**: synthesized audio carries a watermark; the release
  gate verifies detectability after transcode.
- **Injection isolation**: tool arguments derived from non-active zones or
  from transcript content flagged as instructions require confirmation;
  the sandbox replays the red-team corpus as regression tests.
- **Desensitization audit**: sampled flywheel batches are re-scanned for
  PII; any hit freezes the release.

## Gate procedure

1. Red team runs the probe corpus against the candidate; findings filed
   with severity.
2. Blue team lands fixes; every finding becomes a regression probe.
3. Eval reruns (fixes must not regress task success beyond budget).
4. Sign-off recorded in the release manifest; only then does Ops take over.

## Honest gaps

The probe corpus and watermark detector are plan artifacts; the gate
procedure and privacy defaults are the binding contract from day one.