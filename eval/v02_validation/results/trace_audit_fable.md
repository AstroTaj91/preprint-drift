# Trace audit: preprint-drift v0.2 validation test (zeus-self-audit step 3)

Auditor: fresh Fable 5.2 agent that did not build, label or run the test. Read and recompute only; no existing file was edited.
Audit time: 2026-12-07 ~04:00-04:20 UTC. Scratch: /tmp/audit (recompute.py, rerun.py, v01.py, a copy of the cache).

**Verdict: REPORT WITH FLAGS.** The KILLED result stands and every headline number reproduces. Three statements need correcting before this goes out (flags F1-F3), and the reader must be told the items in section 6.

All times below are UTC (Da Nang = UTC+7), taken from git commit times and file mtimes.

## 1. Order of events: PASS, with two flags

| UTC | Event | Evidence |
|---|---|---|
| 02:08:12 | A3 registered (pass marks, sample rule) | preprint-drift 33f3161 |
| 02:09:22 | Kill Swarm card committed | kill-swarm d1c1cb3; card hash 82aebfc2... matches the ledger entry |
| 02:10:01 | Ledger forecast p_kill 0.55 | ledger/forecasts.jsonl line 21; commit 6687b90 (02:10:03) |
| 02:10:27 | Sample draw starts (build.py written) | v02_validation/build/build.py mtime |
| 02:13:53 | A3.1 registered (baseline threshold 0.95, secondaries) | 9d02782; abstracts were not on disk until 02:23:12 |
| 02:23:12 | Sample, abstracts, key, blind input written | private/*, labeller_input/blind_input.jsonl mtimes |
| 02:24:18-02:25:43 | L1_rerun, L1, L2, L3, labels_frozen written | labels_out/* mtimes |
| 02:25:51 | Labels committed (in a separate clone) | eb71353 |
| 02:37:20 | v0.2 build | 9903959 |
| 02:48:12 / 03:00:18 / 03:07:26 | Audit 1 / fix round 1 (last change to src) / audit 2 | 5709d64 / d8d754e / 73f508c |
| 03:07:27 | Labels merged into the build tree | a6bcfc4 (reflog: pull) |
| 03:07:50 | Freeze, A4 | 4a43bd0, 0fee673; `git diff 4a43bd0 HEAD -- src` is empty |
| 03:08:03 | Run starts | run/run_meta.txt (commit 0fee673, version 0.2.0) |
| 03:08:21 | score_v02.py written; committed 03:10:26 | file mtime; 0fa5220; working copy identical to committed |
| 03:55:14 | v0.2 run ends; v0.1 run 03:55:23-03:57:56 | run_meta.txt; reports_v01 mtimes |
| 03:57:58 | Summary written; results committed 03:58:40 | 3e4c56f; ledger resolved 03:58:46 (4ffb252) |

Nothing is out of the required order.

- **F1 (ISSUE, wording).** The clock times written in PROTOCOL.md run 12 to 43 minutes later than the real commit times: A3 says "~09:20" (real 09:08), A3.1 "~09:40" (real 09:13:53), A4 "~10:50" (real 10:07:50). Taken literally, "~09:40" would put A3.1 after the labels were frozen. The git times are the true record and they are fine; the prose times should be corrected or removed.
- **F2 (NOT CHECKABLE).** Zeus p_hold 0.45 "logged ~09:25 Da Nang (02:25 UTC)". The calibration log is a project doc I cannot read here and no local file carries a machine timestamp for it. As stated, 02:25 UTC is after the Kill Swarm forecast (02:10:01) and after the sample was built (02:23:12), which contradicts the log's own claim that it came before both. Given F1 the stated time is probably just wrong, but that cannot be shown. Report p_hold as "logged by the lead, time not independently verifiable".
- The scoring script was written 18 s after the run started and committed 2 min 23 s into it (about 7 papers done). The script cannot have been shaped by results in any way I can find: its mtime precedes the first finished report, and it is byte-identical to the committed copy. The lead did tail the exit-code log at 03:12:21 (after the script commit).

## 2. Leakage

- **Builder/auditor seeing the sample or labels: no trace found; isolation itself NOT CHECKABLE.** The labels commit lived in a separate clone and reached the build tree only at 03:07:27, after the last source change (03:00:18). A scan of /home/claude, /tmp, /root for any of the 120 ids finds none outside pools.json, the private folders and files written after the freeze. All 120 v0.2 reports say "cache hits: 0" and the first cache file is 03:08:07, so the cache was fresh. But everything sat on one unsandboxed filesystem and no agent transcripts survive, so "never read them" rests on the lead's word.
- **Labellers seeing tool output: PASS** (none existed until 03:08). **Labellers seeing the key: NOT CHECKABLE.** The blind file has only item, v1_abstract, latest_abstract, and no arXiv id appears in its text, but private/key.json and private/sample.csv (pool, comments) were readable on the same disk, and all labellers wrote into one shared labels_out folder (L2 was written 35 s after L1). Labeller model identity is unverifiable. Each 120-item pass was written 30 to 72 s after the instruction file was first read.
- **Disclosure 1 (two label reasons read): could have raised recall by at most one paper; cannot change the verdict.** The lead-added list entries were already in the first build commit (02:37:20), after the labels existed (02:25), so A4's "no rule was added after that" depends on when the reasons were read, which is not checkable. I reran the frozen tool offline on all 120 with the lead-added entries switched off (`claims.configure(post_review=False)`): recall 25/33, false alarms 7/87. The one paper that changes is 2609.11731 (item 19), caught only through the lead-added cue "characterize". The lead's own ablation log (09:53 Da Nang) shows that cue changed nothing on the development set. So **v0.2's entire validation gain over v0.1 (25 to 26) comes from one lead-added word**. KILLED either way.
- **Disclosure 2 (limitation told to the round-2 auditor): agreed, can only lower the score.** One of the seven misses (2311.14066) is exactly that prepositional narrowing.

## 3. Recomputed numbers: PASS (all match)

Recomputed from run/reports_v02, run/reports_v01, labels_frozen.csv and private/abstracts.jsonl with my own script.

| Quantity | Reported | Recomputed |
|---|---|---|
| v0.2 recall | 26/33 = 0.79 (0.62-0.89) | 26/33 = 0.788, Wilson 0.622-0.893 |
| v0.2 false alarm | 7/87 = 0.08 (0.04-0.16) | 7/87 = 0.080, Wilson 0.040-0.157 |
| v0.1 | 25/33, 7/87 | 25/33 (0.590-0.872), 7/87 |
| Baseline ratio < 0.95 | 29/33, 6/87 | 29/33 (0.727-0.952), 6/87 (0.032-0.142) |
| False alarms by pool | 4/40 error, 3/47 typo | 4/40, 3/47 |
| False alarms on changed label-no | 7/20 | 7/20 |
| Kappa L1-L2 | 0.92 | 0.915 (116/120 agree) |
| L1 rerun flips | 4 | 4 (items 39, 81, 86, 101; all yes to no) |
| Bootstrap recall < 0.80 | 55% | 0.55 with the script's seed; 0.53 with my own 20,000 resamples |
| Bootstrap false alarm > 0.20 | 0% | 0 |
| High flags on the 7 false alarms | all HEADLINE_TERM_DROPPED, 2 NUMBER_CHANGED, 1 SCOPE_NARROWED | same |

- headline_drift equals "any high flag first to latest" in all 240 reports; versions compared equal the pinned first and latest for all 120; no missing reports; exit code 1 if and only if headline_drift.
- labels_frozen.csv follows the rule in all 120 rows (L1 == L2, else L3). The four L3 items (28, 95, 100, 110) are exactly the four L1/L2 disagreements. 33 yes / 87 no. No identical-abstract pair is labelled yes.
- The sample redraws exactly: pools.json, same filters, numpy 2.5.3 default_rng(20261208), positive then negative, first 60 each, gives sample.csv row for row; pools 13,245 to 13,205 and 9,510 to 9,470; zero overlap with the 80 E1 papers (the exclusion set equals the committed E1 key). Item order matches seed 778.
- Committed result files equal the working files; v02_validation_results.csv agrees with the reports.

## 4. Metric misuse / post hoc: one ISSUE, rest PASS

- Pass marks (A3) and the baseline threshold (A3.1) were committed before any abstract existed on disk. PROTOCOL.md is append-only since A3 (0 deleted lines). SPEC.md changed after A3 only in two invented examples and one word. No threshold or rule moved after the results.
- **F3 (ISSUE): the "with_L1_rerun_labels" check does not test what A3.1 promised.** score_v02.py line 39 uses L1_rerun when it agrees with L2, otherwise L3, otherwise the frozen label. All four flips disagree with L2 and none has an L3 verdict, so all four fall back to the frozen label and the "sensitivity" result is the main result by construction (line 38 is dead code). The Outcome's "verdict unchanged with them" is therefore not supported. What the data allow: taking the rerun's labels for the four gives 23/29 = 0.79, 10/91 (still KILLED); but of the 16 possible tie-breaks, 7 give a PASS (whenever item 101 = 2410.00219, a tool miss, is ruled "no" and at least one of items 39, 81, 86 stays "yes", e.g. 26/32 = 0.81). Fix: either run L3 on those four items and report it as post hoc, or say plainly that the label-stability check is unresolved and the verdict turns on one label.
- The baseline is scored exactly as registered (difflib default). Its margin is not robust: with autojunk=False it gives 26/33 and 4/87; at thresholds 0.90 / 0.93 / 0.97 (post hoc) 25, 27, 29 of 33. "The rule set adds nothing over the baseline" holds in every variant; "beats on both rates" holds only as registered and is a three-paper difference.
- A3.1 requires a "limited power" statement when the recall interval is wider than ±0.12. It is ±0.135. The Outcome says the test "cannot separate 0.79 from 0.80"; the paper should use the registered wording too.

## 5. Determinism: PASS

Reran the frozen code (src identical to 4a43bd0) with --offline on a copy of the saved cache, network blocked: all 120 v0.2 reports and all 120 v0.1 reports (worktree 574f619) are identical to the saved ones apart from the timestamp and cache/network notes; exit codes identical. Caveats: the original run fetched live from arXiv, so a from-scratch rerun depends on arXiv's pages staying the same; the 265 MB cache is not committed; there is no committed script for the v0.1 comparison run (only run_v02.sh); pip metadata for the editable install still says 0.1.0 although the code reports 0.2.0 (cosmetic).

## 6. What a reader of the paper must be told

1. KILLED, by one paper, on a test with limited power (recall interval 0.62-0.89). The label-stability check is unresolved and the verdict turns on a single label (F3).
2. A one-line baseline matched or beat the tool; v0.2 improved on v0.1 by one paper, and that paper was caught by a word the lead added after the validation labels existed (section 2).
3. 67 of the 120 abstract pairs are identical, so the false-alarm rate is flattered: on the 20 label-no papers whose abstract actually changed the tool raised 7 (35%), the baseline 6. "Flag any change at all" scores 33/33 and 20/87. Kappa 0.92 is likewise helped by the identical pairs (0.84 on the 53 changed pairs).
4. Labels are from LLMs (Sonnet, Haiku, Opus tie-break as stated; not verifiable), with no human check; the optional 30-item human relabel was not done. Labeller and builder isolation was by instruction and folder layout, not by sandbox.
5. Lead disclosures from A4, the authorship of commit eb71353, and that the inspection of misses was post hoc.
6. Protocol clock times are approximate; git commit times are the record (F1). The p_hold time is unverified (F2).
