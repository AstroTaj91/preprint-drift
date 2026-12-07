# Preprint Drift: tracking how headline claims change between preprint versions

7 December 2026 · Taj Sarin, Tempus Innovation Corp. (ORCID 0009-0007-4277-7204) · Preprint v2

## Abstract

Preprints change after they are posted, but the first version is the one most often read, covered and summarised. We present preprint-drift, an open-source, deterministic tool that compares the first and latest versions of an arXiv preprint and says whether a headline claim, result or number was removed or changed, and what changed. We report three pre-registered tests against blind labels, including two that failed. Version 0.1, a rule-based differ, caught 15 of 21 substantive changes on 80 papers (pass mark 0.80): killed. Version 0.2 added word-level rules for narrowed scope, dropped alternatives and weakened claims; on 120 fresh papers it caught 26 of 33 (0.79): killed, and a one-line baseline (flag any abstract whose character similarity falls below 0.95) beat both versions. Version 0.3 cleans markup and compares abstracts at several resolutions, counting "claim atoms" (numbers, quantifiers, hedges, negations, comparatives and scope phrases) that are lost or inserted, and combines them with a small logistic scorer fitted on the 200 earlier papers. On 360 fresh papers it caught 67 of 76 substantive changes (0.88; 95% interval 0.79 to 0.94) with false alarms on 20 of 284 (0.07), passing. The pass is weaker than it sounds: 230 of the 360 abstracts never changed, so even "flag any change" met the false-alarm bar (54 of 284), and v0.3's edge over the similarity baseline (precision 0.77 versus 0.72 among changed abstracts) is not statistically significant. Labels come from language models, not people. The tool, data, protocols and every failed attempt are public.

## Introduction

A preprint's first version is the one that gets read, shared and covered; later versions can quietly drop its headline result. arXiv keeps every version, but nothing tells a reader, a journalist or an AI agent that the claim they are repeating is no longer in the paper.

The gap matters more now. Preprints that disclose heavy AI assistance can attract dozens of responses within days. Press coverage, social posts and automated summaries are written from whichever version was current when they were made, and they are rarely updated.

Our motivating case is arXiv:2611.34924, a quantum-gravity preprint posted on 25 November 2026. Its v1 abstract and Section 4.4 reported a finite closed-form graviton-pair amplitude. Version 2 (30 November) and version 3 (3 December) no longer contain that formula or the abstract sentence about it. News coverage still online on 7 December described the v1 result ([kingy.ai](https://kingy.ai/?p=938993), [xenospectrum](https://xenospectrum.com/en/null-cone-quantum-gravity-proposal/)).

preprint-drift fetches every version of an arXiv preprint and reports what changed in its headline. It writes a JSON report for agents and a short Markdown report for people.

A flag means text changed, not that anything was wrong. Revising a preprint is normal and often responsible. The tool's job is to make those changes visible to everyone who relies on an earlier version.

This version of the paper replaces version 1 (doi:10.5281/zenodo.24911958), which reported the first failed test. It keeps that result and adds the two tests that followed.

## Prior work

Comparing versions of a paper is not new; the new parts here are a headline-level verdict, claim-level change detection without a language model, and pre-registered accuracy tests, including the failures. Tools and studies we found (search of 7 December 2026):

| Work | What it does | What it does not do |
| --- | --- | --- |
| [arxiv-diff](https://github.com/zch6a/arxiv-diff) (MIT, November 2026) | Diffs any two arXiv versions from LaTeX source: changed numbers, abstract and conclusion sentences, sections, figures, authors, references, comments field; JSON output and a watch mode | No headline-level verdict, no reported accuracy; needs LaTeX source |
| [arxiv-version-drift](https://github.com/m0nk111-qwen-agent/arxiv-version-drift) (October 2026) | Measures 1,382 papers, v1 against latest: 7.9% changed title, 21.0% changed abstract | Metadata only; no content diff |
| [comparxiv](https://github.com/temken/comparxiv) | One-command latexdiff PDF of two arXiv versions | Visual markup for a human reader; no structured output |
| [Klein et al.](https://arxiv.org/abs/1803.09701) | Large-scale text comparison of preprints against their published versions | Preprint to journal, not version to version |
| [Brierley et al. 2022](https://pmc.ncbi.nlm.nih.gov/articles/PMC8806067) | Tracks changes between COVID-19 preprints and journal versions, including abstracts | Manual coding; biomedical servers; no general tool |
| Retraction and correction notices ([Crossref and Retraction Watch](https://crossref.org/documentation/retrieve-metadata/retraction-watch/)) | Track editorial notices on published records | Do not read the content of preprint revisions |

preprint-drift credits arxiv-diff as the closest tool. It differs in four ways: it needs no LaTeX source; it gives one headline-drift verdict with a score and a plain-English "what changed" line; it looks for claim-level changes such as a narrowed scope or a lost number; and its accuracy is measured against blind labels under protocols registered before each test. Blind spots in this search: Google Scholar, OpenAlex and Semantic Scholar could not be queried from our environment.

## Method (version 0.3)

1. **Versions and text.** The tool reads the version history from arxiv.org and its export mirror and keeps the longer list (a stale mirror can show only v1). Titles, abstracts and comments come from each version's abstract page; full text, when wanted, from arXiv's HTML with a PDF fallback. Requests are spaced at least 3 seconds apart and cached. An `--abstract-only` mode fetches only the abstract pages and gives the same verdict.
2. **Cleaning.** LaTeX commands and macro fragments, URLs, DOIs, arXiv identifiers, e-mail addresses, markup, citation brackets and typographic variants are removed or normalised before comparison. In version 0.2 every false alarm came from such tokens being read as dropped terms.
3. **Resolutions.** The cleaned first and latest abstracts are compared at several levels: characters (similarity ratio), content words, sentences (aligned one to one; a sentence is "lost" when it has no counterpart and its content words are gone from the newer abstract), and claim atoms. Claim atoms are numbers (digits, number words, units, exponents), quantifiers and strength words (all, every, unique, first), hedges (may, likely, approximately), negations, comparatives and superlatives, modal strength (prove versus suggest), and scope phrases ("in the ... limit", "for ...", "under ...", "aged under ...", "only"). Atoms are counted in every sentence; an earlier design that counted them only in sentences with a claim verb missed changes such as "we forecast 5.8%".
4. **Score and verdict.** A logistic scorer with three inputs (sentences lost, claim atoms lost or changed, claim atoms inserted into existing sentences) gives a drift score from 0 to 1; headline drift is a score of at least 0.3998. The features, regularisation and threshold were chosen by fully nested 5-fold cross-validation on the 200 papers of the two earlier tests, with the threshold rule "highest recall with held-out false alarms at or below 0.12". Identical cleaned abstracts always score 0.
5. **Report.** The JSON report (published schema) gives the score, the verdict, the main contributors, a one-line summary of what changed, and the older word-level flags (removed sentences, dropped key terms, changed numbers, title and section changes, AI-assistance disclosures) as explanations. Exit code 1 means headline drift.

In practice the fitted scorer behaves like a simple rule: on all 360 papers of the final test, its verdict equals "a sentence was lost, or a claim atom was lost or inserted". The weights and threshold never decided a case. The tool calls no language model, so the same versions always give the same report.

## Case study: arXiv:2611.34924

On the motivating paper the tool reports headline drift between v1 (25 November 2026) and v3 (3 December 2026) in every version tested. Version 0.1's report (the method-proof run of the first test) named the removed amplitude claim directly: the terms "finite closed form", "closed form expression" and "graviton pair creation" are gone from both the abstract and the body text, and one abstract sentence is removed. Version 0.3 also gives headline drift on this paper.

The change is not hidden: the author's comments field for v2 says the role of gravitational focusing in UV finiteness was made explicit. What the tool adds is that anyone holding the v1 claim can see, in one command, that it is gone.

## Evaluation: three pre-registered tests

Every test followed the same rules, written into the repository's PROTOCOL.md before the data existed:

- a sample of arXiv preprints posted 2023 to 2026 with at least two versions, half from a pool whose comments mention an error, erratum, withdrawal, removal or correction, and half from a pool whose comments mention only typos, references or formatting; drawn with a fixed seed by an agent that never saw the tool, with earlier test papers excluded;
- blind labels: two labellers of different models (Sonnet 5.5 and Haiku 5.5) read only the first and latest abstracts, without identifiers or comments, and answered whether a substantive claim, result or number was removed or changed; a third (Opus 5.5) broke ties; labels were frozen and committed before the tool ran;
- the tool frozen at a recorded commit before the run, after independent code audits;
- pass: recall of at least 0.80 on papers labelled as changed, and false alarms on at most 0.20 of the others, by point estimate;
- a forecast logged before each test in Kill Swarm, our hash-chained forecasting ledger, and our own estimate of the chance of passing.

| Test | Tool | Papers (changed / not) | Recall | False alarms | Verdict |
| --- | --- | --- | --- | --- | --- |
| 1 | v0.1 rule-based differ | 80 (21 / 59) | 15/21 = 0.71 (0.50 to 0.86) | 3/59 = 0.05 | Killed |
| 2 | v0.2 word-level rules | 120 (33 / 87) | 26/33 = 0.79 (0.62 to 0.89) | 7/87 = 0.08 | Killed |
| 3 | v0.3 multi-resolution scorer | 360 (76 / 284) | 67/76 = 0.88 (0.79 to 0.94) | 20/284 = 0.07 | Passed |

Intervals are Wilson 95%. Labeller agreement (Cohen's kappa) was 0.97, 0.92 and 0.87. Kill Swarm's logged chances of failure were 0.50, 0.55 and 0.37; our own estimates of passing were 0.45 (written late, so not scored), 0.45 and 0.60.

**Test 1.** All six misses were narrowings of scope inside sentences that still matched their old wording closely, so the tool flagged them only at medium severity. The arXiv comments field proved a weak guide to labels: 31 of the 40 "error" papers had no substantive abstract change, and 12 of the 40 "typo" papers did.

**Test 2.** Version 0.2 added word-level flags for narrowed scope, dropped alternatives and weakened claims, built from the test 1 misses and audited twice. It missed by one paper (in 55% of bootstrap resamples recall fell below 0.80). Its only gain over version 0.1 on these papers came through a claim word we added after reviewing development misses. A baseline registered in advance, "flag any abstract whose character similarity ratio is below 0.95", scored 29/33 and 6/87, beating both tool versions. We took the lesson: change magnitude carries most of the signal, and word rules alone see too little.

**Test 3.** Version 0.3 passed, and also passed with labels from a second run of the first labeller (65/74, 22/286). In 1.7% of bootstrap resamples recall fell below 0.80. The test is less demanding than its headline numbers suggest:

| Among the 130 papers whose abstract changed | v0.3 | Similarity baseline (< 0.95) | Any change |
| --- | --- | --- | --- |
| Recall | 67/76 | 64/76 | 76/76 |
| False alarms | 20/54 | 25/54 | 54/54 |
| Precision | 0.77 | 0.72 | 0.58 |
| AUC of the score | 0.84 | 0.79 | n/a |

Because 230 of the 360 abstracts never changed, the rule "flag any change" also met the pre-registered bar (76/76 recall, 54/284 = 0.19 false alarms). Version 0.3 is better than the similarity baseline on both rates, but the difference is not significant (McNemar p = 0.61 on changed papers, 0.36 on unchanged ones). All nine misses had every feature at zero: they are blind spots of the claim-atom vocabulary, not threshold misses.

**What we conclude.** On arXiv abstracts, a drift detector with no language model can reach the pre-registered bar, and it is more precise than flagging every change. It is not yet clearly better than a one-line similarity check, and the bar itself is easy when most abstracts do not change. The informative measure for future work is precision among changed abstracts.

## Limits, claim ledger and AI disclosure

The tool compares text; it cannot tell a correction from a clarification, and a flag is never evidence of error or misconduct.

- **Labels are from language models.** No person has relabelled any sample; a human check is the most useful next step.
- **Development optimism.** Version 0.3's design used the 200 earlier papers and an auditor's invented stress set; its final refit and one cleaner fix were made after the test 3 labels were committed. The builder was instructed never to read the validation folder, and no trace of validation data exists in its commits, but that isolation rests on instruction.
- **Blind spots.** Changes that carry no claim atom, a reversal written without a number or direction word, and moved negations can be missed.
- **Scope.** arXiv only; abstracts decide the verdict; English only.
- **Process slips, disclosed in PROTOCOL.md:** in test 2 the label-stability check was first implemented wrongly (corrected after audit, verdict unchanged), hand-written clock times ran late, and the lead read two labellers' one-line reasons; in test 3 the run started 52 seconds before the scoring script was committed (the script was not changed afterwards), the cloud environment restarted three times during the run (each resume used the same frozen code; all 360 reports reproduce exactly offline), and the planned comparison with version 0.2 on the same papers was not run.

| Claim | Status |
| --- | --- |
| The tool flags the removed amplitude claim in arXiv:2611.34924 | MEASURED (v0.1 method proof; v0.3 also flags drift) |
| v0.1 meets recall ≥ 0.80 and false alarms ≤ 0.20 | KILLED by test 1 (0.71, 0.05) |
| v0.2 meets the same bar | KILLED by test 2 (0.79, 0.08) |
| v0.3 meets the same bar on 360 fresh papers | MEASURED, passed (0.88, 0.07), against LLM labels |
| v0.3 is better than a similarity baseline | NOT SHOWN (better on both rates, not significant) |
| Same input gives the same report | MEASURED for v0.3 (all 360 reports reproduced offline); cleared-cache refetch rerun not yet done |

Every test was independently audited before it was reported (code audits by Fable 5.2 and Opus 5.5; trace audits of each test by a fresh agent that recomputed every number). All three trace audits returned "report with flags"; the flags are listed above and in the repository.

**AI disclosure.** The tool's code, tests, protocols and this paper were written with Claude (Anthropic), working under the author's direction through a chain of agents that build, audit and check each other: Opus 5.5 built and wrote, Fable 5.2 audited, and Sonnet 5.5, Haiku 5.5 and Opus 5.5 labelled. The author is responsible for the content.

## Availability

The code is public under the MIT licence at [github.com/AstroTaj91/preprint-drift](https://github.com/AstroTaj91/preprint-drift). Version 0.1.0 is archived on Zenodo as doi:10.5281/zenodo.24911941 (all versions doi:10.5281/zenodo.24911940); version 0.3.0 will be archived under the same concept DOI. Version 1 of this paper is doi:10.5281/zenodo.24911958; all versions doi:10.5281/zenodo.24911957.

- **People:** install from the repository, then `preprint-drift 2611.34924` prints the Markdown report.
- **Agents:** `preprint-drift <id> --json -` writes the report to standard output; exit code 1 means headline drift. AGENTS.md documents every field, and schema/report.schema.json fixes the format.
- **Automation:** a GitHub Action runs the tool on a list of arXiv identifiers and stores the reports.

The repository's eval/ folder holds all three protocols, the frozen labels with arXiv identifiers, per-paper results, run and scoring scripts, and the audit reports. Abstract texts are not redistributed; the tool fetches them from arXiv.
