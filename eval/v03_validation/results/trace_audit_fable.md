# Trace audit: preprint-drift v0.3 validation test (zeus-self-audit step 3)

Auditor: fresh Fable 5.2 agent; did not build, label or run. Read and recompute only. Date: 7 Dec 2026.
No existing file was edited. The determinism rerun used a copy of the cache under $TMPDIR; the saved cache
hash was identical before and after.

**Verdict: REPORT WITH FLAGS.** The PASSED result and every number in the Outcome reproduce exactly. The flags
are about how the result must be described, plus one unprovable leakage window and small process slips.

## 1. Order and run integrity: PASS (two minor slips)

All times UTC, 7 Dec 2026 (commit times unless stated).

| Step | Evidence | Time |
|---|---|---|
| A5 protocol + spec | 93f2dcc | 06:33:41 |
| p_hold 0.60 | 80e5c1b (eval/v03_validation/p_hold.md) | 06:33:52 |
| Kill Swarm card | kill-swarm 3c0a45c | 06:34:07 |
| Forecast p_kill 0.37 | ledger line 23 (06:34:43), commit b10264a | 06:34:44 |
| Sample draw | build.py mtime 06:34:58; sample/abstracts/key written 07:13:20 | 06:34:58 to 07:13:20 |
| Labels | L1/L1R 07:15:09 to 07:15:18, L2 07:15:50 to 07:16:00, L3 07:16:47 (file mtimes) | |
| Labels commit | 551e0de (separate clone, parent 80e5c1b) | 07:16:58 |
| Freeze A6 | ed2604b | 07:36:04 |
| Run start 1 | run_meta.txt line 1, HEAD ed2604b | 07:36:13 |
| Scripts commit | e9d7507 | 07:37:05 |
| Results | 69ffa0d | 09:35:20 |
| Ledger resolution | ledger line 24, kill-swarm 242a886 | 09:35:28 |

- Ledger hash chain intact (24 entries); claim_sha256 in the forecast matches the card's claim_text.
- Tool source: `git diff ed2604b e9d7507` touches only run_v03.sh and score_v03.py; `git diff ed2604b 69ffa0d -- src`
  is empty; working tree clean; newest src file mtime 07:34:52 (clean.py), before the freeze. The package is an
  editable install, so the four starts (07:36:13 at ed2604b; 08:07:20, 08:47:26, 09:17:32 at e9d7507) ran the same code.
- Reports: 360/360 valid JSON, no extra files; every one has tool.version "0.3.0", abstract_only true,
  threshold 0.3998, and headline_drift == (drift_score >= threshold). Report mtimes show gaps after report 87
  (07:57:04 to 08:07:34), 211 (08:37:09 to 08:47:40) and 289 (09:07:15 to 09:17:43), matching the Outcome.
  exits_v03.log has 360 unique lines; exit=1 on exactly the 87 flagged papers. errors_v03.log is empty.
  Every report notes "cache hits: 0", so the cache was fresh.
- The tool compared the same texts the labellers saw: version pair (1, pinned latest) correct for all 360, and
  the abstracts in the reports equal private/abstracts.jsonl (whitespace-normalised) for 360/360.
- Slip a: the run started 52 s before the run and scoring scripts were committed (07:36:13 vs 07:37:05). The
  first report was written at 07:36:24. "Committed before any result is read" is plausible, not "before the run".
- Slip b: the working run_v03.sh was edited at 08:07:17 (`>` changed to `>>` for run_meta.txt, logging only) and
  that edit was never committed. The copy in eval/v03_validation/results/run_v03.sh is the committed `>`
  version, which is not byte-for-byte what ran for starts 2 to 4.
- Cosmetic: pip metadata says 0.1.0 (stale dist-info); `--version` and the reports say 0.3.0.

## 2. Leakage: PASS on everything checkable; one window NOT CHECKABLE

- Redraw: pools.json with the committed filters and default_rng(20261209) (numpy 2.5.3) reproduces all 360 ids,
  pools and pinned versions in order. Pool sizes 13,245 to 13,145 and 9,510 to 9,410 as logged.
- Disjoint: 0 overlap between the 360 and the 200 development ids (dev/features_v03.csv equals E1 80 + v0.2 120).
  The v0.2 validation papers were used for fitting only; none is in the new sample.
- Item key matches default_rng(779); repo copy equals private/key.json.
- Builder and auditor commits (b721d1d, 3ae81b7, 2829328, 826bcb9, d8eb4cf): no validation id in any file; the
  only mention of v03_validation is the prohibition at SPEC.md:226. 551e0de is not an ancestor of d8eb4cf, so
  the labels entered the builder's tree only at the merge ce02542 (07:35:51), one second after the last fix.
  An 8-word shingle comparison of all 720 validation abstracts against every file in tree d8eb4cf finds one
  generic phrase ("we prove a sharp upper bound for the") in tests/test_audit.py. No validation id in
  ~/.cache/preprint-drift, the v0.2 cache or the E1 run. dev/fit_v03.py reads only E1 and v0.2 files.
- NOT CHECKABLE: the final model (features atoms_lost / atoms_inserted) was refitted at 07:24:49 (file mtime;
  commit 2829328, 07:31:01) and the cleaner changed at 07:34:52. From 07:13:20 the sample and from 07:16:58 the
  labels were readable on the same disk, and the labels were on public GitHub. For about 20 minutes a builder
  or auditor could have read them. Nothing suggests they did, but A6's "never read them" is an assertion.
- Labellers: inputs hold only item, v1_abstract, latest_abstract (no ids as fields, no pool). The key sat in a
  sibling folder (private/), protected by instruction only. The tool had not run, so the exposure is pool and
  comment text, not tool output. NOT CHECKABLE, low consequence. No identical-abstract item was labelled yes.

## 3. Recomputation: PASS (all Outcome numbers reproduce)

Recomputed from the 360 raw reports, labels_frozen.csv and private/abstracts.jsonl.

| Quantity | Recomputed | Outcome |
|---|---|---|
| Recall | 67/76 = 0.882, Wilson 0.790 to 0.936 | same |
| False alarms | 20/284 = 0.070, Wilson 0.046 to 0.106 | same |
| Rerun-based labels | 65/74 = 0.878; 22/286 = 0.077 | same |
| False alarms by pool | error 14/129, typo 6/155 (recall 45/51, 22/25) | same |
| Identical abstracts | 230 of 360; changed 130 = 76 yes + 54 no | same |
| False alarms, changed-abstract negatives | 20/54 = 0.37 | same |
| Raw ratio < 0.95 | 64/76, 25/284 | same |
| Cleaned ratio < 0.95 | 62/76, 24/284 | same |
| Any-change rule | 76/76, 54/284 = 0.190 | same |
| AUC of drift_score | 0.969 | same |
| Bootstrap (seed 20261209) | recall < 0.80 in 1.7%; false alarms > 0.20 in 0% | same |
| Kappa L1 to L2 | 0.872 | 0.87 |
| L1 rerun flips | 9 before tie-break, 4 final labels | same |

- Labels: L1==L2 else L3 holds for 360/360; label_rerun_based = L1_rerun==L2 else L3 holds for 360/360. L1 and
  L2 disagree on 15 items, L1_rerun and L2 on 18, union 21 = the 21 L3 items. Raw labeller files in labels_out
  are byte-identical to the committed copies; labels and sample unchanged since 551e0de.
- Miss and false-alarm id lists, results CSV and summary JSON all match the raw reports.

## 4. Determinism: PASS

Frozen tool rerun with `--abstract-only --offline` on a copy of the saved cache for all 360 papers (including
the 9 misses and 20 false alarms): 0 verdict differences, 0 score differences, 0 feature differences, 0
differences in the whole report apart from generated_at and notes, 0 exit-code differences.

## 5. Metric fitness: ISSUE (the pass is real but weakly informative)

- The false-alarm half of the bar carries almost no information. 230 of the 284 negatives have identical
  abstracts, which any sane rule passes for free (the tool scores them 0.0). "Flag every changed abstract"
  scores 76/76 and 54/284 = 0.19 and passes too.
- The recall half is the only part that tested the tool, and it is thin: Wilson lower bound 0.79, one-sided
  exact p = 0.045 against 0.80.
- Extra numbers computed here that the paper should carry:

| Among the 130 changed abstracts | v0.3 | raw ratio | any change |
|---|---|---|---|
| Recall | 67/76 | 64/76 | 76/76 |
| False alarms | 20/54 = 0.37 (0.25 to 0.50) | 25/54 = 0.46 | 54/54 |
| Precision | 67/87 = 0.77 (0.67 to 0.85) | 64/89 = 0.72 | 76/130 = 0.58 |
| AUC, changed only | 0.838 | 0.787 | 0.5 |

- v0.3 versus the raw-ratio baseline is not statistically separable. Discordant pairs: label-yes 9 vs 6 (exact
  McNemar p = 0.61); label-no 7 vs 12 (p = 0.36). "Beats both baselines on both rates" is true as point
  estimates only.
- The paper must report: the 230/360 split up front; the any-change rule passing the same bar; changed-only
  false alarms, precision and AUC with intervals; the baseline comparison with the paired test; and that the
  pass rests on point estimates with LLM labels (kappa 0.77 on changed abstracts, 0.87 overall).

## 6. Other things a reader must be told: ISSUE

- On this sample the logistic scorer behaves as a plain OR rule. The verdict equals "at least one sentence
  lost, or one claim atom lost or inserted" for 360/360 papers. A changed abstract with all three features at
  zero scores 0.3722 (below 0.3998); any non-zero feature gives 0.5045 or more. Weights and threshold never
  decided a case.
- All 9 misses score exactly 0.3722: the tool saw nothing in them. They are blind spots, not near-misses, and
  39 changed abstracts (9 yes, 30 no) share that score.
- The raw and cleaned baselines differ only because score_v03.py uses difflib's default autojunk for raw and
  autojunk=False for cleaned. With autojunk off, raw gives 62/76 and 24/284, identical to cleaned. So cleaning
  does not change the baseline here, and the headline baseline (64/76, 25/284) depends on a difflib heuristic.
- A5.5 listed frozen v0.2.0 "if time allows"; it was not run and the Outcome does not say so. Pool split is
  given for false alarms only.
- 13 identical-abstract papers changed their title; none is labelled yes and none is flagged.
- Labels are LLM labels (Sonnet, Haiku, Opus tie-break), not human; 4 final labels flip on an L1 rerun.
- 76 label-yes is below the planned ~95 (disclosed in A6).
- "Latest version pinned at draw time" means pinned from pools.json built earlier the same day.
