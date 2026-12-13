# Deterministic provenance scoring and pattern detection

Apply these rules source by source before judging claims. Every number must
point to a catalog field or be marked `(default)`. Keep the first-pass scores
and any later re-score after Prober evidence.

## Inputs and normalization

Read optional fields: `funders`, `funding_info`, `funding_transparency`,
`methodology_type`, `sample_size`, `pre_registered`, `replication_status`,
`retraction_status`, `journal_name`, `impact_factor`, `in_doaj`, `is_predatory`,
`p_value`, and `effect_size`. Normalize study names to lower-case underscores.

Build the interested-funder list from every landscape stakeholder and
`key_organizations`, lower-cased; skip empty names. Whole-organization matches
are preferred. Record the matched evidence; do not use a blank string as a
match.

## Independence (weight 0.35)

Use the first matching rule:

| Evidence | Score |
|---|---:|
| No funders and no funding information | 0.40 (unknown default) |
| Known industry funder and interested-funder match | 0.20 |
| Known industry funder, interest not established | 0.40 |
| Government or major-foundation indicator (`NIH`, `NSF`, `Wellcome`, `Gates Foundation`, `WHO`, `National Institute`, `National Science Foundation`, `European Commission`, `Research Council`, or comparable public agency) | 0.80 |
| Any other named funder | 0.60 |

Known industry examples include major pharmaceutical, tobacco, food/sugar,
energy, technology, and industry-aligned think-tank organizations named in the
brief (for example Pfizer, Coca-Cola, ExxonMobil, Microsoft, and the Heritage
Foundation). Extend the list with the current landscape’s stakeholders and the
vendor under study. Ghost authorship or hidden interested funding is a red
flag for Prober/Tribunal; it does not create an ungrounded score.

## Methodology (weight 0.30)

Base values:

| Type | Base | Type | Base |
|---|---:|---|---:|
| meta_analysis | 0.95 | cross_sectional | 0.40 |
| systematic_review | 0.90 | narrative_review | 0.45 |
| rct / randomized_controlled_trial | 0.85 | review | 0.50 |
| cohort | 0.70 | case_study | 0.25 |
| case_control | 0.55 | opinion | 0.15 |
| editorial | 0.10 | industry_white_paper | 0.05 |
| unknown/unlisted | 0.30 | | |

Add 0.10 when pre-registered; add 0.05 for sample size above 10,000; subtract
0.10 when the given sample is below 50. Round to two decimals and clamp to
0–1. Keep the arithmetic visible.

### Surveys, reviews, and nonempirical evidence

Do not infer a design from the word “survey.” A formal survey remains
`evidence_type: empirical`; use `cross_sectional` only when the record documents
that design, otherwise leave `methodology_type` unlisted and the scorer applies
the unknown default. Preserve survey
anomalies (sampling-frame mismatch, nonresponse, unexplained weighting,
denominator or percentage inconsistencies, subgroup disappearance, or
implausible rounding) as explicit evidence notes. The current deterministic
scorer does not turn those metadata anomalies into a numeric adjustment; the
Searcher/Prober and Tribunal must discuss them qualitatively. Do not invent a
sample size, registration, p-value, or effect size. A review receives the
`review` default
unless the source supports `systematic_review`, `narrative_review`, or
`meta_analysis`. `opinion`, `editorial`, and `industry_white_paper` use their
listed bases. A government filing, court record, investigative article, or
partisan pointer is nonempirical source material: retain it for provenance and
claim tracing, but do not assign it an empirical method merely to raise its
score. Use the exact category names accepted by the deterministic scorer when
they are provided.

## Replication (weight 0.20)

Retraction or expression of concern forces 0.0. Otherwise:

| Status | Score |
|---|---:|
| replicated_independent | 1.0 |
| replicated_non_independent | 0.7 |
| not_attempted or unknown/missing | 0.5 |
| failed_replication | 0.2 |
| retracted | 0.0 |

## Journal quality (weight 0.15)

Apply the first matching rule: predatory = 0.05; recognized flagship/family
title (Nature, Science, The Lancet, NEJM, BMJ, JAMA, Cell, PNAS, PLOS Medicine,
Cochrane, Annals of Internal Medicine) = 0.95; otherwise impact factor bands
`>20: 0.90`, `>10: 0.80`, `>5: 0.65`, `>2: 0.50`, `>0.5: 0.35`, otherwise
0.20; listed in DOAJ = 0.55; no quality signal = 0.35. Do not award flagship
status from a mere substring collision.

## Composite, flags, and aggregates

```text
composite = round(independence*0.35 + methodology*0.30
                  + replication*0.20 + journal_quality*0.15, 3)
```

Statistical flags: p in [0.04, 0.05) → `p_value_borderline_suspicious`; p =
0.05 → `p_value_exact_threshold`; absolute standardized effect >2 →
`implausibly_large_effect_size`; n<20 → `very_small_sample`; 20≤n<50 →
`small_sample`; an RCT/cohort not pre-registered → `not_pre_registered`.

Red flags are every statistical flag plus `retracted_or_concern`,
`predatory_journal`, and `interested_funder_low_independence` (interested and
independence <0.3). Green flags: independence >0.7 → `highly_independent`,
pre-registered, methodology >0.8 → `strong_methodology`, journal quality >0.8
→ `top_tier_journal`.

Funding bucket per source: independence ≥0.7 plus NIH/NSF/government text →
government; independence ≥0.7 otherwise → independent; independence ≤0.3 →
industry; between → unknown. Health uses the first match:

- retractions >10% or predatory >15% → `heavily_compromised`;
- red flags >30% or retractions >5% → `compromised`;
- red flags >15% → `concerning`;
- otherwise → `healthy`.

When the catalog contains no `evidence_type: empirical` sources, the
deterministic scorer emits `no_empirical_sources`, leaves numeric composite
fields null, and omits manipulation detectors (denominator zero). Preserve
that state; do not relabel it `healthy` or manufacture an empirical average.

## Pattern detectors

Run all detectors on the complete scored table. Emit a pattern object with
playbook, confidence, evidence, and description:

- `predatory_flood`: predatory >10% (high if >20%, otherwise medium).
- `tobacco`: interested-funder sources >40%, at least one interested source,
  and at least one independence ≥0.7 (medium).
- `retraction_contamination`: any retraction/concern (high).
- `astroturf`: independence <0.3 exceeds 30% (low below 50%, otherwise medium).
- `selective_reporting`: methodology <0.4 is more than twice methodology ≥0.7,
  with >5 weak sources (low).
- `p_hacking`: >20% have any statistical flag and at least 3 p-value flags;
  medium with ≥5 p-value flags, otherwise low.

Overall level: no patterns → `none_detected`; any high → `high`; otherwise
three or more patterns or any medium → `moderate`; otherwise `low`.
Diogenes/Prober must still investigate sugar/blame deflection, citation cartel,
ghost authorship, and moving goalposts; rules cannot detect those reliably.

## Tribunal arithmetic

For each claim, list every source on each side and report:

1. the sum of composite reliability scores; and
2. the sum restricted to independence ≥0.7.

These sums inform, but do not mechanically determine, the verdict. Independent
high-quality evidence outweighs a larger industry-funded volume. A red-team
attack without a named source carries no weight. A major/fatal flaw in a key
source requires down-weighting or removal with recomputed sums. If tribunal and
red-team confidence differ by >30 points, explain the discrepancy and normally
use the lower figure.
