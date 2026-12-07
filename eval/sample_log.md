# Sample log (E1.1)

Built 2026-12-07 by a script blind to the preprint-drift tool (tool not run, imported or read).

## Queries (arXiv API, https://export.arxiv.org/api/query, sortBy=submittedDate ascending, max_results=200, 3.2 s between requests, 429s retried with backoff)
Run per calendar month, 2023-01 to 2026-11 (47 windows), submittedDate (first-version date) bounded, paginated by start offset:
- Positive: `co:(error OR erratum OR withdrawn OR retracted OR removed OR corrected OR incorrect OR mistake OR flaw) AND submittedDate:[YYYYMM010000 TO YYYYMM<last day>2359]`
- Negative: `co:(typo OR typos OR "references added" OR "reference added" OR "minor changes" OR "minor revision" OR formatting OR "updated affiliation") AND submittedDate:[same window] ANDNOT co:(<the nine positive words>)`

## Pool sizes
- Positive: 13616 API hits, 13616 unique, 13245 with latest version >= 2 (pool size before sampling: 13245).
- Negative: 9875 API hits, 9875 unique, 9694 with >= 2 versions; 184 of those removed locally because the comment contained a positive-word stem (case-insensitive word-start match, e.g. "errors", "removing"; the API's ANDNOT did not catch these); pool size before sampling: 9510.

## Sampling
numpy 2.5.3 default_rng(20261207), one generator; positive pool permuted first (rng.permutation over the pool in API order: month ascending, then submittedDate ascending), then negative pool; first 40 of each taken. The >=2-version filter was applied before shuffling (equivalent to taking the first 40 with >=2 versions).

## Fetch
Each of 80 papers: v1 and latest-version abstract from https://export.arxiv.org/abs/<id>v<N> (3.2 s apart), abstract block parsed from the blockquote.abstract element, whitespace collapsed. Fallback to arxiv.org not needed unless noted below.

## Skipped papers / issues
- Papers skipped: 0
- Fetch failures needing the arxiv.org fallback or missing: []
- Papers where v1 and latest abstract text are identical: 42 of 80 (kept; protocol says labels, not pool, decide class).
