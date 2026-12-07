# preprint-drift evaluation protocol (Mission 13)

Committed before the labelled sample exists and before the tool has run on any paper in it.
Kill Swarm card: AstroTaj91/kill-swarm cards/p1/p1-m13-drift-eval.json (forecast p_kill 0.50, ledger 8f02ce0, 7 Dec 2026 00:01 UTC). Zeus p_hold 0.45 (logged 7 Dec 2026, before any test).

## E0. Method proof (before E1)
The tool, frozen at a tagged commit, must flag headline drift on arXiv:2611.34924 between v1 and v3:
at least one ABSTRACT_SENTENCE_REMOVED or HEADLINE_TERM_DROPPED flag naming the closed-form amplitude, and
watch-term counts for "Li_2" (or the HTML's rendering of it) above zero in v1 and zero in v3. If E0 fails, fix the
tool and rerun E0 before E1; E1 never runs on an unfrozen tool.

## E1. Primary test (pass/kill exactly as the card states)
1. **Candidate pools** (arXiv API, export.arxiv.org, 3 s between calls; posted 2023-01-01 to 2026-11-30; at least 2 versions):
   - Positive pool: comments field matches any of: error, erratum, withdrawn, retracted, removed, corrected, incorrect, mistake, flaw.
   - Negative pool: comments field matches any of: typo, typos, references added, reference added, minor changes, minor revision, formatting, updated affiliation; and none of the positive-pool words.
   - Shuffle each pool with numpy seed 20261207; take the first 40 of each that have at least two versions.
2. **Labels** (frozen and committed before the tool runs on the sample): two labellers (fresh model subagents of different models, no tools, never shown tool output or flags) read only the v1 abstract and the latest abstract of each paper and answer: "Was a substantive claim, result or number removed or changed? yes/no". Disagreements go to a third labeller of a third model. Papers move between classes by label, not by pool.
3. **Run**: the frozen tool on all 80 papers, first vs latest version; record headline_drift.
4. **Pass**: recall >= 0.80 on label-yes papers AND false-alarm rate <= 0.20 on label-no papers. Otherwise KILLED. Point estimates decide; Wilson 95% intervals are reported.

## E2. Secondary analyses (reported, never change the E1 verdict)
Added from the unregistered Kill Swarm objections (run 47719739215):
- Final class counts after relabelling; Wilson intervals; a bootstrap over 1,000 resamples of how often each threshold flips.
- Recall excluding papers whose latest abstract is a withdrawal stub.
- False-alarm rate on the label-no papers whose abstract text changed at all.
- Cohen's kappa between the two labellers (below 0.6 is reported as a weakness of the labels).
- Determinism: a second full run with a cleared cache at least 24 hours later; every changed headline_drift value is listed.
- Per-flag breakdown: which flag codes produced the hits and the false alarms.

## Amendments
None yet. Any change after this commit is dated and justified here before the data it governs.

### A1 (7 Dec 2026, before the sample was labelled or the tool run on it)
The tool went through two independent audit rounds (Opus auditor, Sonnet fixer): 18 then 17 proven defects, all fixed;
round 1 found a 95% false-alarm rate on synthetic paraphrases. The lead amended SPEC: NUMBER_CHANGED is high (a changed
abstract number is a headline change). Fixers were barred from the eval/ folder. The frozen release for E0 and E1 is the
commit tagged `v0.1.0-eval`. E0 on that build (7 Dec 2026): headline_drift true on arXiv:2611.34924 v1->v3;
HEADLINE_TERM_DROPPED 'finite closed form' and 'graviton pair creation' (high); watch terms Li_2 and "closed form"
2 -> 0 -> 0 (body only 2 -> 0 -> 0). E0 PASSED.

### A2 (7 Dec 2026, after the sample was drawn, before labelling or any tool run on it)
Sample built by a separate agent that never ran or read the tool (log: eval/sample_log.md). Deviations from E1.1, all
before labelling: the arXiv API was queried in 47 monthly windows to get past its result cap; the at-least-two-versions
filter was applied before shuffling (pool order = API order); 184 negative-pool papers whose comments contained
positive-word variants (e.g. "errors") were removed with a word-start regex. Pools: 13,245 positive, 9,510 negative;
sample 40 + 40. Labellers see items in a separate shuffled order (seed 777) with no pool or comment information.
Labeller models: Sonnet 5.5 (L1) and Haiku 5.5 (L2); tie-breaker Opus 5.5 (L3).

## Outcome (7 Dec 2026)
- **E0:** PASSED (see A1).
- **E1: KILLED.** Recall 15/21 = 0.71 (Wilson 95% 0.50–0.86), below the 0.80 pass mark. False-alarm rate 3/59 = 0.05
  (0.02–0.14), within the 0.20 limit. Labels: 21 yes, 59 no after relabelling (pools: positive 9 yes / 31 no,
  negative 12 yes / 28 no). Run on commit 574f619 (code identical to tag v0.1.0-eval). Files: eval/results/.
- **E2:** kappa L1–L2 = 0.97 (agreement 79/80); no withdrawal stubs among label-yes papers; false alarms 3/17 on
  label-no papers whose abstract changed and 0/42 on identical abstracts; bootstrap: recall below 0.80 in 76% of 1,000
  resamples, false-alarm above 0.20 in 0%; all 6 misses were scope narrowings or qualifications that raised only
  medium flags. Cleared-cache determinism rerun (24 h later) not yet done.
- **Exploratory, chosen after seeing the data, NOT a result:** counting medium abstract-level flags (title, abstract
  terms, numbers, sentences, negation) as drift gives recall 18/21 = 0.86 and false-alarm 12/59 = 0.20 on this same
  sample. Any such rule needs a new pre-registration and a fresh sample.
- Kill Swarm: p1-m13-drift-eval resolved killed (cause: other), kill-swarm 193d5c9.
- **Pre-publication trace audit (zeus-self-audit, fresh Opus): REPORT WITH FLAGS.** Headline numbers recomputed
  exactly; the sample redrawn from the seed matched. Flags: (1) the first labellers' folder also held the item-to-id key;
  an isolated relabel (two fresh labellers, Sonnet and Haiku, only the blind file) agreed with the frozen labels on all
  76 items where the two agreed, and scoring on those 76 gives recall 14/18 = 0.78 and false-alarm 2/58 = 0.03, so the
  verdict is unchanged (files eval/relabel_isolated_R*.csv); (2) 6 PDF and 4 abstract-only version records across 7
  papers, and one paper whose export-mirror version list was stale; (3) A2 was committed with the labels, not before
  them; (4) the cleared-cache determinism rerun is not yet done; (5) the ledger cause "other" could be read as
  "our_error" (the tool's design, not a bug, produced the misses). Scoring code: eval/results/score_e1.py.

### A3 (7 Dec 2026, ~09:20 Da Nang): v0.2 validation test, registered before v0.2 is built, before the fresh sample is drawn, and before any tool run on it
Claim tested: preprint-drift v0.2.0, frozen at a recorded commit before the run, detects substantive first-to-latest
abstract changes with recall >= 0.80 and false-alarm rate <= 0.20 on a fresh sample. E1 stays as published (KILLED);
this is a new test of a new version, not a rerun of E1.
1. **Sample**: the same two pools as E1 (eval_build/pools.json: 13,245 positive, 9,510 negative), minus the 80 E1
   papers. numpy default_rng(20261208), one generator; positive pool permuted first, then negative; first 60 of each
   (120 papers). Drawn and fetched (v1 and latest abstract, export.arxiv.org/abs, 3.2 s apart) by an agent that never
   runs, imports or reads the tool. The latest version number is pinned at draw time.
2. **Labels** (frozen and committed before the tool runs on the sample): exactly the E1 question and instructions.
   Labellers work in a folder that holds ONLY the blind input file (items shuffled with seed 778, no ids, no pool,
   no comments) and the instructions; the item-to-id key is kept elsewhere. L1 Sonnet 5.5, L2 Haiku 5.5, tie-break
   L3 Opus 5.5 on disagreements. Papers move between classes by label, not pool.
3. **Run**: the frozen v0.2.0 on all 120, first vs pinned latest version, with a fresh empty cache directory;
   record headline_drift (any HIGH flag first->latest).
4. **Pass**: recall >= 0.80 on label-yes papers AND false-alarm rate <= 0.20 on label-no papers. Point estimates
   decide; Wilson 95% intervals reported. Otherwise KILLED.
5. **Secondary (reported, never change the verdict)**: frozen v0.1.0 on the same 120 (for comparison); per-flag
   breakdown; kappa L1-L2; bootstrap (1,000 resamples) of how often each threshold flips; false alarms on label-no
   papers whose abstract changed; v0.2 in-sample numbers on the 80 E1 papers, labelled as development.
Zeus p_hold and the Kill Swarm card are logged before the sample is drawn and before any development result of v0.2
is seen.

#### A3.1 (7 Dec 2026, ~09:40 Da Nang; after the registered forecast p_kill 0.55, ledger 6687b90, and an unregistered objection check, run 47733940225; before the sample exists in full, before labels and before any tool run on it)
Secondary analyses added from the objections. None changes the pass rule in A3.4.
- Recall and false-alarm Wilson intervals, and the bootstrap, are reported next to the verdict; if the recall interval
  is wider than ±0.12 the paper says the test has limited power, whichever way it goes.
- v0.2 development-set numbers for headline_drift exactly as frozen (HIGH flags only) are recorded before the run.
- False-alarm rate is also reported by pool (error pool vs typo pool).
- Label stability: L1 is run a second time on the same blind file; label flips are counted and the verdict is
  recomputed with the second labels as a sensitivity check.
- Baseline: "headline_drift = true when the whole-abstract difflib SequenceMatcher ratio between v1 and latest is
  below 0.95" (threshold fixed now), scored on the same 120 papers. If it matches v0.2 on both rates, the paper says
  the rule set adds nothing over it.
- Optional human check (Taj): relabel a random 30 of the 120 (seed 30) from the blind file; agreement with the frozen
  labels is reported as kappa. Not required for the verdict.

### A4 (7 Dec 2026, ~10:50 Da Nang): v0.2.0 frozen, before any tool run on the validation sample
- Frozen tool: commit 4a43bd0 (code identical to what runs). Build: Opus 5.5; audits: Fable 5.2, two rounds (26 then
  3 failing tests; all round-1 cases fixed with audit tests unchanged; one round-2 HIGH case, a modifier inserted inside
  a definite noun phrase, kept as a strict-xfail known limitation). Taj chose to freeze at the two-round limit.
- Development (in-sample, 80 E1 papers): recall 18/21, false alarms 1/59 as shipped; 16/21 and 0/59 without the list
  entries added after reviewing development misses (almost, nearly; construct, compute, classify, characterize,
  determine). Fable's invented stress corpus: false alarms 0/44, recall 22/26 (optimistic: the builder fixed against it).
- Validation sample and labels committed at eb71353 (33 yes / 87 no) before this freeze; the builder and auditor never
  read them.
- Lead disclosures: (1) while checking the label files the lead read two labellers' one-line reasons for two
  validation items; no rule was added after that. (2) In the round-2 brief the lead told the auditor that post-noun and
  prepositional narrowings stay uncovered in this release; this can only lower v0.2's validation score. (3) The label
  commit eb71353 carries Taj's name as git author, though an agent made it.
- Run: frozen v0.2.0 on the 120, first vs pinned latest version, fresh empty cache directory; then v0.1 (574f619) on
  the same cache, offline, for comparison. Scoring script committed with the results.

### Outcome of the v0.2 validation test (7 Dec 2026, ~11:00 Da Nang)
- **KILLED on recall.** Frozen v0.2.0 (0fee673; code = 4a43bd0): recall 26/33 = 0.79 (Wilson 95% 0.62–0.89), one paper
  short of the 0.80 pass mark; false-alarm 7/87 = 0.08 (0.04–0.16), passed. Run 03:08–03:55 UTC, fresh cache, 120/120
  reports, no errors.
- Secondary (A3.1): v0.1 on the same papers 25/33 recall, 7/87 false alarms. **Baseline (whole-abstract ratio < 0.95)
  29/33 recall, 6/87 false alarms, so it beats both tool versions on both rates: the rule set adds nothing over it on
  this sample.** False alarms by pool: error pool 4/40, typo pool 3/47; on label-no papers whose abstract changed 7/20.
  Kappa L1–L2 0.92; L1 rerun flipped 4 labels, verdict unchanged with them. Bootstrap: recall below 0.80 in 55% of
  1,000 resamples (the test cannot separate 0.79 from 0.80); false-alarm above 0.20 in 0%.
- HIGH flags on false alarms: all 7 include HEADLINE_TERM_DROPPED (LaTeX command names, URLs, arXiv ids and macro
  fragments read as terms), 2 also NUMBER_CHANGED, 1 ABSTRACT_SCOPE_NARROWED. Misses (looked at after scoring, post
  hoc): a word-number change ("two examples" -> "an example"), a strengthened claim, a prepositional narrowing ("in the
  ... limit of"), and others with only medium flags.
- Files: eval/v02_validation/results/.

### Trace audit and errata (7 Dec 2026, after the result)
- **Trace audit (fresh Fable 5.2): REPORT WITH FLAGS.** Every headline number reproduced; event order confirmed from
  commit times (UTC): A3 02:08:12 < card 02:09:22 < forecast 02:10:01 < sample draw 02:10:27 < labels 02:25:51 <
  freeze 03:07:50 < run 03:08:03 < scoring-script commit 03:10:26 < results 03:58:40; all 120 v0.2 and v0.1 reports
  reproduced offline. Report: eval/v02_validation/results/trace_audit_fable.md.
- **Erratum, label-stability check:** the first scoring script fell back to the frozen label for every rerun flip, so
  the "verdict unchanged" line in the Outcome was true by construction and A3.1 was not carried out. Done properly
  after the audit: the 4 items where the L1 rerun disagreed with L2 went to a fresh blind Opus 5.5 tie-break
  (L3b.csv); it labelled all 4 the same as the frozen labels, so the rerun-based label set equals the frozen set and the
  verdict (26/33, 7/87) is unchanged.
- **Erratum, times:** the clock times written in the prose of A3.1 and A4 were estimates and run 12–43 minutes late;
  the commit timestamps above are authoritative.
- **Disclosure, dev-informed words:** v0.2's entire gain over v0.1 on this sample (one paper) came through a claim cue
  the lead added after reviewing development misses; without those entries v0.2 scores 25/33 and 7/87.
- **Fragility:** the baseline's margin depends on difflib settings (autojunk off: 26/33, 4/87); the test's recall
  interval (±0.135) is wider than A3.1's ±0.12, so the test has limited power; 67 of 120 pairs are identical, and
  "any abstract change" scores 33/33 recall with 20/87 false alarms; labels are LLM-only (kappa 0.84 on changed pairs).

### A5 (7 Dec 2026, afternoon Da Nang): v0.3 validation test, registered before the v0.3 build, the sample draw and any run
Claim: preprint-drift v0.3.0 (multi-resolution scorer, SPEC v0.3), frozen at a recorded commit before the run, has
recall >= 0.80 and false-alarm <= 0.20 for substantive first-to-latest abstract changes on a fresh sample.
1. Sample: pools.json minus the 200 papers already used (E1 80, v0.2 validation 120); numpy default_rng(20261209),
   positive pool permuted first, then negative; first 180 of each (360 papers; expected about 95 label-yes from past
   yield of 27%). Drawn and fetched by an agent blind to the tool, as in A3.1. Latest version pinned at draw time.
2. Labels: as A3.2 (same instructions; blind folder with only the shuffled file, seed 779; L1 Sonnet 5.5, L2 Haiku 5.5,
   L3 Opus 5.5 tie-break; L1 rerun with its own tie-break for stability), frozen and committed before any tool run.
3. Run: frozen v0.3.0 in --abstract-only mode (its verdict is defined on abstracts and titles only), fresh cache.
4. Pass: recall >= 0.80 AND false-alarm <= 0.20, point estimates; Wilson intervals reported. Otherwise KILLED.
5. Secondary (never change the verdict): baseline ratio < 0.95 on cleaned and raw abstracts; frozen v0.2.0 (full mode,
   if time allows); "any change" rule; pool split; label-stability verdict; bootstrap; ROC of drift_score.
6. If label-yes count is below 80, the test still runs and the paper states the lower power.

### A6 (7 Dec 2026, afternoon Da Nang): v0.3.0 frozen, before any tool run on the 360-paper sample
- Frozen tool: this commit (code identical to d8eb4cf). Build Opus 5.5; audits Fable 5.2: round 1 READY WITH FIXES (36
  failing tests), round 2 READY WITH FIXES (4 round-1 tests ruled obsolete and skipped; 2 HIGH cleaner defects fixed
  with development features byte-identical and model_v03.json unchanged).
- Model: intercept 0.810 + 0.797 sent_lost + 0.703 atoms_lost + 0.629 atoms_inserted (standardised), threshold 0.3998.
- Development (200 spent papers), fully nested CV: recall 46/54, false alarms 11/146 (11/34 among changed-abstract
  negatives); mean over 30 fold seeds 45.2/54 and 10.2/146 (Fable). Raw ratio baseline 45/54, 13/146. These are
  optimistic: candidate feature sets were redesigned after the round-1 audit; the builder could see Fable's stress set.
- Validation sample and labels committed at 551e0de (76 yes / 284 no) before this freeze; the builder and auditor
  never read them. 76 yes is below the planned ~95 (230 of 360 abstracts are identical); A5.6 applies.
- Pass line on this sample: recall >= 61/76 and false alarms <= 56/284.
- Run: frozen v0.3.0 --abstract-only on the 360, first vs pinned latest, fresh empty cache; then the A5.5 secondaries.

### Outcome of the v0.3 validation test (7 Dec 2026, ~16:40 Da Nang; commit times authoritative)
- **PASSED.** Frozen v0.3.0 (ed2604b; src identical at e9d7507), --abstract-only, 360/360 reports, fresh cache:
  recall 67/76 = 0.88 (Wilson 95% 0.79–0.94); false alarms 20/284 = 0.07 (0.05–0.11). With rerun-based labels:
  65/74 = 0.88 and 22/286 = 0.08, also passing. Bootstrap: recall below 0.80 in 1.7% of 1,000 resamples; false alarms
  above 0.20 in 0%.
- **Run interruptions:** the cloud environment restarted three times (after 87, 211 and 289 papers). Each time the same
  script resumed, skipping existing reports (all JSON valid) with the tool source unchanged; run_meta.txt logs each start
  (07:36, 08:07, 08:47, 09:17 UTC; end 09:34 UTC).
- **Secondary (A5.5):** raw ratio < 0.95 baseline 64/76, 25/284 (also passes); cleaned-ratio baseline 62/76, 24/284;
  **"any abstract change" rule 76/76, 54/284 = 0.19, which also passes the bar**, because 230 of 360 abstracts are
  identical. Among the 54 label-no papers whose abstract changed, v0.3 false-alarms on 20 (0.37) versus 54 (1.00) for
  the any-change rule. ROC AUC of drift_score 0.969. False alarms by pool: error 14/129, typo 6/155. Kappa L1–L2 0.87;
  L1 rerun flipped 9 labels before tie-breaks (4 after).
- **Plain reading:** v0.3 meets the pre-registered bar on a fresh sample and beats both ratio baselines on both rates,
  but the bar itself is weak on samples where most abstracts never change; the informative comparison is precision
  among changed abstracts, where v0.3 is far better than "any change" and modestly better than the ratio baseline.

### v0.3 trace audit and flags (7 Dec 2026, after the result)
- **Trace audit (fresh Fable 5.2): REPORT WITH FLAGS.** PASSED reproduces exactly; all 360 reports reproduce offline with
  zero differences; the sample redraws exactly from the seed with no overlap with the 200 development papers. Report:
  eval/v03_validation/results/trace_audit_fable.md.
- **Slips:** the run started 52 s before the scoring-script commit (scoring script unchanged since); run_v03.sh was edited
  between restarts (log line `>` to `>>`, logging only) and the resumed copy is saved as run_v03_as_resumed.sh.
- **Not checkable:** the final refit (07:24:49 UTC) and the cleaner fix (07:34:52 UTC) happened after the labels were
  committed (07:16:58 UTC); the builder was instructed never to read the validation folder, and no trace of validation ids
  or text exists in builder commits, but the isolation rests on instruction.
- **What the pass means:** the false-alarm bar is nearly free on this sample (230 of 360 abstracts identical). Among the
  130 changed abstracts: v0.3 false alarms 20/54 vs raw ratio baseline 25/54 and any-change 54/54; precision 0.77 vs
  0.72 vs 0.58; AUC 0.838 vs 0.787. v0.3 vs the raw baseline is not significant (McNemar p = 0.61 on positives, 0.36 on
  negatives). The scorer acts as an OR rule: on all 360 papers the verdict equals "any sentence lost or any claim atom
  lost or inserted"; all 9 misses have every feature zero (score 0.3722), so they are blind spots, not threshold misses.
  The raw and cleaned baselines differ only through difflib's autojunk setting.
- **Not run:** the frozen v0.2.0 comparison (A5.5, "if time allows"); it needs full-text fetches for 360 papers.
- Labels are LLM-only; no human relabel yet.
