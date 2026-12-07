# Sample log (v0.3 validation, A5)

Built by build/build.py (adapted from v02_validation/build/build.py), blind to the tool.

## Pools (dedupe, latest_version>=2, negative-pool positive-word-stem removal, as before)
{
 "positive": {
  "api_hits": 13616,
  "unique": 13616,
  "before_exclusion": 13245,
  "after_exclusion": 13145,
  "excluded": 100
 },
 "negative": {
  "api_hits": 9875,
  "unique": 9875,
  "before_exclusion": 9510,
  "after_exclusion": 9410,
  "excluded": 100
 }
}

Excluded papers: 200 (E1 80 + v0.2 120). Pool size before/after exclusion: positive 13245 -> 13145; negative 9510 -> 9410. Excluded from pools (overlap actually present): 200.
Latest_version >= 2 verified for all 360; latest version pinned from pools.json.

## Sampling
numpy 2.5.3, default_rng(20261209), one generator; permutation over positive pool then negative pool; first 180 each. Key/item order: default_rng(779).permutation(360) over sample order (positive 180, negative 180).

## Fetch
export.arxiv.org/abs/<id>v<N> (titles and abstracts), 3.2 s apart, backoff on errors. Fallbacks to arxiv.org / failures: none
Papers with a missing abstract/title (v1 or latest): 0
Papers whose v1 and latest abstracts are identical: 230 of 360

## Deviations
Fetch cache file build/fetch_cache.jsonl added so the run could resume; blind_input contains abstracts only (titles kept in private/abstracts.jsonl), per instructions.
