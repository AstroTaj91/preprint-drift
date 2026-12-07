# IN-SAMPLE DEVELOPMENT RESULTS - not a validation

preprint-drift 0.2.0. These 80 papers (E1) are the development set the v0.2 rules were built on, so every number below is in-sample and optimistic. Whether v0.2 works is decided only by the separate pre-registered validation test on a fresh sample (PROTOCOL.md A3).

v0.1: stored E1 reports. v0.2: rerun now from the local cache with `--offline` (network requests during this run: 0). Label = `final` in eval/labels_frozen.csv; prediction = `headline_drift` (any high flag first -> latest).

## Confusion tables

| Version | TP | FN | FP | TN | Recall (Wilson 95%) | False-alarm rate (Wilson 95%) |
|---|---|---|---|---|---|---|
| v0.1 | 15 | 6 | 3 | 56 | 15/21 = 0.71 (0.50 to 0.86) | 3/59 = 0.05 (0.02 to 0.14) |
| v0.2 without post-review entries | 16 | 5 | 0 | 59 | 16/21 = 0.76 (0.55 to 0.89) | 0/59 = 0.00 (0.00 to 0.06) |
| v0.2 as shipped (with post-review entries) | 18 | 3 | 1 | 58 | 18/21 = 0.86 (0.65 to 0.95) | 1/59 = 0.02 (0.00 to 0.09) |

Targets for the later held-out test: recall >= 0.80 and false-alarm rate <= 0.20.

**Post-review entries.** These list entries were added by the lead AFTER the development misses had been reviewed, so they are informed by this development set: hedges `almost`, `nearly`; claim cues `construct`, `compute`, `classify`, `characterize`, `determine` (all inflections; `characterise` is normalised to `characterize`). The row 'without post-review entries' leaves them out. Every other section below uses the shipped lists.

## E0 (arXiv:2611.34924, v1 -> v3, offline)

headline_drift = True; high flags: `ABSTRACT_SENTENCE_REMOVED`, `HEADLINE_TERM_DROPPED`; high dropped terms: ['canonical poisson brackets', 'closed form expression', 'finite closed form', 'graviton pair creation']

## Per-flag counts (v0.2, high severity, first -> latest, papers)

A 'hit' is a labelled-yes paper with this high flag; a 'false alarm' is a labelled-no paper with it.

| Flag | Hits (of yes) | False alarms (of no) | Sole high flag on a false alarm |
|---|---|---|---|
| `ABSTRACT_ALTERNATIVE_DROPPED` | 1/21 | 0/59 | 0 |
| `ABSTRACT_CLAIM_WEAKENED` | 4/21 | 0/59 | 0 |
| `ABSTRACT_SCOPE_NARROWED` | 4/21 | 1/59 | 1 |
| `ABSTRACT_SENTENCE_REMOVED` | 8/21 | 0/59 | 0 |
| `HEADLINE_TERM_DROPPED` | 12/21 | 0/59 | 0 |
| `NUMBER_CHANGED` | 3/21 | 0/59 | 0 |

New flags at medium severity (any label, papers): `ABSTRACT_SCOPE_NARROWED` 11, `ABSTRACT_ALTERNATIVE_DROPPED` 0, `ABSTRACT_CLAIM_WEAKENED` 5

## Remaining misses (label yes, v0.2 no headline drift)

- 2305.18122 (v0.1 missed); medium flags: `ABSTRACT_SCOPE_NARROWED`, `EQUATIONS_REMOVED`, `SECTION_REMOVED`, `TITLE_CHANGED`
- 2406.16183 (v0.1 caught); medium flags: `HEADLINE_TERM_DROPPED`, `TITLE_CHANGED`
- 2409.03786 (v0.1 missed); medium flags: `EQUATIONS_REMOVED`

## Remaining false alarms (label no, v0.2 headline drift)

- 2312.02712 (v0.1 not flagged); high flags: `ABSTRACT_SCOPE_NARROWED`
  - `ABSTRACT_SCOPE_NARROWED`: ["intramolecular [before 'nmr']"]

## Changes against v0.1

- 2309.01805 label no: v0.1 True -> v0.2 False; v0.2 high flags: none
- 2310.16126 label yes: v0.1 False -> v0.2 True; v0.2 high flags: `ABSTRACT_SCOPE_NARROWED`
- 2312.02712 label no: v0.1 False -> v0.2 True; v0.2 high flags: `ABSTRACT_SCOPE_NARROWED`
- 2401.01791 label no: v0.1 True -> v0.2 False; v0.2 high flags: none
- 2406.16183 label yes: v0.1 True -> v0.2 False; v0.2 high flags: none
- 2501.16773 label yes: v0.1 False -> v0.2 True; v0.2 high flags: `ABSTRACT_SCOPE_NARROWED`
- 2512.15909 label yes: v0.1 False -> v0.2 True; v0.2 high flags: `ABSTRACT_CLAIM_WEAKENED`
- 2604.14611 label no: v0.1 True -> v0.2 False; v0.2 high flags: none
- 2605.25687 label yes: v0.1 False -> v0.2 True; v0.2 high flags: `ABSTRACT_ALTERNATIVE_DROPPED`

Quotes are cut to 15 words; no abstract text is reproduced beyond that.
