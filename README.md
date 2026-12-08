# preprint-drift

A small, deterministic tool that takes an arXiv identifier, fetches **every version**, and reports what
changed in the *headline* of the paper: title, abstract sentences, key terms and numbers, section headings,
displayed equations, the comments field, and AI-assistance disclosures.

It produces a stable **JSON report** (for agents) and a short **Markdown report** (for humans).
No LLM calls, no paid APIs. MIT licensed.

**Why it exists.** Papers change between versions, but headlines and press coverage often keep repeating the
first one. In arXiv:2611.34924 a closed-form "Li_2" graviton-pair amplitude was in the v1 abstract and body;
v2 and v3 removed it. This tool flags that kind of change automatically.

**The verdict (v0.3).** `headline_drift` answers one question: *was a substantive claim, result or number of
the first abstract removed or changed in the latest one?* It is decided by a small, transparent score that reads
the change at several resolutions at once (see "How the verdict works"). The flags explain what changed; they
no longer decide the verdict.

> A flag means *text changed*, not that anything was wrong. Revisions are normal. Read the authors' comments
> field before drawing conclusions.

## Install

```bash
pip install .            # from a clone; needs Python 3.10+
pip install ".[test]"    # adds pytest and jsonschema for the test suite
```

## Use

```bash
preprint-drift 2611.34924                                  # Markdown report on stdout
preprint-drift 2611.34924 --watch "Li_2,closed form"       # also count these terms in every version
preprint-drift https://arxiv.org/abs/2611.34924v2 --json report.json --md report.md
preprint-drift hep-th/9901001 --from 1 --to 3 --json -     # JSON on stdout, versions 1..3 only
preprint-drift 2611.34924 --offline                        # cache only; fails cleanly if something is missing
preprint-drift 2611.34924 --abstract-only                  # fetch only the abstract pages (same verdict)
```

Options: `--watch TERM` (repeatable or comma-separated), `--json PATH`, `--md PATH` (`-` means stdout),
`--from N`, `--to M`, `--cache-dir DIR`, `--no-cache`, `--offline`, `--abstract-only`, `--quiet`.
`--abstract-only` never requests full texts: the verdict, score and summary are identical to full mode (checked
on all 200 development papers, `dev/abstract_only_check.md`); only the body-level flags (sections, equations,
full-text term counts) are skipped.
With neither `--json` nor `--md`, Markdown goes to stdout.

**Exit codes:** `0` no headline drift, `1` headline drift found, `2` error (bad id, fetch failure, offline
cache miss), `3` only one version exists (nothing to compare; a report is still written).

## What it fetches (and how politely)

* **Deliberate deviation from the spec.** The spec says to try `export.arxiv.org` first and use it. Instead the
  version list is read from the "Submission history" on both `export.arxiv.org/abs/<id>` (first) and
  `arxiv.org/abs/<id>`, and the longer list wins, because the export mirror can lag (on 7 Dec 2026 it listed
  only v1 of a 3-version paper that arxiv.org listed as v1 to v3). Cost: one extra request per run. If only
  the mirror answers, or the mirror's list was shorter, the report's `notes` say so.
* Per version: metadata from `export.arxiv.org/abs/<id>vN`; full text from `arxiv.org/html/<id>vN`
  (LaTeXML), else `arxiv.org/pdf/<id>vN` via `pypdf`, else the abstract page only. The route used is
  recorded per version (`html`, `pdf`, `abs-only`).
* A User-Agent naming the tool and repo, at least 3 seconds between network requests (also between runs: the
  time of the last request is stored in `.last_request` in the cache directory; with `--no-cache` it is
  stored in the default cache directory), retries with backoff on 429/5xx (max 3), 60 s timeout.
* Cache in `~/.cache/preprint-drift/<id>/v<N>/`. Versions are immutable so cached files never expire; the
  version list is re-fetched each run unless `--offline` (the report then notes that it may be stale). A
  non-PDF 200, an empty body or a failed full-text fetch is never cached as final: it leaves a short
  `full.none` marker that online runs retry and only `--offline` trusts.
* Accepts ids, URLs and scheme-less URLs (`arxiv.org/abs/2611.34924v2`). If the report cannot be written the
  exit code is 2.

## How the verdict works (v0.3, multi-resolution)

A one-word edit can change a claim ("two examples" -> "an example", "4.2" -> "4.3", "for every graph" -> "for
every planar graph") while a full rewrite can leave every claim standing. So v0.3 looks at the change from the
first to the latest abstract (and title) at five resolutions, all on **cleaned** text:

* **Cleaning first.** LaTeX commands and macro fragments, `$` signs, braces, URLs (and arXiv's "this http URL"),
  DOIs, arXiv ids, e-mails and HTML tags are removed or unwrapped (`\emph{X}` -> X, `\frac{1}{2}` -> 1/2, Greek
  letters -> their names); quotes, dashes, accents, case, "percent", thousands separators and British spellings
  are unified. A change that only touches markup scores exactly 0. (All seven v0.2 false alarms on its
  validation sample came from such tokens.)
* **R1 character:** did the cleaned abstract change at all, and what share of its characters changed. An
  abstract that is unchanged after cleaning scores exactly 0, whatever happened to the title (the label question
  is about the abstract; title changes are still reported).
* **R2 word:** share of content words (stop words removed, lightly stemmed) removed or added.
* **R3 sentence:** older sentences with no match whose content words are also gone ("lost"); unmatched and
  added sentences and changed claim sentences are computed too.
* **R4 claim atoms:** the small words and numbers that carry a claim: numbers (digits, number words, exponents,
  glued units such as 10x or 40K; years only in a year context), quantifiers and strength words, hedges,
  negations, comparatives and superlatives, direction words (increase vs decrease), claim-verb strength
  (prove/show vs suggest/indicate, only after "we", "our results" and the like) and scope phrases ("only", "for
  every planar graph", "in the dilute limit", "with ...", "under ...", "that/which ..." after a noun; not "for
  example", not an aside after a comma). Atoms are split by what happened to them: **lost** (an atom of the older
  abstract is gone or changed, or numbers were swapped round or a negation moved inside a lightly edited
  sentence), **inserted** (new, inside a sentence that was already there: the claim was narrowed, hedged or
  strengthened) and **detail** (new, in a brand-new sentence). The labelling question asks what was removed or
  changed, and calls added detail "no", so detail atoms are computed and shown but are not in the model.
  **Deviation from the spec:** SPEC v0.3 says atoms of *claim sentences*; v0.3.0 reads atoms in **every abstract
  sentence**, because on the development papers the claim-cue filter missed number changes in result sentences
  without a cue word (for example "we forecast a 5.8% ..."). The claim-sentence version is still computed
  (`claim_atoms_*`) for comparison. The lists are in `src/preprint_drift/atoms.py`.
* **R5 title:** title changed; title words dropped.

The score is one logistic regression on a few of these features (standardised; at most 10 allowed), fitted on 200
labelled development papers. The feature set and L2 strength were chosen by cross-validation from four reasoned
sets (`dev/dev_results_v03.md`). The block below is written by `dev/fit_v03.py` from
`src/preprint_drift/model_v03.json` (z(.) subtracts the stored development mean and divides by the standard
deviation):

<!-- formula:start (written by dev/fit_v03.py) -->
`drift_score = logistic(0.810 + 0.797 z(log(1+sent_lost)) + 0.703 z(log(1+atoms_lost)) + 0.629 z(log(1+atoms_inserted)))`

`headline_drift = drift_score >= 0.3998` (both compared at 4 decimals)

Features in the model (every other feature is computed and reported in `score_features`):

* `sent_lost`: older abstract sentences with no match whose content is also gone
* `atoms_lost`: claim atoms of the older abstract that are gone or changed
* `atoms_inserted`: claim atoms added inside an existing sentence (narrowed, hedged, strengthened)
<!-- formula:end -->

The report lists the features that pushed the score up the most (`top_contributors`, each with its evidence,
for example `removed number: 4.2`, `added number: 4.3`) and a one-line `what_changed` summary built from them
without any language model ("What changed: number '4.2' became '4.3'.").

## Flags (explanations)

The flags below are kept from v0.1/v0.2. They explain what changed; since v0.3 they never change the verdict.

| Code | Severity | Meaning |
|---|---|---|
| `TITLE_CHANGED` | medium | Title differs (case and spacing ignored). |
| `ABSTRACT_SENTENCE_REMOVED` | high | Content loss (sentences are paired one-to-one, best score first, so a kept sentence cannot absorb a removed one): no unpaired counterpart with similarity >= 0.6 **and** under half of the sentence's content words (normalised, lightly stemmed) appear anywhere in the newer abstract. |
| `ABSTRACT_SENTENCE_RESTRUCTURED` | low | No similar sentence (< 0.6) but at least half of its content words survive: merged, split or restructured, not removed. |
| `ABSTRACT_SENTENCE_ADDED` | low | Newer abstract sentence with no counterpart. |
| `ABSTRACT_SENTENCE_REWORDED` | low | Best similarity 0.6 to 0.95. Evidence shows both. |
| `ABSTRACT_SCOPE_NARROWED` | high / medium | (v0.2) In a matched sentence pair, the newer sentence adds restricting content: a restricting phrase (only, solely, provided that, assuming, under the assumption, unless, except, restricted to, limited to, in the case of, whenever, if and only if), a restrictive where/when/with phrase with new words, or new modifier words directly before a kept noun ("every lattice" -> "every cubic lattice"). `detail.inserted` lists them. Always medium when the only evidence is a "with" phrase (it may just name a method) or a modifier inside a definite noun phrase ("the classical inequality"); `detail.strong_evidence` says which. |
| `ABSTRACT_ALTERNATIVE_DROPPED` | high / medium | (v0.2) An item of a coordinated list ("X or Y", "X, Y and Z", "X/Y") in the older sentence is gone from the newer sentence and from the whole newer abstract, while another item stays. `detail.dropped`. |
| `ABSTRACT_CLAIM_WEAKENED` | high / medium | (v0.2) A strength word (every, all, any, each, always, never, general, arbitrary, canonical, unique, universal, exactly, completely, fully, entirely, optimal, "for the first time", ...) is gone, or a hedge (may, might, could, possibly, likely, approximately, partially, in some cases, to some extent) is added. `detail.removed_words`, `detail.hedges_added`. |
| `TERM_RENAMED` | low | (v0.2) A key term was replaced by the same new word in every matched sentence that held it, in at least two sentences ("buffer" -> "queue" throughout). Reported instead of `HEADLINE_TERM_DROPPED`. |
| `HEADLINE_TERM_DROPPED` | high / medium | A key term of the older abstract is gone from the newer abstract. High only if also gone from the newer body text (full text without references and acknowledgments) **and** both versions used the same full-text route; otherwise medium (with a `note` when the routes differ). Reordering a phrase is not a drop. A single general word (a verb, gerund, adjective or adverb such as construct, employ, applicable, evaluate, distinct, minimum) is never high on its own (v0.2). Up to 12 per comparison, longest phrases first. |
| `WATCH_TERM_CHANGED` | high / medium / low | Your `--watch` term count changed. Counted with and without references/acknowledgments (both reported); severity uses the body-only count. High if it went from above 0 to 0 on the same readable route (never when a side is `abs-only`); medium (with a `note`) if the route changed; low otherwise. |
| `NUMBER_CHANGED` | high | A number in an abstract sentence (prose or inline math, including `\pm` uncertainties) is missing from its counterpart. Trailing zeros (1.4 and 1.40), en-dash minus signs and `per cent`/`percent`/`%` are normalised first; asymptotic notation (O(1), O(n log n), \Theta, \Omega) is math, not a number, and O(1) counts as the same as "constant" (v0.2). High because it is a headline result, whether or not the old value appears elsewhere. |
| `ABSTRACT_NEGATION_CHANGED` | high / low | A negation (not, no, cannot, fail to, does not, did not, absence of, without) was added or removed between matched abstract sentences. High only for a polarity flip: the negated clause's content words are still in the other sentence (`detail.polarity_flip`). A negated clause deleted or added outright is low (v0.2). |
| `SECTION_REMOVED` / `SECTION_ADDED` | medium / low | Section headings, compared after dropping numbering. |
| `EQUATIONS_REMOVED` | medium / low | Display equations (HTML route) that vanished. Medium if 3 or more, or 10% or more. |
| `COMMENTS_CHANGED` | info | The arXiv comments field differs; evidence is the new text. |
| `AI_DISCLOSURE_PRESENT` | info | AI-related phrases found in some version (once per report). Reported, not judged. |
| `AI_DISCLOSURE_CHANGED` | medium | The set of such phrases differs between two versions. |
| `FULLTEXT_UNAVAILABLE` | info | A version fell back to the abstract page only. |

The three v0.2 sentence flags run on every matched sentence pair (reworded, near-identical, and restructured
sentences with their best match), using a word-level alignment (difflib on lightly stemmed tokens). They are
**high** when the older sentence is a claim sentence (it contains a claim cue such as show, prove, demonstrate,
establish, find, obtain, derive, conclude, confirm, predict, imply, coincide, equal, satisfy, achieve,
outperform, theorem, result, "for the first time") and **medium** otherwise; a restructured sentence matched
with similarity under 0.6 is medium because its alignment is unreliable, unless the older sentence's content is
contained in the newer one (a long clause was added). Words of one family match ("observation" and
"observational"), idioms are not strength words ("each other", "general relativity", "any" after a negation),
hedge synonyms offset each other ("about" and "approximately"), "almost surely" is a technical term, and "May"
in mid-sentence is the month. A spelling or hyphenation fix ("recieves" -> "receives", "non linear" ->
"nonlinear") is not a dropped term, a LaTeX "--" range is the same as "-", and a number right after a LaTeX
command (`\approx 0.5`) is a number. The word lists are in
`src/preprint_drift/claims.py`.

All comparisons use one normalisation: Unicode NFKC (fixes ligatures), lower case, hyphens and dashes between
words become spaces (a minus sign before a number is kept), thousands separators are removed, whitespace inside
math is removed, and LaTeX font wrappers (`{\rm X}`, `\mathrm{X}`, `\operatorname{X}`, `\text{X}`) are unwrapped. Watch
terms are normalised the same way. AI-disclosure hits for "Claude", "Gemini" and "Llama" need a model or company
context word (so "Claude Shannon" is not a hit).

Key terms are (a) inline-math tokens in the abstract, (b) 1 to 3 word content phrases after removing about 480
stop and generic academic words, and (c) numbers with their next word. Every consecutive pair is compared,
plus first to latest.

## JSON report

Validated by [`schema/report.schema.json`](schema/report.schema.json). Top level: `tool`, `generated_at`,
`arxiv_id`, `versions` (title, abstract, comments, date, size, route, `n_headings`, `n_equations`,
`ai_disclosure`; never the full text), `pairs` (`{from, to, flags}`), `first_to_latest`, **`headline_drift`**
(v0.3 verdict), **`drift_score`** (0 to 1), `threshold`, **`what_changed`** (one line), `top_contributors`
(`{feature, resolution, description, value, contribution, evidence}`, largest first), `score_features` (every
v0.3 feature value), `abstract_only`, `flag_score` (the old 0 to 100 weighted flag sum: high 10, medium 4, low 1;
informative only), `watch_terms`, `watch_terms_body_only`, `notes`, `disclaimer`.
Each flag is `{code, severity, from_version, to_version, detail, evidence}`; `detail.summary` is always present,
`evidence` is a list of quoted strings. See [AGENTS.md](AGENTS.md) for how an agent should read it.

## Measured accuracy

**Read this section carefully: in-sample, cross-validated and validation numbers are different things.**

* **v0.1.0, pre-registered test (validation).** 80 papers, blind labels: recall 15/21 = 0.71, false alarms
  3/59 = 0.05. The registered pass marks were recall >= 0.80 and false alarms <= 0.20: **failed on recall**.
* **v0.2.0, pre-registered test (validation).** 120 fresh papers: recall 26/33 = 0.79, false alarms 7/87 = 0.08:
  **failed on recall** (by one paper). A one-line baseline, "whole-abstract similarity ratio < 0.95", did better
  (29/33, 6/87).
* **v0.3.0, development only (NOT a validation).** v0.3 was built and fitted on those same 200 papers (both
  earlier tests are spent). **Honest development estimate = fully nested 5-fold cross-validation** (feature set,
  L2 strength and threshold all chosen inside each outer fold, on its training part only): recall **46/54 =
  0.85** (Wilson 95% 0.73 to 0.92), false alarms **11/146 = 0.08** (0.04 to 0.13); among negatives whose abstract
  actually changed, 11/34. On the same 200 papers the registered ratio baseline gets 45/54 and 13/146 (12/34),
  and v0.2 gets 44/54 and 8/146. Rows that nest less (threshold only: 45/54, 9/146) or not at all (in-sample:
  45/54, 9/146) are in `dev/dev_results_v03.md` and are not honest estimates. Even the nested numbers are
  optimistic: word lists and several rules were written while looking at these papers or at an auditor's
  invented stress tests (all listed in `dev/dev_results_v03.md`).
* **v0.3.0 validation:** decided only by the pre-registered test on a fresh sample (PROTOCOL.md A5), run in
  `--abstract-only` mode. Until that result is published, treat v0.3 as unvalidated.

Older development tables: `dev/dev_results.md` (v0.2, `python dev/score_dev.py`). v0.3: `dev/dev_results_v03.md`
and `dev/features_v03.csv` (`python dev/fit_v03.py`).

## Limits

* Text comparison only. It cannot tell a correction from a retraction, and it does not read figures.
* The v0.3 score is fitted on 200 papers labelled by language models against one question; its weights carry
  that sample's habits. It has only three inputs, all counts, so it behaves close to a rule: an abstract change
  with a lost or changed atom, an atom inserted into an existing sentence, or a lost sentence is usually drift.
  A meaning change with no atom (a reworded result: "lies to the future" -> "lies outside", "wait-free" ->
  "lock-free", "chlorides" -> "bromides") is missed, and a full rewrite that rephrases a hedge, a negation or a
  scope phrase can be a false alarm.
* Equations come from LaTeXML `alttext`, so they exist only on the HTML route. Versions without an HTML
  rendering (often older papers) use the PDF: no equations, headings are a heuristic, and math such as
  `Li_2` is usually extracted as `Li2`, so watch terms may miss it. When two versions used different routes,
  section and equation comparison is skipped and a note says so.
* Sentence splitting and key-term extraction are simple rules. Expect some noise; the evidence is quoted so
  you can judge it.
* Watch terms are literal, case-insensitive, and counted in full text plus abstract. A comma always separates
  terms, so a term cannot contain one.
* Only the English-language heuristics and the AI phrase list in `extract.py` are built in.

## Development

```bash
pip install -e ".[test]"
python -m pytest -q                              # offline suite, no network, synthetic fixtures only
python dev/fit_v03.py                            # refit the v0.3 scorer on the 200 development papers (local caches)
python dev/check_abstract_only.py                # --abstract-only vs full mode on the same papers
python -m pytest -q -m network tests/test_live.py   # one live check of arXiv:2611.34924 (about 30 s)
```

Test fixtures are hand-written synthetic pages. Never add real arXiv text to the repository: arXiv's default
licence does not allow redistribution.

## AI disclosure

This tool was written with the help of Claude (Anthropic), working from a specification by the author. The
author is responsible for the code and its use.

## Citation

See CITATION.cff. Paper: Sarin, T. (2026). "Preprint Drift: tracking how headline claims change between preprint versions." Zenodo preprint, version 2, doi:10.5281/zenodo.24925720 (all versions doi:10.5281/zenodo.24911957; version 1 doi:10.5281/zenodo.24911958). Software: v0.3.0 doi:10.5281/zenodo.24968182 (all versions doi:10.5281/zenodo.24911940; v0.1.0 doi:10.5281/zenodo.24911941). MCP server for AI agents: mcp_server/.

## Licence

MIT. Copyright (c) 2026 Taj Sarin, Tempus Innovation Corp.
