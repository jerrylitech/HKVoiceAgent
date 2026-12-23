# Language policy: Hong Kong trilingual listening and speaking

> 中文版: [language-policy.zh.md](language-policy.zh.md)

The product is a multilingual voice agent for Hong Kong trilingual conversation:
yue (粤语), zh (普通话) and en (English) mix freely inside one turn
("trilingual code-switching"). Two capabilities must hold together - mixed
listening (per-segment language identification over the utterance) and mixed
speaking (answering in the right language, keeping the user's switching
pattern where it matters). The cockpit is one scenario family among several
(`hkvoiceagent/harness/scenario_simulator.py`); the language contract is the
product scope.

## Reply-language decision

The decision layer is deterministic and sits after detection
(`hkvoiceagent/harness/response_language_policy.py`):

```
priority: explicit user override > dominant turn language > Hong Kong default
default: yue          # the Hong Kong fallback when a turn carries no signal
tie-break: yue > zh > en   # duration ties resolve in fixed inventory order
```

- **Override** ("用粤语答", "reply in English"): a user instruction naming a
  language wins whenever `override_wins` is on. An override outside the
  trilingual inventory always raises, even when it would be ignored.
- **Mirror**: the reply follows the language covering the most speaking time
  in the turn; turns without durations fall back to segment counts. A mixed
  turn therefore answers in its dominant language, not the first segment.
- **Default**: empty or unlabeled turns fall back to `yue`. This is a Hong Kong
  product default, not a universal one; other locales change the policy field.

Detection stays upstream: segment-level langID is produced by the audio funnel
(`docs/data-spec.md`), and this module only reads the labels. The reply
decision never sees audio.

## Cantonese output convention

Replies decided as `yue` are written as traditional-character vernacular
Cantonese (繁体白话文) - the written form Hong Kong users expect in chat and
voice UIs. `zh` replies use standard written Chinese; `en` replies use English.
Code-switched user turns may be answered in the dominant language alone; when
the reply plan preserves the switch (below), each reply segment keeps the
corresponding user segment's language.

## Consistency metrics

Three rates over the reply-language decision log
(`hkvoiceagent/eval/language_consistency_metrics.py`), all pure arithmetic over
recorded decisions - never over model self-reports:

| Rate | Question | Judged over |
| --- | --- | --- |
| response-language accuracy | did the reply speak the policy's language? | all turns |
| code-switch preservation | do mixed turns keep per-segment languages in the reply plan? | mixed turns only |
| language confusion | were single-language turns answered in another language? | single-language turns only |

Splitting mixed and single-language turns keeps each rate meaningful: a mixed
turn's correctness is judged by preservation, a single-language turn's by
confusion, and accuracy covers both. Vacuous cases return the safe value (1.0
for preservation, 0.0 for confusion) only when the log shows nothing to judge.

## Reward

```
R = 0.5 * response_language_accuracy + 0.3 * code_switch_preservation
    + 0.2 * (1 - language_confusion_rate)
```

The three inputs come from the decision log, so the policy cannot narrate
itself into a reward (docs/reward-design.md). Wrong-language fluency scores
zero in the ASR reward the same way a wrong-language reply loses here.

## Promotion gates

Language-consistency gates join the eval suite at promotion
(`docs/eval-metrics.md`): response-language accuracy and language confusion
are rubric-bounded release gates (accuracy above threshold, confusion below
threshold), while code-switch preservation is monitored per scenario family.
Exact thresholds are set on the val split, not guessed here.

## Honest gaps

- Segment-level langID quality for yue/zh/en mixes is assumed from the funnel
  stage gates; a real code-switching ASR eval (SEAME-style) is the missing
  measurement.
- The default-yue fallback and the tie-break order are product choices, not
  learned behavior; a locale with different defaults changes one policy field.
- Romanized Cantonese (Jyutping, "Chinglish" spellings) is out of the current
  inventory: three languages, no romanization handling yet.

## Public references

- Lee, T., et al. "WenetSpeech-Yue: A Large-Scale Cantonese Speech Corpus."
  arXiv:2509.03959 (2025). The Cantonese data gap this policy's yue side needs.
- Fung, P., et al. "CantoMap: a Cantonese MapTask Corpus." LREC 2020
  (aclanthology.org/2020.lrec-1.355). Hong Kong Cantonese-English
  code-switching in task-oriented dialogue - the interaction shape mirrored by
  the scenario families.
- Chu, K. K. W., et al. "An Investigation of Modeling Units for Mandarin-English
  Code-Switching Speech Recognition Using Transformer." arXiv:1811.00241 (2018).
  Code-switching ASR units: the per-segment labeling this policy reads.
- SEAME: Mandarin-English code-switching corpus and eval protocol, the metric
  family our preservation/confusion split simplifies for the trilingual case.
- SenseVoice (FunAudioLLM): multilingual understanding with explicit Cantonese
  support (arXiv:2407.04051) - candidate langID backbone for the funnel stage.
