# preprint-drift

A small, deterministic tool that takes an arXiv identifier, fetches **every version**, and reports what
changed in the *headline* of the paper: title, abstract sentences, key terms and numbers, section headings,
displayed equations, the comments field, and AI-assistance disclosures.

It produces a stable **JSON report** (for agents) and a short **Markdown report** (for humans).
No LLM calls, no paid APIs. MIT licensed.

**Why it exists.** Papers change between versions, but headlines and press coverage often keep repeating the
first one. In arXiv:2611.34924 a closed-form "Li_2" graviton-pair amplitude was in the v1 abstract and body;
v2 and v3 removed it. This tool flags that kind of change automatically.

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
```

Options: `--watch TERM` (repeatable or comma-separated), `--json PATH`, `--md PATH` (`-` means stdout),
`--from N`, `--to M`, `--cache-dir DIR`, `--no-cache`, `--offline`, `--quiet`.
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

## Flags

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
`ai_disclosure`; never the full text), `pairs` (`{from, to, flags}`), `first_to_latest`, `headline_drift`
(any high flag in `first_to_latest`), `drift_score` (0 to 100: high 10, medium 4, low 1, info 0, summed over
`first_to_latest` and capped), `watch_terms` (term to a count per version), `notes`, `disclaimer`.
Each flag is `{code, severity, from_version, to_version, detail, evidence}`; `detail.summary` is always present,
`evidence` is a list of quoted strings. See [AGENTS.md](AGENTS.md) for how an agent should read it.

## Measured accuracy (pre-registered test, v0.1.0)

On 80 multi-version arXiv preprints with blind labels (PROTOCOL.md, eval/), the headline verdict caught
**15 of 21** papers with a substantive abstract change (recall 0.71, Wilson 95% 0.50 to 0.86) and raised
**3 false alarms in 59** papers without one (0.05, 0.02 to 0.14). The registered pass marks were recall at least
0.80 and false alarms at most 0.20, so **the accuracy claim failed on recall**. All six misses were narrowings of
scope that the tool flags only at medium severity; read medium flags before concluding "no drift".

v0.2 adds the scope, alternative and weakening flags for those cases. Its numbers on the same 80 papers are in
`dev/dev_results.md` (run `python dev/score_dev.py`); they are **in-sample development results, not a
validation**, because the v0.2 rules were built on those papers. The v0.2 accuracy claim is decided by a
separate pre-registered test on a fresh sample.

## Limits

* Text comparison only. It cannot tell a correction from a retraction, and it does not read figures.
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
python -m pytest -q -m network tests/test_live.py   # one live check of arXiv:2611.34924 (about 30 s)
```

Test fixtures are hand-written synthetic pages. Never add real arXiv text to the repository: arXiv's default
licence does not allow redistribution.

## AI disclosure

This tool was written with the help of Claude (Anthropic), working from a specification by the author. The
author is responsible for the code and its use.

## Citation

See CITATION.cff. Paper: Sarin, T. (2026). "Preprint Drift: tracking how headline claims change between preprint versions." Zenodo preprint, doi:10.5281/zenodo.24911958. Software: doi:10.5281/zenodo.24911941 (v0.1.0; all versions doi:10.5281/zenodo.24911940).

## Licence

MIT. Copyright (c) 2026 Taj Sarin, Tempus Innovation Corp.
