# Dataset budget: subset statistics and mixing

> 中文版: [dataset-budget.zh.md](dataset-budget.zh.md)

This doc estimates dataset statistics per corpus subset (hours, utterances,
storage, tokens, per-sample sizes) and defines how training pools are mixed.
Hour counts come from `hkvoiceagent/data/sources.yaml`; everything derived from
them is a planning estimate that the first funnel run replaces with real
counters (`docs/data-spec.md`, every stage writes kept/dropped/hours).
Machine-readable form: `data/dataset-budget.yaml`.

## Units and conversion

- 1 hour of 16 kHz mono audio = 3600 s; int16 PCM 32 KB/s = 115 MB/h;
  float32 in-memory 64 KB/s = 230 MB/h.
- training-side scale is hours and utterances; tokens count transcript and
  trajectory text only, never audio. One utterance ~= 25 transcript tokens
  (mean, planning value).
- utterance planning mean 8 s -> 450 utterances / hour.

## Subset statistics (license-gated corpus sizes)

| subset | languages | hours | utterances (est) | int16 storage (est) | transcript tokens (est) | license |
|---|---|---|---|---|---|---|
| wenetspeech | zh | 10000 | 4.5e6 | 1.15 TB | 1.1e8 | pending |
| wenetspeech_yue | yue | 12000 | 5.4e6 | 1.38 TB | 1.4e8 | pending |
| gigaspeech | en | 10000 | 4.5e6 | 1.15 TB | 1.1e8 | audited |
| common_voice | zh / en / yue / ja / ko | 2000 | 9.0e5 | 230 GB | 2.3e7 | audited |
| librispeech | en | 960 | 4.3e5 | 110 GB | 1.1e7 | audited |
| seame | zh + en code-switch | 150 | 6.8e4 | 17 GB | 1.7e6 | pending |
| aishell3 | zh | 85 | 3.8e4 | 9.8 GB | 9.6e5 | audited |
| cantomap | yue + en code-switch | 20 | 9.0e3 | 2.3 GB | 2.3e5 | pending |
| **total** | | **35215** | **~1.6e7** | **~4.1 TB** | **~4e8** | |

Audited subtotal 13045 h (gigaspeech, common_voice, librispeech, aishell3);
pending subtotal 22170 h never enters a release until per-clip terms clear
(`docs/data-spec.md` license-audit gate). Funnel keep rate planning value
60-70% of hours after VAD / align / dedup / SNR stages -> 2.1-2.5e4 h kept.

Code-switch reality: real code-switch audio is 170 h covering two pairs only
(seame 150 h zh-en + cantomap 20 h yue-en); zh-yue and trilingual yue-zh-en
have no real corpus. The training slice is completed by synthesis (CosyVoice2
native code-switch tokens) and oversampling, both gated (`docs/data-spec.md`
synthesis QC). The slice is quota'd by pair so the pairs without real data
never depend on luck:

| pair | share of the code-switch slice | real anchor | completed by |
|---|---|---|---|
| yue-en | 30% | cantomap 20 h | synthesis + oversampling |
| zh-yue | 25% | none | synthesis + oversampling |
| yue-zh-en (trilingual) | 25% | none | synthesis + oversampling |
| zh-en | 20% | seame 150 h | synthesis + oversampling |

## Per-sample size profile (post-funnel utterance)

| field | value |
|---|---|
| duration | 2-30 s (VAD cut), mean 8 s, p95 20 s |
| waveform int16 on disk | 32 KB/s -> mean 256 KB, max 960 KB |
| waveform float32 in memory | 64 KB/s -> mean 512 KB |
| transcript | mean 25 tokens (range 10-40), ~2 KB text |
| manifest row | ~1 KB + word timestamps (~5 KB) |

TTS rows carry the same waveform profile plus reference-transcript
similarity metadata; agent trajectories use
`hkvoiceagent/harness/trajectory_schema.py` (~10-50 KB per multi-turn episode).

## Eval pools (never trained on)

| suite | size | role |
|---|---|---|
| scenario-family suite | 200 episodes (fixed) | release gate, human rubric (`docs/eval-metrics.md`) |
| seame | held-out split | code-switch MER, official scorer authority |
| common_voice accent slices | held-out | per-slice recognition, never averaged |
| seeded scenario audio | harness seeds | VAD / endpointing reference truth |

## Mixing (数据配比)

Hour shares are of one SFT epoch; within a slice, source sampling follows
temperature p ∝ h^0.5 so a 12000 h corpus does not drown an 85 h one.
Starting values below; the first measured run and ablations replace them.

1. **Language slice shares (hours):** yue 35% / zh 30% / en 25% /
   code-switch 10%. Product priority is Cantonese-first trilingual; yue and
   code-switch are scarce in the wild and hold explicit floors. The
   code-switch slice is split by pair (yue-en 30% / zh-yue 25% /
   yue-zh-en 25% / zh-en 20% of the slice) because the product mixes all
   three languages inside one turn; pairs without a real corpus are
   synthesis-completed, never silently dropped.
2. **Synthetic cap:** synthetic or augmented hours never exceed 40% of any
   slice, and every batch passes the three synthesis-QC gates
   (similarity >= 0.85, KL <= 0.15, 8-gram overlap <= 0.2,
   `hkvoiceagent/data/synthetic_audio_quality_checks.py`). Augmented clips keep
   the reference transcript or a gated paraphrase.
3. **Scenario family shares:** daily 40% / office 30% / cockpit 30% of
   condition-annotated hours; long-tail conditions (noise, barge-in,
   multi-zone, accents, anaphora, ambiguous commands) are quota-tracked per
   family (`docs/data-spec.md` long-tail coverage targets).
4. **Tier weights (agent trajectories):** human-reviewed 1.0 /
   auto-attributed 0.3 / pending-repair 0.0 (repair lane, never trains as-is).
   Five mining signal classes stay separately counted so a regression traces
   to a mining rule.
5. **Hard-case boost:** mined human-reviewed episodes get 2x sampling weight
   for one training cycle, then decay to 1x (`docs/ops-runbook.md`, bad-case
   response ladder).
6. **Task-side mix:** six scenario segments balanced 1:1:1:1:1:1 across
   families; tool-call tasks oversample multi-zone and multi-turn anaphora to
   the quota floors above.
7. **Contamination holds above all mixes:** answer-contamination 8-gram
   overlap <= 0.2 against the eval suites; a pool that trips the gate is
   quarantined before any re-weighting.

## Known gaps

- Hours are declared corpus sizes, not measured audio; VAD and segmentation
  can move the utterance count by 2x. The first funnel run pins actuals.
- The 25-token utterance mean and the 60-70% keep rate are planning values;
  no corpus has been through the funnel yet.
- Slice shares are starting ablation points. Code-switch at 10% depends on
  synthesis passing QC; pair fallbacks are uneven - zh-en and yue-en can fall
  back to real audio (seame / cantomap) plus maximum legal oversampling, while
  zh-yue and yue-zh-en have no real fallback at all. Any pair shortfall is
  recorded per pair in the release manifest.
