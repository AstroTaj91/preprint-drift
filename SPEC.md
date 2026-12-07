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
