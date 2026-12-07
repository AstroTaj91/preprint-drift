# AGENTS.md: calling preprint-drift from an AI agent

## Call it

```bash
preprint-drift <arxiv-id-or-url> [--watch "term1,term2"] --json - --quiet
```

* `--json -` writes the report to stdout; `--quiet` keeps stderr empty. Use `--json PATH` to write a file.
* Accepts `2611.34924`, `hep-th/9901001`, any `vN` suffix (ignored; use `--from/--to`), and abs/pdf/html URLs.
* Put the claim you are checking in `--watch`, for example the closed-form formula name or a headline number.
* Add `--abstract-only` to fetch only the abstract pages: same verdict, score and summary as full mode, fewer
  requests; body-level flags (sections, equations, full-text term counts) are skipped.
* Add `--offline` to re-run from the cache without touching the network. Never remove the built-in 3 second
  delay or hammer arXiv in a loop; run ids one after another.

## Exit codes

| Code | Meaning | What to do |
|---|---|---|
| 0 | No headline drift | Report "no headline drift", still mention `notes`. |
| 1 | Headline drift found | Read `what_changed`, `top_contributors`, then the `high` flags. |
| 2 | Error | stderr says why (bad id, network, offline cache miss). No report was written. |
| 3 | Only one version | Nothing to compare. A report is written; say so. |

Exit 1 is a normal result, not a failure.

## Read the JSON in this order

1. `headline_drift` (bool), `drift_score` (0 to 1) and `threshold`: the v0.3 verdict, first -> latest, from
   titles and abstracts only (`headline_drift` is `drift_score >= threshold`, both at 4 decimals; an abstract that
   is unchanged after cleaning gives 0 even if the title changed).
   Then `what_changed` (one plain-English line; quote it) and `top_contributors` (list, largest first:
   `{feature, resolution R1..R5, description, value, contribution, evidence}`; `contribution` is on the
   log-odds scale; `evidence` holds atoms such as `removed number: 4.2` or removed sentences, cut to 12 words).
   Claim atoms are split into `atoms_lost` (gone or changed), `atoms_inserted` (added inside an existing
   sentence) and `atoms_detail` (in new sentences; shown but not scored).
   `score_features` has every feature value. `flag_score` is the old 0 to 100 weighted flag sum and decides
   nothing. The score is fitted on 200 development papers and is **not yet validated** (README, "Measured
   accuracy"); say so when you report it.
2. `first_to_latest.flags` (explanations; since v0.3 they never decide the verdict): each flag is `{code, severity, from_version, to_version, detail, evidence}`.
   * `severity`: `high`, `medium`, `low`, `info`.
   * `detail.summary` is always a one-line sentence; other `detail` keys depend on `code`
     (for example `HEADLINE_TERM_DROPPED` has `term`, `kind`, `in_newer_full_text`, `in_newer_body_text`,
     `count_old_full_text`, `count_new_full_text`, `count_new_body_text`; `WATCH_TERM_CHANGED` has `term`,
     `counts` and `counts_body_only`, keyed by version number). "Body" means the full text without the
     references/bibliography and acknowledgments; severity uses body-only counts.
   * `evidence` is a list of quoted strings: the removed sentence, old and new title, the new comments, etc.
   * v0.2 sentence flags (`ABSTRACT_SCOPE_NARROWED`, `ABSTRACT_ALTERNATIVE_DROPPED`, `ABSTRACT_CLAIM_WEAKENED`)
     have `evidence` = [older sentence, newer sentence] and `detail.claim_sentence` (true makes them high),
     `detail.loose_pair` (true caps them at medium), `detail.strong_evidence` for scope (false: only a "with"
     phrase or a modifier in a definite noun phrase, always medium), plus `inserted`, `dropped`, or `removed_words` and
     `hedges_added`. Quote the inserted or dropped words when you report them.
   * `TERM_RENAMED` (low) has `term` and `renamed` (old word -> new word): a consistent rename, not a loss.
   * `ABSTRACT_NEGATION_CHANGED` has `polarity_flip`; only a flip is high.
3. `pairs[i].flags` for the version-by-version story (a change added in v2 and reverted in v3 shows in the
   pair but not in `first_to_latest`).
4. `watch_terms`: term to a list of counts in the same order as `versions` (whole text). `watch_terms_body_only`
   is the same without references and acknowledgments.
5. `versions[i].route`: `html`, `pdf` or `abs-only`. Only `html` has equations; `abs-only` means the
   full text was unreadable (a `FULLTEXT_UNAVAILABLE` flag is also present) or was not fetched
   (`abstract_only` true; no `FULLTEXT_UNAVAILABLE` flag then). Severity caps in the code:
   `HEADLINE_TERM_DROPPED` and `WATCH_TERM_CHANGED` are high only when both versions have readable full text
   from the same route (`html` and `html`, or `pdf` and `pdf`); an `abs-only` side or a route change caps them
   at medium. `NUMBER_CHANGED`, `ABSTRACT_NEGATION_CHANGED` and the v0.2 sentence flags come from abstract text
   alone, so the route never caps them.
6. `notes` (routes, fallbacks, cache hits) and `versions[i].ai_disclosure` (phrase plus context).

The full structure is in `schema/report.schema.json`. The report never contains the paper's full text.

## Flag codes

`TITLE_CHANGED`, `ABSTRACT_SENTENCE_REMOVED`, `ABSTRACT_SENTENCE_ADDED`, `ABSTRACT_SENTENCE_REWORDED`,
`ABSTRACT_SENTENCE_RESTRUCTURED`, `ABSTRACT_SCOPE_NARROWED`, `ABSTRACT_ALTERNATIVE_DROPPED`,
`ABSTRACT_CLAIM_WEAKENED`, `TERM_RENAMED`,
`HEADLINE_TERM_DROPPED`, `WATCH_TERM_CHANGED`, `NUMBER_CHANGED`, `ABSTRACT_NEGATION_CHANGED`,
`SECTION_REMOVED`, `SECTION_ADDED`,
`EQUATIONS_REMOVED`, `COMMENTS_CHANGED`, `AI_DISCLOSURE_PRESENT`, `AI_DISCLOSURE_CHANGED`,
`FULLTEXT_UNAVAILABLE`. Meanings and severities are in the README.

## Rules for reporting results

* A flag means the text changed. It is **not** evidence of error, misconduct or retraction. Say what changed,
  quote `evidence`, and point to `COMMENTS_CHANGED` evidence (authors often explain the change).
* Cite the versions: "removed between v1 and v2", with the `from_version` and `to_version` of the flag.
* `AI_DISCLOSURE_*` flags only report phrases found; do not infer how AI was used or whether it was proper.
* `headline_drift` can disagree with the flags (drift with no high flag, or a high flag with no drift). Report
  the verdict, and show the flags as what changed. If the only contributors are a title change or scope phrases
  in a heavy rewrite, check the evidence before calling it drift; the atom extractor is rule-based.
* The v0.2 sentence flags are word rules, not understanding: a narrowing flag can also mark a sharpened or
  clarified claim. Show both sentences and let the reader judge; never call it a retraction.
* Do not copy long passages of a paper into outputs; the report already truncates evidence in Markdown.
