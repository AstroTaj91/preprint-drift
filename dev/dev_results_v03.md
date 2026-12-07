# v0.3 development results (200 papers; cross-validated)

preprint-drift 0.3.0. Development papers: E1 (80) and the v0.2 validation sample (120), both already spent. Labels: E1 `final`, v0.2 validation `label`. Every number is on these 200 papers. The out-of-fold rows use models that did not see the scored paper; the feature set, L2 strength and threshold were still chosen on these papers, so even out-of-fold numbers are development numbers. Whether v0.3 works is decided only by the pre-registered test on a fresh sample (PROTOCOL.md A5).

**The honest development estimate is the 'fully nested CV' row**: there the feature set, lambda and threshold are all chosen inside each outer fold, on its training part only.

Positives (label yes): 54; negatives: 146; papers whose cleaned abstract is unchanged (score 0 by rule): 112 (all label no: True). Folds: stratified 5-fold, numpy default_rng(20261207). All data read offline from the local caches (no network).

## Feature sets compared (out-of-fold, same folds)

| Set | L2 lambda | OOF log-loss | OOF AUC (changed papers) | Recall at its CV threshold | FA | Invented paraphrases flagged (of 40; tied candidates only) |
|---|---|---|---|---|---|---|
| G_split_atoms | 0.3 | 0.2336 | 0.820 | 47/54 = 0.87 | 15/146 = 0.10 |  |
| G_split_atoms | 1.0 | 0.2279 | 0.818 | 47/54 = 0.87 | 15/146 = 0.10 | 3 |
| G_split_atoms | 3.0 | 0.2260 | 0.817 | 47/54 = 0.87 | 15/146 = 0.10 | 3 |
| H_split_atoms_size | 0.3 | 0.2411 | 0.807 | 48/54 = 0.89 | 13/146 = 0.09 |  |
| H_split_atoms_size | 1.0 | 0.2328 | 0.824 | 49/54 = 0.91 | 11/146 = 0.08 |  |
| H_split_atoms_size | 3.0 | 0.2288 | 0.822 | 50/54 = 0.93 | 12/146 = 0.08 | 38 |
| I_split_atoms_title | 0.3 | 0.2410 | 0.823 | 49/54 = 0.91 | 17/146 = 0.12 |  |
| I_split_atoms_title | 1.0 | 0.2326 | 0.823 | 49/54 = 0.91 | 17/146 = 0.12 |  |
| I_split_atoms_title | 3.0 | 0.2281 | 0.820 | 49/54 = 0.91 | 17/146 = 0.12 | 3 |
| J_split_atoms_size_title | 0.3 | 0.2524 | 0.805 | 50/54 = 0.93 | 13/146 = 0.09 |  |
| J_split_atoms_size_title | 1.0 | 0.2399 | 0.810 | 49/54 = 0.91 | 12/146 = 0.08 |  |
| J_split_atoms_size_title | 3.0 | 0.2324 | 0.818 | 51/54 = 0.94 | 13/146 = 0.09 |  |

Chosen: **G_split_atoms**, lambda 3.0. Rule: lowest out-of-fold log-loss; candidates within 0.005 of the best are tied and the tie goes to the fewest invented paraphrases flagged (tests/test_paraphrase.py and tests/test_audit.py, invented text that the labelling instructions would call 'no'). Sets: G_split_atoms = sent_lost, atoms_lost, atoms_inserted; H_split_atoms_size = sent_lost, atoms_lost, atoms_inserted, char_change, word_change; I_split_atoms_title = sent_lost, atoms_lost, atoms_inserted, title_dropped; J_split_atoms_size_title = sent_lost, atoms_lost, atoms_inserted, char_change, word_change, title_dropped

**Post-review rules (disclosure).** These were added or changed AFTER looking at development misses and false alarms, so they are informed by these 200 papers (all are general language rules, none names a paper): the `abstract_changed` feature (title-only changes were scoring as drift; the labels judge abstracts only); R4 atoms read from every abstract sentence, not only claim-cue sentences (DEVIATION from the spec's 'claim sentences': number changes in result sentences without a cue word, such as 'we forecast', were missed; set E keeps the literal version for comparison); a number that is only added does not count (added detail); 'that' = 'which'; 'one' + a verb in -s is a pronoun; 'no.' before a number is not a negation; scope windows of 2 content words, not 3; verb forms of listed words compared as one; a scope phrase whose words are all still in the other abstract is re-expressed, not changed; modal strength compared as presence; 'only' is an atom by itself; `sent_lost` (set F); thousands separators and 'percent' in the cleaner; the paraphrase tie-break. Fix round 1 (after the Fable 5.2 audit, guided by its invented stress tests, not by new development papers): R4 split into atoms lost / inserted / detail; title_changed no longer offered and an unchanged abstract scores 0 whatever the title does; real-HTML-tag list in the cleaner (math inequalities survive); Unicode Greek, relations and superscripts unified with LaTeX; bare arXiv ids and bibliographic parentheticals removed; numbers with exponents and glued units (10x, 40K, 10^5), years only in a year context, number words to ninety and million/billion, 'one' as a pronoun only before a listed verb; a direction family (increase/decrease); negations keyed by the word they negate; swapped numbers; 'for example', adverb 'first' and comma asides are not scope or comparative atoms; abstracts without any content word count as unchanged. Out-of-fold numbers below are therefore still optimistic.

## Out-of-fold verdicts vs baselines

| Method | TP | FN | FP | TN | Recall (Wilson 95%) | False alarm (Wilson 95%) |
|---|---|---|---|---|---|---|
| **v0.3 fully nested CV (feature set, lambda and threshold chosen inside each outer fold; THE honest estimate)** | 46 | 8 | 11 | 135 | 46/54 = 0.85 (0.73 to 0.92) | 11/146 = 0.08 (0.04 to 0.13) |
| v0.3 out-of-fold, chosen model, threshold 0.400 chosen on these OOF scores | 47 | 7 | 15 | 131 | 47/54 = 0.87 (0.76 to 0.94) | 15/146 = 0.10 (0.06 to 0.16) |
| v0.3 threshold-nested only (threshold chosen inside each outer fold; model choice made on all 200; NOT fully honest) | 45 | 9 | 9 | 137 | 45/54 = 0.83 (0.71 to 0.91) | 9/146 = 0.06 (0.03 to 0.11) |
| v0.3 IN-SAMPLE (final model refitted on all 200) | 45 | 9 | 9 | 137 | 45/54 = 0.83 (0.71 to 0.91) | 9/146 = 0.06 (0.03 to 0.11) |
| Baseline: raw ratio < 0.95 (difflib default, as registered) | 45 | 9 | 13 | 133 | 45/54 = 0.83 (0.71 to 0.91) | 13/146 = 0.09 (0.05 to 0.15) |
| Baseline: cleaned ratio < 0.95 (autojunk off) | 43 | 11 | 10 | 136 | 43/54 = 0.80 (0.67 to 0.88) | 10/146 = 0.07 (0.04 to 0.12) |
| v0.2.0 (E1: rerun offline; v0.2 validation: frozen run reports) | 44 | 10 | 8 | 138 | 44/54 = 0.81 (0.69 to 0.90) | 8/146 = 0.05 (0.03 to 0.10) |
| F_pre_audit (reference), out-of-fold, refitted on today's features | 50 | 4 | 13 | 133 | 50/54 = 0.93 (0.82 to 0.97) | 13/146 = 0.09 (0.05 to 0.15) |
| G_plus_atoms_detail (reference, not selectable), out-of-fold, refitted on today's features | 49 | 5 | 17 | 129 | 49/54 = 0.91 (0.80 to 0.96) | 17/146 = 0.12 (0.07 to 0.18) |

Fully nested choices per outer fold: fold 0: G_split_atoms, lambda 1.0, threshold 0.359; fold 1: G_split_atoms, lambda 3.0, threshold 0.458; fold 2: G_split_atoms, lambda 1.0, threshold 0.383; fold 3: G_split_atoms, lambda 0.3, threshold 0.370; fold 4: I_split_atoms_title, lambda 0.3, threshold 0.407.

Changed-abstract negatives only (identical pairs removed): v0.3 fully nested 11/34, v0.3 OOF 15/34, threshold-nested 9/34, raw baseline 12/34, cleaned baseline 10/34, v0.2 8/34

## Final model (refitted on all 200)

drift_score = logistic(0.8097 + sum coef * (T(x) - mean) / std); headline_drift = score >= 0.3998

| Feature | Resolution | Transform | Mean | Std | Coefficient |
|---|---|---|---|---|---|
| sent_lost | R3 | log1p | 0.2127 | 0.4597 | +0.7967 |
| atoms_lost | R4 | log1p | 0.6901 | 0.9009 | +0.7027 |
| atoms_inserted | R4 | log1p | 0.3879 | 0.5734 | +0.6290 |

## Out-of-fold misses (label yes, OOF score below threshold)

- 2406.05176 (V02) OOF score 0.389; raw ratio 0.910; top features sent_lost=0.00 (+0.00), atoms_lost=0.00 (+0.00), atoms_inserted=0.00 (+0.00); atoms removed -, added -
- 2506.23526 (V02) OOF score 0.381; raw ratio 0.946; top features sent_lost=0.00 (+0.00), atoms_lost=0.00 (+0.00), atoms_inserted=0.00 (+0.00); atoms removed -, added -
- 2609.11731 (V02) OOF score 0.381; raw ratio 0.454; top features sent_lost=0.00 (+0.00), atoms_lost=0.00 (+0.00), atoms_inserted=0.00 (+0.00); atoms removed -, added ['scope:in the nilpotent case']
- 2606.16259 (V02) OOF score 0.377; raw ratio 0.944; top features sent_lost=0.00 (+0.00), atoms_lost=0.00 (+0.00), atoms_inserted=0.00 (+0.00); atoms removed -, added -
- 2605.25687 (E1) OOF score 0.377; raw ratio 0.974; top features sent_lost=0.00 (+0.00), atoms_lost=0.00 (+0.00), atoms_inserted=0.00 (+0.00); atoms removed -, added -
- 2409.03786 (E1) OOF score 0.347; raw ratio 0.961; top features sent_lost=0.00 (+0.00), atoms_lost=0.00 (+0.00), atoms_inserted=0.00 (+0.00); atoms removed -, added -
- 2310.16126 (E1) OOF score 0.347; raw ratio 0.175; top features sent_lost=0.00 (+0.00), atoms_lost=0.00 (+0.00), atoms_inserted=0.00 (+0.00); atoms removed -, added ['hedge:possible', 'negation:no', 'number:double field']

## Out-of-fold false alarms (label no, OOF score at or above threshold)

- 2505.15319 (V02) OOF score 0.944; raw ratio 0.239; top features atoms_lost=5.00 (+1.40), atoms_inserted=2.00 (+1.21), sent_lost=0.00 (+0.00); atoms removed ['number:-2.5 mu', 'number:three key', 'quantifier:both'], added ['direction:reduces', 'number:2.5', 'quantifier:many']
- 2401.01791 (E1) OOF score 0.908; raw ratio 0.841; top features atoms_lost=5.00 (+1.40), atoms_inserted=1.00 (+0.76), sent_lost=0.00 (+0.00); atoms removed ['comparative:best -', 'negation:not', 'number:1'], added ['scope:with constant commit']
- 2610.02064 (V02) OOF score 0.723; raw ratio 0.976; top features atoms_inserted=2.00 (+1.21), sent_lost=0.00 (+0.00), atoms_lost=0.00 (+0.00); atoms removed -, added ['number:3', 'scope:with boundary conditions']
- 2510.03451 (E1) OOF score 0.679; raw ratio 0.894; top features atoms_inserted=2.00 (+1.21), sent_lost=0.00 (+0.00), atoms_lost=0.00 (+0.00); atoms removed -, added ['number:0', 'quantifier:optimal']
- 2409.08200 (V02) OOF score 0.679; raw ratio 0.492; top features atoms_inserted=2.00 (+1.21), sent_lost=0.00 (+0.00), atoms_lost=0.00 (+0.00); atoms removed -, added ['number:one side', 'number:two order', 'quantifier:any']
- 2606.03423 (E1) OOF score 0.559; raw ratio 0.075; top features atoms_lost=1.00 (+0.54), sent_lost=0.00 (+0.00), atoms_inserted=0.00 (+0.00); atoms removed ['scope:with optimal time'], added ['number:1', 'number:1', 'number:1']
- 2604.14611 (E1) OOF score 0.559; raw ratio 0.396; top features atoms_lost=1.00 (+0.54), sent_lost=0.00 (+0.00), atoms_inserted=0.00 (+0.00); atoms removed ['scope:that enables low'], added ['modal:show', 'scope:for nonequilibrium solutions', 'scope:for uniformly rotating']
- 2609.26794 (E1) OOF score 0.559; raw ratio 0.996; top features atoms_lost=1.00 (+0.54), sent_lost=0.00 (+0.00), atoms_inserted=0.00 (+0.00); atoms removed ['scope:that nai absorbers'], added -
- 2402.06327 (V02) OOF score 0.557; raw ratio 0.138; top features atoms_inserted=1.00 (+0.76), sent_lost=0.00 (+0.00), atoms_lost=0.00 (+0.00); atoms removed -, added ['number:2.76 tev', 'scope:for emission different']
- 2302.09038 (E1) OOF score 0.410; raw ratio 0.997; top features sent_lost=0.00 (+0.00), atoms_lost=0.00 (+0.00), atoms_inserted=0.00 (+0.00); atoms removed -, added -
- 2507.08774 (V02) OOF score 0.410; raw ratio 0.915; top features sent_lost=0.00 (+0.00), atoms_lost=0.00 (+0.00), atoms_inserted=0.00 (+0.00); atoms removed -, added -
- 2606.18329 (V02) OOF score 0.410; raw ratio 0.988; top features sent_lost=0.00 (+0.00), atoms_lost=0.00 (+0.00), atoms_inserted=0.00 (+0.00); atoms removed -, added -
- 2310.19387 (V02) OOF score 0.410; raw ratio 0.952; top features sent_lost=0.00 (+0.00), atoms_lost=0.00 (+0.00), atoms_inserted=0.00 (+0.00); atoms removed -, added -
- 2307.04736 (V02) OOF score 0.410; raw ratio 0.988; top features sent_lost=0.00 (+0.00), atoms_lost=0.00 (+0.00), atoms_inserted=0.00 (+0.00); atoms removed -, added -
- 2405.08889 (V02) OOF score 0.410; raw ratio 0.996; top features sent_lost=0.00 (+0.00), atoms_lost=0.00 (+0.00), atoms_inserted=0.00 (+0.00); atoms removed -, added -

Quotes are cut to 15 words or fewer; no abstract text is reproduced beyond that.
