# v0.3 development results (200 papers; cross-validated)

preprint-drift 0.3.0. Development papers: E1 (80) and the v0.2 validation sample (120), both already spent. Labels: E1 `final`, v0.2 validation `label`. Every number is on these 200 papers. The out-of-fold rows use models that did not see the scored paper; the feature set, L2 strength and threshold were still chosen on these papers, so even out-of-fold numbers are development numbers. Whether v0.3 works is decided only by the pre-registered test on a fresh sample (PROTOCOL.md A5).

Positives (label yes): 54; negatives: 146; papers with identical cleaned abstract and title (score 0 by rule): 105 (all label no: True). Folds: stratified 5-fold, numpy default_rng(20261207). All data read offline from the local caches (no network).

## Feature sets compared (out-of-fold, same folds)

| Set | L2 lambda | OOF log-loss | OOF AUC (changed papers) | Recall at its CV threshold | FA | Invented paraphrases flagged (of 40; tied candidates only) |
|---|---|---|---|---|---|---|
| A_one_per_resolution | 0.3 | 0.2429 | 0.818 | 48/54 = 0.89 | 14/146 = 0.10 |  |
| A_one_per_resolution | 1.0 | 0.2356 | 0.819 | 48/54 = 0.89 | 14/146 = 0.10 | 39 |
| A_one_per_resolution | 3.0 | 0.2350 | 0.824 | 49/54 = 0.91 | 14/146 = 0.10 | 39 |
| B_removal_side | 0.3 | 0.2831 | 0.800 | 44/54 = 0.81 | 17/146 = 0.12 |  |
| B_removal_side | 1.0 | 0.2623 | 0.813 | 46/54 = 0.85 | 17/146 = 0.12 |  |
| B_removal_side | 3.0 | 0.2479 | 0.829 | 46/54 = 0.85 | 16/146 = 0.11 |  |
| C_both_directions | 0.3 | 0.2758 | 0.815 | 51/54 = 0.94 | 17/146 = 0.12 |  |
| C_both_directions | 1.0 | 0.2562 | 0.821 | 49/54 = 0.91 | 16/146 = 0.11 |  |
| C_both_directions | 3.0 | 0.2445 | 0.834 | 49/54 = 0.91 | 16/146 = 0.11 |  |
| D_atoms_focus | 0.3 | 0.2460 | 0.840 | 47/54 = 0.87 | 10/146 = 0.07 |  |
| D_atoms_focus | 1.0 | 0.2410 | 0.841 | 48/54 = 0.89 | 17/146 = 0.12 |  |
| D_atoms_focus | 3.0 | 0.2399 | 0.841 | 49/54 = 0.91 | 17/146 = 0.12 | 15 |
| F_one_per_resolution_content_lost | 0.3 | 0.2403 | 0.816 | 48/54 = 0.89 | 13/146 = 0.09 |  |
| F_one_per_resolution_content_lost | 1.0 | 0.2353 | 0.816 | 49/54 = 0.91 | 13/146 = 0.09 | 15 |
| F_one_per_resolution_content_lost | 3.0 | 0.2354 | 0.826 | 49/54 = 0.91 | 13/146 = 0.09 | 5 |
| E_claim_sentence_atoms | 0.3 | 0.2641 | 0.792 | 42/54 = 0.78 | 12/146 = 0.08 |  |
| E_claim_sentence_atoms | 1.0 | 0.2556 | 0.791 | 44/54 = 0.81 | 16/146 = 0.11 |  |
| E_claim_sentence_atoms | 3.0 | 0.2497 | 0.799 | 43/54 = 0.80 | 17/146 = 0.12 |  |

Chosen: **F_one_per_resolution_content_lost**, lambda 3.0. Rule: lowest out-of-fold log-loss; candidates within 0.005 of the best are tied and the tie goes to the fewest invented paraphrases flagged (tests/test_paraphrase.py and tests/test_audit.py, invented text that the labelling instructions would call 'no'). Sets: A_one_per_resolution = abstract_changed, char_change, word_change, sent_removed, atoms_changed, title_changed; B_removal_side = abstract_changed, char_change, word_removed, sent_removed, claim_changed, atoms_removed, number_lost, title_dropped; C_both_directions = abstract_changed, char_change, word_removed, word_added, sent_removed, sent_added, claim_changed, atoms_removed, atoms_added, number_lost; D_atoms_focus = abstract_changed, char_change, atoms_changed, number_lost, scope_changed, claim_changed; F_one_per_resolution_content_lost = abstract_changed, char_change, word_change, sent_lost, atoms_changed, title_changed; E_claim_sentence_atoms = abstract_changed, char_change, word_change, sent_removed, claim_changed, claim_atoms_changed, claim_number_lost, title_changed

**Post-review rules (disclosure).** These were added or changed AFTER looking at development misses and false alarms, so they are informed by these 200 papers (all are general language rules, none names a paper): the `abstract_changed` feature (title-only changes were scoring as drift; the labels judge abstracts only); R4 atoms read from every abstract sentence, not only claim-cue sentences (DEVIATION from the spec's 'claim sentences': number changes in result sentences without a cue word, such as 'we forecast', were missed; set E keeps the literal version for comparison); a number that is only added does not count (added detail); 'that' = 'which'; 'one' + a verb in -s is a pronoun; 'no.' before a number is not a negation; scope windows of 2 content words, not 3; verb forms of listed words compared as one; a scope phrase whose words are all still in the other abstract is re-expressed, not changed; modal strength compared as presence; 'only' is an atom by itself; `sent_lost` (set F); thousands separators and 'percent' in the cleaner; the paraphrase tie-break. Out-of-fold numbers below are therefore still optimistic.

## Out-of-fold verdicts vs baselines

| Method | TP | FN | FP | TN | Recall (Wilson 95%) | False alarm (Wilson 95%) |
|---|---|---|---|---|---|---|
| v0.3 out-of-fold, threshold 0.395 chosen on these OOF scores | 49 | 5 | 13 | 133 | 49/54 = 0.91 (0.80 to 0.96) | 13/146 = 0.09 (0.05 to 0.15) |
| v0.3 nested CV (threshold chosen inside each training part; honest) | 49 | 5 | 13 | 133 | 49/54 = 0.91 (0.80 to 0.96) | 13/146 = 0.09 (0.05 to 0.15) |
| v0.3 IN-SAMPLE (final model refitted on all 200) | 49 | 5 | 13 | 133 | 49/54 = 0.91 (0.80 to 0.96) | 13/146 = 0.09 (0.05 to 0.15) |
| Baseline: raw ratio < 0.95 (difflib default, as registered) | 45 | 9 | 13 | 133 | 45/54 = 0.83 (0.71 to 0.91) | 13/146 = 0.09 (0.05 to 0.15) |
| Baseline: cleaned ratio < 0.95 (autojunk off) | 43 | 11 | 10 | 136 | 43/54 = 0.80 (0.67 to 0.88) | 10/146 = 0.07 (0.04 to 0.12) |
| v0.2.0 (E1: rerun offline; v0.2 validation: frozen run reports) | 44 | 10 | 8 | 138 | 44/54 = 0.81 (0.69 to 0.90) | 8/146 = 0.05 (0.03 to 0.10) |

Changed-abstract negatives only (identical pairs removed): v0.3 OOF 13/41, nested 13/41, raw baseline 12/41, cleaned baseline 10/41, v0.2 8/41

## Final model (refitted on all 200)

drift_score = logistic(0.5430 + sum coef * (T(x) - mean) / std); headline_drift = score >= 0.3949

| Feature | Resolution | Transform | Mean | Std | Coefficient |
|---|---|---|---|---|---|
| abstract_changed | R1 | none | 0.9263 | 0.2613 | +0.6222 |
| char_change | R1 | none | 0.1933 | 0.2411 | +0.1438 |
| word_change | R2 | none | 0.1709 | 0.2024 | -0.1091 |
| sent_lost | R3 | log1p | 0.1970 | 0.4460 | +0.6390 |
| atoms_changed | R4 | log1p | 0.9718 | 0.9782 | +0.9849 |
| title_changed | R5 | none | 0.2842 | 0.4510 | +0.3280 |

## Out-of-fold misses (label yes, OOF score below threshold)

- 2506.23526 (V02) OOF score 0.324; raw ratio 0.946; top features abstract_changed=1.00 (+2.38), word_change=0.06 (-0.03), char_change=0.04 (+0.02); atoms removed -, added -
- 2606.16259 (V02) OOF score 0.306; raw ratio 0.944; top features abstract_changed=1.00 (+2.38), char_change=0.05 (+0.03), word_change=0.03 (-0.02); atoms removed -, added -
- 2406.16183 (E1) OOF score 0.304; raw ratio 0.952; top features abstract_changed=1.00 (+2.38), char_change=0.04 (+0.03), word_change=0.04 (-0.02); atoms removed -, added -
- 2605.25687 (E1) OOF score 0.300; raw ratio 0.974; top features abstract_changed=1.00 (+2.38), word_change=0.03 (-0.02), char_change=0.01 (+0.01); atoms removed -, added -
- 2409.03786 (E1) OOF score 0.295; raw ratio 0.961; top features abstract_changed=1.00 (+2.38), word_change=0.02 (-0.01), char_change=0.01 (+0.01); atoms removed -, added -

## Out-of-fold false alarms (label no, OOF score at or above threshold)

- 2505.15319 (V02) OOF score 0.928; raw ratio 0.239; top features abstract_changed=1.00 (+2.38), atoms_changed=6.00 (+1.96), title_changed=1.00 (+0.73); atoms removed ['number:-2.5 mu', 'number:three key', 'quantifier:both'], added ['number:2.5', 'quantifier:many', 'scope:where re radiated']
- 2606.03423 (E1) OOF score 0.883; raw ratio 0.075; top features abstract_changed=1.00 (+2.38), atoms_changed=4.00 (+1.62), char_change=0.83 (+0.49); atoms removed ['scope:with optimal time'], added ['number:1', 'number:1', 'number:1']
- 2401.01791 (E1) OOF score 0.788; raw ratio 0.841; top features abstract_changed=1.00 (+2.38), atoms_changed=5.00 (+1.80), char_change=0.08 (+0.05); atoms removed ['comparative:best -', 'negation:not', 'number:1'], added ['scope:with constant commit']
- 2604.14611 (E1) OOF score 0.750; raw ratio 0.396; top features abstract_changed=1.00 (+2.38), atoms_changed=4.00 (+1.62), word_change=0.24 (-0.13); atoms removed ['scope:that enables low'], added ['modal:show', 'scope:for nonequilibrium solutions', 'scope:for uniformly rotating']
- 2409.08200 (V02) OOF score 0.697; raw ratio 0.492; top features abstract_changed=1.00 (+2.38), atoms_changed=3.00 (+1.40), char_change=0.38 (+0.22); atoms removed -, added ['number:one side', 'number:two order', 'quantifier:any']
- 2510.03451 (E1) OOF score 0.664; raw ratio 0.894; top features abstract_changed=1.00 (+2.38), atoms_changed=3.00 (+1.40), char_change=0.07 (+0.04); atoms removed -, added ['number:0', 'quantifier:optimal', 'scope:for optimal approximation']
- 2305.03876 (V02) OOF score 0.642; raw ratio 0.412; top features abstract_changed=1.00 (+2.38), atoms_changed=2.00 (+1.11), char_change=0.48 (+0.29); atoms removed -, added ['comparative:higher rank', 'modal:expect']
- 2610.02064 (V02) OOF score 0.633; raw ratio 0.976; top features abstract_changed=1.00 (+2.38), atoms_changed=2.00 (+1.11), char_change=0.04 (+0.03); atoms removed -, added ['number:3', 'scope:if constructs colored', 'scope:with boundary conditions']
- 2603.11744 (V02) OOF score 0.624; raw ratio 0.993; top features abstract_changed=1.00 (+2.38), title_changed=1.00 (+0.73), word_change=0.05 (-0.03); atoms removed -, added -
- 2309.01805 (E1) OOF score 0.612; raw ratio 0.930; top features abstract_changed=1.00 (+2.38), title_changed=1.00 (+0.73), word_change=0.12 (-0.07); atoms removed -, added -
- 2610.35949 (E1) OOF score 0.553; raw ratio 0.883; top features abstract_changed=1.00 (+2.38), title_changed=1.00 (+0.73), char_change=0.11 (+0.07); atoms removed -, added -
- 2402.06327 (V02) OOF score 0.506; raw ratio 0.138; top features abstract_changed=1.00 (+2.38), atoms_changed=1.00 (+0.70), word_change=0.23 (-0.12); atoms removed -, added ['number:2.76 tev', 'scope:for emission different']
- 2609.26794 (E1) OOF score 0.497; raw ratio 0.996; top features abstract_changed=1.00 (+2.38), atoms_changed=1.00 (+0.70), word_change=0.05 (-0.03); atoms removed ['scope:that nai absorbers'], added -

Quotes are cut to 15 words or fewer; no abstract text is reproduced beyond that.
