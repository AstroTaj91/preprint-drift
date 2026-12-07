# preprint-drift — build spec v0.1 (lead: Zeus, 7 Dec 2026)

## Goal
A small, deterministic, open-source (MIT) Python tool that takes an arXiv identifier, fetches every version,
and reports what changed in the *headline* of the paper between versions: title, abstract sentences, key
terms and numbers, section headings, displayed equations, the comments field, and AI-assistance disclosures.
Output is a stable JSON report (for agents) and a short Markdown report (for humans). No LLM calls.

Motivating case: arXiv:2611.34924 had a closed-form "Li_2" graviton-pair amplitude in its v1 abstract and body;
v2 and v3 removed it, while press coverage kept repeating it. The tool must flag that automatically.

## Package layout
```
preprint-drift/
  pyproject.toml            # name preprint-drift, package preprint_drift, console script `preprint-drift`, py>=3.10
  LICENSE (MIT, "Copyright (c) 2026 Taj Sarin, Tempus Innovation Corp.")
  README.md                 # what it does, install, CLI examples, JSON schema summary, limits, AI disclosure
  AGENTS.md                 # how an AI agent should call it and read the JSON (fields, flags, exit codes)
  schema/report.schema.json # JSON Schema for the report
  src/preprint_drift/
    __init__.py  (__version__ = "0.1.0")
    ids.py        # parse/normalise arXiv ids (new 2611.34924, old hep-th/9901001, with/without vN, URLs)
    fetch.py      # polite fetcher + on-disk cache
    extract.py    # HTML/PDF -> structured version record
    diff.py       # compare two version records -> list of Flag
    report.py     # assemble report dict, drift score, markdown rendering
    cli.py        # argparse CLI
  tests/
    fixtures/     # SYNTHETIC mini pages only (hand-written), never real arXiv text
    test_ids.py, test_extract.py, test_diff.py, test_report.py, test_cli.py
    test_live.py  # marked @pytest.mark.network, skipped by default
  .github/workflows/tests.yml  # runs offline tests on push
  action.yml                   # composite GitHub Action: run on a list of ids, upload reports (no issue creation)
```

## Fetching (fetch.py)
- Version list: parse the "Submission history" block on `https://arxiv.org/abs/<id>` (each `[vN]` with its
  date and size). Also accept `https://export.arxiv.org/abs/<id>` as a mirror (try export first; it is the
  host arXiv asks automated tools to use).
- Per version N: metadata from `https://export.arxiv.org/abs/<id>vN` (title, abstract, comments, subjects).
  Full text: try `https://arxiv.org/html/<id>vN` (LaTeXML HTML); if 404 or no body, fall back to
  `https://arxiv.org/pdf/<id>vN` and extract text with `pypdf`. Record which route was used.
- Politeness: a User-Agent naming the tool and repo URL; at least 3 s between network requests (arXiv's
  stated limit for automated access); retries with backoff on 429/5xx (max 3); timeout 60 s.
- Cache: `~/.cache/preprint-drift/<id>/v<N>/{abs.html,full.html|full.pdf}`; `--no-cache` and `--cache-dir`.
  Versions are immutable, so cached files never expire; the version list does (re-fetch it each run unless
  `--offline`).
- `--offline` uses only the cache and fails cleanly if something is missing.
- A fetch function is injectable (tests pass a fake that serves fixture files; no network in tests).

## Extraction (extract.py) -> VersionRecord (dataclass, JSON-serialisable)
Fields: `version` (int), `date` (ISO string from submission history), `size` (str), `route` ("html"|"pdf"|"abs-only"),
`title`, `abstract`, `abstract_sentences` (list), `comments`, `headings` (list of section heading strings, in order),
`equations` (list of normalised LaTeX strings from LaTeXML `alttext` of display math; empty for PDF route),
`text` (plain full text, used for term counts; NOT written to the report), `acknowledgments` (text of the
acknowledgments section if found), `ai_disclosure` (list of matched phrases with a 120-character context).
- Sentence splitting: simple regex that does not split inside "e.g.", "i.e.", "et al.", "Fig.", "Eq.", numbers
  like "3.5", or inline math `$...$`.
- Equation normalisation: strip whitespace, `\displaystyle`, `\,` `\;` `\!`, trailing punctuation, `\label{...}`.
- AI disclosure patterns (case-insensitive, word-bounded): ChatGPT, GPT-3/4/5/6 and "GPT-<n> <Name>", OpenAI o1/o3,
  Claude, Anthropic, Gemini, Bard, Copilot, Llama, Mistral, DeepSeek, Grok, Qwen, "large language model", "LLM",
  "AI assistant", "AI model", "language model", "generative AI". Report each hit with context; do not judge.

## Diffing (diff.py) -> list of Flag {code, severity, from_version, to_version, detail, evidence}
Compare every consecutive pair (v1->v2, v2->v3, ...) AND first->latest. Flags:
- `TITLE_CHANGED` (medium).
- `ABSTRACT_SENTENCE_REMOVED` (high): a sentence of the older abstract with no counterpart (best
  SequenceMatcher ratio < 0.6) in the newer abstract. evidence = the sentence.
- `ABSTRACT_SENTENCE_ADDED` (low), `ABSTRACT_SENTENCE_REWORDED` (low; best ratio 0.6–0.95, evidence both).
- `HEADLINE_TERM_DROPPED` (high if also gone from the newer full text, else medium): key terms of the older
  abstract absent from the newer abstract. Key terms = (a) all inline-math tokens in the abstract, (b) content
  1–3-grams after stopword removal that appear in the older abstract and are not generic (use a built-in list
  of ~300 generic academic words: "we", "paper", "show", "result", "propose", "method", "model", "new", ...),
  (c) numbers with their unit/next word. Report for each: present in newer full text? counts old vs new full text.
- `WATCH_TERM_CHANGED` (high if count goes from >0 to 0, else low): user-supplied `--watch` terms (repeatable or
  comma-separated), counted (case-insensitive, literal) in full text + abstract per version; detail has the
  count per version.
- `NUMBER_CHANGED` (high; amended 7 Dec 2026 by the lead after audit round 2 — a changed abstract number is a headline change): a number in the older abstract whose sentence counterpart in the newer abstract has
  a different number.
- `SECTION_REMOVED` (medium) / `SECTION_ADDED` (low): headings compared after normalising numbering.
- `EQUATIONS_REMOVED` (medium if >= 3 or >= 10% of the older display equations vanish): detail lists up to 10.
- `COMMENTS_CHANGED` (info): the comments field differs; evidence = new comments (authors often explain changes).
- `AI_DISCLOSURE_PRESENT` (info, once per report, any version) and `AI_DISCLOSURE_CHANGED` (medium).
- `FULLTEXT_UNAVAILABLE` (info) when a version fell back to abs-only.

## Report (report.py)
JSON top level: `tool` {name, version, url}, `generated_at` (UTC ISO), `arxiv_id`, `versions` (list of
VersionRecord minus `text` and minus full abstract? -> keep title, abstract, comments, date, route, counts of
headings/equations, ai_disclosure), `pairs` (list of {from, to, flags}), `first_to_latest` ({from, to, flags}),
`headline_drift` (bool: any high-severity flag in first_to_latest), `drift_score` (0–100: weighted flag sum,
high=10, medium=4, low=1, info=0, capped at 100), `watch_terms` (term -> counts per version), `notes` (list:
routes used, fallbacks, cache hits), `disclaimer` ("Automated text comparison. A flag means text changed, not that
anything was wrong. Revisions are normal; read the authors' comments field."). Validate against
schema/report.schema.json in tests.
Markdown: title line, one-line verdict ("Headline drift: YES — 2 abstract sentences removed, 3 headline terms
dropped" or "No headline drift"), a versions table (version, date, route, title changed?), then flags grouped
by pair with evidence quoted (truncate long evidence to 300 chars), then the disclaimer.

## CLI (cli.py)
`preprint-drift <arxiv-id-or-url> [--watch TERM ...] [--json PATH] [--md PATH] [--from N] [--to M]
[--cache-dir DIR] [--no-cache] [--offline] [--quiet]`
- With no --json/--md, print the Markdown to stdout. `--json -` prints JSON to stdout.
- Exit codes: 0 = no headline drift, 1 = headline drift found, 2 = error (bad id, fetch failure), 3 = only one
  version exists (nothing to compare; still writes a report).

## Tests (offline, pytest)
- Synthetic fixtures: a fake abs page with 3 versions in submission history; three fake LaTeXML HTML pages where
  v1 abstract has a sentence "We find a finite closed form $\operatorname{Li}_2$ amplitude." and v2/v3 drop it;
  v2 also removes a section and two equations; v3 changes the title; an acknowledgments section mentioning
  "GPT-6 Astra". Plus a PDF-route case using a tiny PDF made in the test with no network (or mock pypdf).
- Assert: correct flags and severities on each pair and first->latest; headline_drift True; exit code 1;
  watch term "Li_2" counts [n,0,0]; schema validates; one-version paper -> exit 3; offline with empty cache ->
  exit 2 and clear message; id parsing for new/old/URL/vN forms; sentence splitter does not split "et al." or
  "Eq. 3"; generic words never become headline terms; politeness delay enforced (fake clock).
- test_live.py (network, skipped by default): 2611.34924 with --watch "Li_2,closed form" -> HEADLINE_TERM_DROPPED
  or ABSTRACT_SENTENCE_REMOVED v1->v2 and watch counts >0 in v1, 0 in v3.

## Must NOT
- No LLM or paid API calls. No network in default tests. Never commit real arXiv text (licence: arXiv's
  default licence does not allow redistribution); fixtures are synthetic.
- No git commands, no pushes. Do not create files outside /home/claude/drift/preprint-drift.
- Keep it simple: standard library + requests + beautifulsoup4 + pypdf (+ jsonschema for tests only).

## Report back (under 200 words)
What you built, test count and result, anything in this spec you did not do or changed and why, and what you
did not run.

---

# Spec amendment v0.2 (lead: Zeus, 7 Dec 2026, ~09:20 Da Nang)
Why: the pre-registered E1 test was KILLED on recall (15/21). All 6 misses were scope narrowings inside abstract
sentences that still matched their old version closely (ratio often >= 0.9), so they were rated "reworded, low".
Development set: the 80 E1 papers (eval/labels_frozen.csv; cached records in ~/.cache/preprint-drift). Any number
measured on them is IN-SAMPLE and is reported only as development. The claim "v0.2 works" is decided by the
separate, pre-registered v0.2 validation test on a fresh sample (PROTOCOL.md A3), which the builder never sees.

## New flags (on every matched abstract sentence pair: REWORDED, RESTRUCTURED-with-best-match, and pairs with ratio > 0.95 that are not identical)
"Claim sentence" = the older sentence contains a claim cue (word-bounded, case-insensitive), e.g. show, prove,
demonstrate, establish, find/found, obtain, derive, conclude, confirm, predict, imply, coincide, equal, satisfy,
achieve, outperform, "for the first time", "we present the first", theorem, result(s). The builder keeps one
documented list. Severity of each new flag: HIGH in a claim sentence, MEDIUM otherwise.
- `ABSTRACT_SCOPE_NARROWED`: the newer sentence adds restricting content that the older one lacked:
  (a) a restricting phrase (only, solely, provided, assuming, under the assumption, unless, except, restricted to,
      limited to, in the case of, whenever, if and only if, where/when/with + a new clause or phrase that was not
      in the older sentence); or
  (b) modifier words inserted directly before a kept noun phrase (word-level alignment, e.g. "every lattice" ->
      "every cubic lattice"; invented example).
  Evidence: both sentences plus the inserted words.
- `ABSTRACT_ALTERNATIVE_DROPPED`: the older sentence has a coordinated list ("X or Y", "X and Y", "X, Y and Z",
  "X/Y") and one item's content words are absent from the newer sentence AND from the newer abstract.
- `ABSTRACT_CLAIM_WEAKENED`: a strength word in the older sentence is gone from the newer one (every, all, any,
  each, always, never, general, arbitrary, canonical, unique, uniquely, universal, necessarily, exactly,
  completely, fully, entirely, optimal, "the first", "for the first time"), OR a hedge is added (may, might,
  could, possibly, likely, approximately, partially, in some cases, to some extent). The builder keeps one
  documented list and may trim it if it causes false alarms on the development set, stating which words and why.

## Precision fixes
- Single generic words (verbs, gerunds, adjectives such as construct, employ, applicable, evaluate, distinct,
  minimum) never give a HIGH `HEADLINE_TERM_DROPPED`; extend the generic list and/or require that a single-word
  high term is a technical token or noun-like. Multi-word technical terms keep current behaviour.
- Consistent renaming: when an old term is replaced by the same new term in every matched sentence that held it
  (e.g. "buffer" -> "queue" throughout; invented example), emit `TERM_RENAMED` (low) instead of a dropped-term flag.
- Asymptotic notation (O(1), O(n log n), Theta(...)) is math, not a number; "O(1)" <-> "constant" is equivalent.
- `ABSTRACT_NEGATION_CHANGED` stays HIGH only for a polarity flip: the negated clause's content words are still
  present in the newer sentence. A negated clause deleted outright is left to the other flags.
- Existing HIGH flags (sentence removed, number changed, term dropped from full text) keep their behaviour unless
  one of the fixes above applies.

## Rules for the builder
- Rules must be general language rules. No word, phrase or threshold may be chosen to fit one development paper;
  every list entry must make sense for any field. The auditor checks this.
- Tests use invented sentences only (never real arXiv text), including at least 3 positive and 3 negative cases
  per new flag, and synthetic paraphrases that must NOT raise any new HIGH flag.
- Add `dev/score_dev.py`: runs the tool on the 80 development papers from the local cache (offline) and prints a
  confusion table for v0.1 behaviour (git tag v0.1.0-eval logic is not needed; use the stored E1 reports in
  /home/claude/drift/e1/reports for v0.1) and for v0.2, plus per-flag hit and false-alarm counts. Output written
  to dev/dev_results.md and clearly titled "IN-SAMPLE DEVELOPMENT RESULTS - not a validation".
- E0 must still pass: arXiv:2611.34924 v1->v3 still gives headline_drift true with the same high flags.
- Bump version to 0.2.0 (pyproject, __init__, report tool.version). Update README "Flags" table and AGENTS.md.
- Must NOT: read anything under /home/claude/drift/v02_validation/ or /home/claude/drift/labels*/; run git; touch
  eval/; weaken or delete existing tests (list any changed test and why); make network calls beyond the cache
  (if a cache miss forces a fetch, use the tool's polite fetcher, export.arxiv.org only, and say so).

---

# Spec amendment v0.3: multi-resolution drift (lead: Zeus, 7 Dec 2026, afternoon Da Nang)
Why: v0.2 failed its validation (recall 26/33) and a one-line baseline (whole-abstract SequenceMatcher ratio < 0.95)
beat both v0.1 and v0.2 (29/33, 6/87). Word rules alone see too little; change magnitude alone cannot see a one-word
narrowing ("two examples" -> "an example"). v0.3 reads the change at several resolutions at once and combines them
with one small, transparent, fitted scorer.

## Resolutions (features, each computed on cleaned abstracts, plus the title)
Cleaning first: strip LaTeX commands and macro fragments, URLs, DOIs, arXiv ids, emails, markup; normalise whitespace,
quotes, dashes, case. (All 7 v0.2 false alarms came from such tokens read as dropped terms.)
- R1 character: 1 - SequenceMatcher ratio of the cleaned abstracts (autojunk off).
- R2 word: fraction of content-word stems (stop words removed) added or removed, both directions.
- R3 sentence: count of old sentences with no match (removed), new sentences with no match (added), and claim
  sentences (v0.2 claim cues) whose content changed.
- R4 claim atoms: the multiset of "atoms" in claim sentences: numbers (digits and number words: one..twenty,
  dozens, hundred(s), thousand(s), single, double, twice, half), units with their numbers, quantifiers and strength
  words, hedges, negations, comparatives and superlatives (better, faster, first, largest, state-of-the-art ...),
  modal strength (prove/show vs suggest/indicate), and scope phrases ("in the ... limit", "for ...", "under ...",
  "with ...", "aged/older/younger than ...", "only", post-noun "that/which/whose" restrictions). Feature: number of
  atoms added, removed or changed between versions, and whether any changed atom is a number.
- R5 title: title changed (cleaned ratio < 0.98) and title content words dropped.
- Keep all v0.2 flags as explanations.

## Verdict
- drift_score = logistic(w . features), at most 10 features, fitted on the 200 development papers (E1 80 + v0.2
  validation 120, both already spent), L2-regularised, with feature standardisation; coefficients and threshold are
  stored in the package as plain numbers with the fitting script and data in dev/.
- headline_drift = drift_score >= threshold, where the threshold is chosen inside 5-fold stratified cross-validation
  (seed 20261207) to maximise recall subject to false-alarm <= 0.12 on held-out folds (a safety margin below 0.20).
- Identical cleaned abstracts and titles always give drift_score 0 and headline_drift false.
- The verdict depends only on the abstracts and titles. Body-level flags are kept as explanations and never change
  the verdict. An `--abstract-only` mode fetches only the abs pages; it must give the identical verdict and score.
- Report: drift_score, headline_drift, the ranked list of the atoms and flags that contributed most, and a one-line
  plain-English "what changed" summary built from them (no LLM).

## Rules for the builder
- Report cross-validated recall and false-alarm (out-of-fold, with Wilson intervals) on the 200 papers, the same for
  the baseline (ratio < 0.95) for comparison, and the fitted coefficients. In-sample numbers are labelled in-sample.
- Simple and readable: standard library plus numpy only for the fit (no scikit-learn needed); no LLM, no network model.
- Tests on invented text only; existing tests must keep passing except where v0.3 changes the verdict definition
  (list each such test and why).
- Same prohibitions as v0.2: never read /home/claude/drift/v03_validation/; no git; no network beyond the tool's own
  polite fetcher on a cache miss.

## Builder's disclosure (fix round 1, 7 Dec 2026): deviations in v0.3.0 from this amendment
- R4 reads claim atoms in **every abstract sentence**, not only claim sentences: on the development papers the
  claim-cue filter missed number changes in result sentences without a cue word ("we forecast a 5.8% ...").
  The claim-sentence version is still computed (`claim_atoms_*`) and was a candidate set before the audit.
- After the Fable 5.2 audit: R4 is split into atoms lost/changed, inserted into an existing sentence, and in new
  sentences (detail; computed and shown, not in the model); an abstract unchanged after cleaning scores 0 even
  when the title changed; the honest development estimate is a fully nested cross-validation. Details in
  dev/dev_results_v03.md.
