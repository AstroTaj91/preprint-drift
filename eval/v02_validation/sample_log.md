# Sample log (v0.2 validation, A3)

Built by build/build.py, blind to the tool (nothing under src, tests, e1, labels read or run).

## Queries reused
94 queries from eval_build/pools.json (monthly windows 2023-01..2026-11, positive and negative) reused unchanged; pools not re-queried.

## Pools (same filtering as eval_build/sample.py: dedupe, latest_version>=2, negative-pool positive-word-stem removal)
{
 "positive": {
  "api_hits": 13616,
  "unique": 13616,
  "before_exclusion": 13245,
  "after_exclusion": 13205,
  "excluded": 40
 },
 "negative": {
  "api_hits": 9875,
  "unique": 9875,
  "before_exclusion": 9510,
  "after_exclusion": 9470,
  "excluded": 40
 }
}

Pool size before/after exclusion of the 80 E1 papers (eval/sample.csv): positive 13245 -> 13205; negative 9510 -> 9470. Total excluded: 80.
Latest_version >= 2 verified for all 120 sampled; latest version pinned from pools.json at draw time.

## Sampling
numpy 2.5.3, default_rng(20261208), one generator; rng.permutation over positive pool then negative pool; first 60 each. Key/item order: default_rng(778).permutation(120) over sample order (positive 60, negative 60).

## Fetch
export.arxiv.org/abs/<id>v<N>, 3.2 s apart, backoff on errors. Fallbacks to arxiv.org / failures: none
Papers with a missing abstract (v1 or latest): 0
Papers whose v1 and latest abstracts are identical: 67 of 120

## Deviations
none
