"""Fit the v0.3 drift scorer on the 200 development papers (E1 80 + v0.2 validation 120; both tests are spent).

Steps (SPEC v0.3, "Verdict"):
 1. Read each paper's v1 and pinned-latest abs pages from the local caches (offline; no network) and compute
    every candidate feature (src/preprint_drift/score.py). Written to dev/features_v03.csv.
 2. L2-regularised logistic regression in numpy (Newton's method), standardised features, fitted on papers whose
    cleaned abstract or title changed (identical ones get score 0 by rule and carry no information).
 3. Feature sets: a handful of sets written down from reasoning (below), compared by 5-fold stratified CV
    (seed 20261207); no search over subsets.
 4. Threshold: on the pooled out-of-fold scores, the one that maximises recall with false-alarm <= 0.12.
    A nested CV (threshold chosen inside each training part) gives the honest estimate as well.
 5. Refit on all 200 and write src/preprint_drift/model_v03.json; write dev/dev_results_v03.md.

Inputs besides the labels and caches: dev/v02_verdicts.csv, the v0.2.0 headline_drift per paper (E1: the v0.2.0
code rerun offline before any v0.3 change; v0.2 validation: the frozen run's reports in
/home/claude/drift/v02_validation/run/reports_v02).

Usage: python dev/fit_v03.py
"""

from __future__ import annotations

import csv
import json
import math
import sys
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))

from preprint_drift import __version__  # noqa: E402
from preprint_drift.clean import clean  # noqa: E402
from preprint_drift.extract import parse_abs  # noqa: E402
from preprint_drift.fetch import Fetcher  # noqa: E402
from preprint_drift.ids import parse_id  # noqa: E402
from preprint_drift.score import FEATURES, compute, transform  # noqa: E402

DRIFT = Path("/home/claude/drift")
E1_LABELS = ROOT / "eval" / "labels_frozen.csv"
E1_SAMPLE = DRIFT / "eval" / "sample.csv"
V02_LABELS = ROOT / "eval" / "v02_validation" / "labels_frozen.csv"
V02_SAMPLE = ROOT / "eval" / "v02_validation" / "sample.csv"
V02_CACHE = DRIFT / "v02_validation" / "cache"
SEED = 20261207
K = 5
MAX_FA = 0.12
QUOTE_WORDS = 15

# Feature sets, each written down from reasoning (at most 10 features each). Every set has abstract_changed: the
# labels judge abstracts only, so a title-only change must be able to score low.
FEATURE_SETS = {
    # one feature per resolution, the plainest form of each, as the spec lists them
    "A_one_per_resolution": ["abstract_changed", "char_change", "word_change", "sent_removed", "atoms_changed", "title_changed"],
    # the labels ask about claims REMOVED or CHANGED; added detail is a "no". So use the removal side of each
    # resolution plus the number flag
    "B_removal_side": ["abstract_changed", "char_change", "word_removed", "sent_removed", "claim_changed", "atoms_removed",
                       "number_lost", "title_dropped"],
    # B plus the additions, so the model can learn that pure additions matter less (title left out: 10 max)
    "C_both_directions": ["abstract_changed", "char_change", "word_removed", "word_added", "sent_removed", "sent_added",
                          "claim_changed", "atoms_removed", "atoms_added", "number_lost"],
    # small edits are what the ratio baseline misses: atoms and the number flag, with character change for size
    "D_atoms_focus": ["abstract_changed", "char_change", "atoms_changed", "number_lost", "scope_changed", "claim_changed"],
    # A with R3 read as v0.2 did: a sentence counts as removed only when its content words are gone too
    # (a merged or split sentence is not a removal; the labels ask what was removed)
    "F_one_per_resolution_content_lost": ["abstract_changed", "char_change", "word_change", "sent_lost",
                                          "atoms_changed", "title_changed"],
    # the spec's literal R4: atoms of claim sentences only (A with claim-sentence atoms and the number flag)
    "E_claim_sentence_atoms": ["abstract_changed", "char_change", "word_change", "sent_removed", "claim_changed",
                               "claim_atoms_changed", "claim_number_lost", "title_changed"],
}
LAMBDAS = [0.3, 1.0, 3.0]   # L2 strength on standardised coefficients (intercept unpenalised)
LOGLOSS_TIE = 0.005          # candidates this close to the best out-of-fold log-loss count as tied


def invented_paraphrases() -> "list[tuple[str, str]]":
    """The invented paraphrase pairs of the test suite (no real arXiv text): pure rewording and restructuring
    that the labelling instructions call 'no'. Used only to break ties between equally good candidates."""
    sys.path.insert(0, str(ROOT / "tests"))
    import test_audit
    import test_paraphrase
    return list(test_paraphrase.PARAPHRASES) + list(test_audit.PARAPHRASES)


# --------------------------------------------------------------------------
# data
# --------------------------------------------------------------------------
def load_papers() -> "list[dict]":
    rows = []
    lat = {r["arxiv_id"]: int(r["latest_version"]) for r in csv.DictReader(open(E1_SAMPLE))}
    for r in csv.DictReader(open(E1_LABELS)):
        rows.append({"id": r["arxiv_id"], "set": "E1", "label": r["final"].strip().lower(),
                     "latest": lat[r["arxiv_id"]], "cache": None})
    lat = {r["arxiv_id"]: int(r["latest_version"]) for r in csv.DictReader(open(V02_SAMPLE))}
    for r in csv.DictReader(open(V02_LABELS)):
        rows.append({"id": r["arxiv_id"], "set": "V02", "label": r["label"].strip().lower(),
                     "latest": lat[r["arxiv_id"]], "cache": str(V02_CACHE)})
    v02 = {r["arxiv_id"]: int(r["v02_headline_drift"]) for r in csv.DictReader(open(HERE / "v02_verdicts.csv"))}
    for row in rows:
        f = Fetcher(cache_dir=row["cache"], offline=True)   # offline: a cache miss is an error, never a fetch
        aid = parse_id(row["id"])
        for tag, v in (("old", 1), ("new", row["latest"])):
            meta = parse_abs((f._dir(aid, v) / "abs.html").read_text(encoding="utf-8"))
            row[tag + "_title"], row[tag + "_abs"] = meta["title"], meta["abstract"]
        res = compute(row["old_title"], row["old_abs"], row["new_title"], row["new_abs"])
        row["features"], row["evidence"], row["identical"] = res["features"], res["evidence"], res["identical"]
        row["y"] = int(row["label"] == "yes")
        row["ratio_raw"] = SequenceMatcher(None, row["old_abs"], row["new_abs"]).ratio()   # as registered (A3.1)
        row["ratio_clean"] = SequenceMatcher(None, clean(row["old_abs"]), clean(row["new_abs"]),
                                             autojunk=False).ratio()
        row["v02"] = v02[row["id"]]
    return rows


def write_features(rows, path):
    names = list(FEATURES)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["arxiv_id", "set", "label", "identical", "ratio_raw", "ratio_clean", "v02_headline_drift"] + names)
        for r in rows:
            w.writerow([r["id"], r["set"], r["label"], int(r["identical"]), f"{r['ratio_raw']:.4f}",
                        f"{r['ratio_clean']:.4f}", r["v02"]] + [f"{r['features'][n]:.4f}" for n in names])


# --------------------------------------------------------------------------
# model
# --------------------------------------------------------------------------
def design(rows, names):
    return np.array([[transform(n, r["features"][n]) for n in names] for r in rows], dtype=float)


def fit_logistic(X, y, lam):
    """L2 logistic regression by Newton's method on standardised X. Returns (mean, std, coef, intercept)."""
    mean, std = X.mean(0), X.std(0)
    std[std == 0] = 1.0
    Z = np.hstack([np.ones((len(X), 1)), (X - mean) / std])
    w = np.zeros(Z.shape[1])
    pen = np.full(Z.shape[1], lam)
    pen[0] = 0.0
    for _ in range(100):
        p = 1 / (1 + np.exp(-Z @ w))
        grad = Z.T @ (p - y) + pen * w
        H = (Z * (p * (1 - p))[:, None]).T @ Z + np.diag(pen)
        step = np.linalg.solve(H, grad)
        w -= step
        if np.max(np.abs(step)) < 1e-10:
            break
    return mean, std, w[1:], w[0]


def predict(rows, names, model):
    mean, std, coef, b = model
    X = design(rows, names)
    p = 1 / (1 + np.exp(-(b + ((X - mean) / std) @ coef)))
    return np.where([r["identical"] for r in rows], 0.0, p)


def folds(rows, k=K, seed=SEED):
    """Stratified folds: positives and negatives permuted separately, then dealt round-robin."""
    rng = np.random.default_rng(seed)
    f = np.zeros(len(rows), dtype=int)
    for lab in (1, 0):
        idx = np.array([i for i, r in enumerate(rows) if r["y"] == lab])
        f[idx[rng.permutation(len(idx))]] = np.arange(len(idx)) % k
    return f


def train(rows, names, lam):
    fit_rows = [r for r in rows if not r["identical"]]
    return fit_logistic(design(fit_rows, names), np.array([r["y"] for r in fit_rows], float), lam)


def oof_scores(rows, names, lam, fold_of):
    s = np.zeros(len(rows))
    for k in range(K):
        tr = [r for r, f in zip(rows, fold_of) if f != k]
        te_idx = [i for i, f in enumerate(fold_of) if f == k]
        s[te_idx] = predict([rows[i] for i in te_idx], names, train(tr, names, lam))
    return s


def pick_threshold(scores, y, max_fa=MAX_FA):
    """Maximise recall subject to false-alarm <= max_fa; ties go to the higher threshold. The threshold sits
    halfway between the lowest score called 'drift' and the next lower score, and is never 0 (score 0 means
    identical abstracts, which are never drift)."""
    cands = sorted(set(scores[scores > 0]), reverse=True)
    best, best_rec = None, -1.0
    neg = max(1, int((y == 0).sum()))
    for t in cands:
        call = scores >= t
        fa = (call & (y == 0)).sum() / neg
        if fa > max_fa:
            break
        rec = (call & (y == 1)).sum() / max(1, int((y == 1).sum()))
        if rec > best_rec:
            best, best_rec = t, rec
    if best is None:
        return 1.0
    lower = [s for s in scores if s < best]
    return float((best + max(lower)) / 2) if lower and max(lower) > 0 else float(best / 2)


def nested_predictions(rows, names, lam, fold_of):
    """Honest out-of-fold verdicts: for each outer fold, the threshold is chosen by an inner 4-fold CV on the
    training part only, the model refitted on the training part, then applied to the held-out fold."""
    pred = np.zeros(len(rows), dtype=bool)
    for k in range(K):
        tr_idx = [i for i, f in enumerate(fold_of) if f != k]
        te_idx = [i for i, f in enumerate(fold_of) if f == k]
        tr = [rows[i] for i in tr_idx]
        inner = folds(tr, k=K - 1, seed=SEED + 1 + k)
        s = np.zeros(len(tr))
        for j in range(K - 1):
            a = [r for r, f in zip(tr, inner) if f != j]
            b_idx = [i for i, f in enumerate(inner) if f == j]
            s[b_idx] = predict([tr[i] for i in b_idx], names, train(a, names, lam))
        t = pick_threshold(s, np.array([r["y"] for r in tr]))
        pred[te_idx] = predict([rows[i] for i in te_idx], names, train(tr, names, lam)) >= t
    return pred


# --------------------------------------------------------------------------
# reporting
# --------------------------------------------------------------------------
def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def rates(pred, y):
    pred, y = np.asarray(pred, bool), np.asarray(y, int)
    tp, fn = int((pred & (y == 1)).sum()), int((~pred & (y == 1)).sum())
    fp, tn = int((pred & (y == 0)).sum()), int((~pred & (y == 0)).sum())
    return tp, fn, fp, tn


def row_md(name, pred, y):
    tp, fn, fp, tn = rates(pred, y)
    rl, rh = wilson(tp, tp + fn)
    fl, fh = wilson(fp, fp + tn)
    return (f"| {name} | {tp} | {fn} | {fp} | {tn} | {tp}/{tp + fn} = {tp / (tp + fn):.2f} ({rl:.2f} to {rh:.2f}) "
            f"| {fp}/{fp + tn} = {fp / (fp + tn):.2f} ({fl:.2f} to {fh:.2f}) |")


def logloss(s, y):
    s = np.clip(s, 1e-6, 1 - 1e-6)
    return float(-np.mean(y * np.log(s) + (1 - y) * np.log(1 - s)))


def auc_changed(s, y, rows):
    """AUC among papers whose cleaned abstract or title changed (identical ones are trivially 'no')."""
    idx = [i for i, r in enumerate(rows) if not r["identical"]]
    pos = [s[i] for i in idx if y[i] == 1]
    neg = [s[i] for i in idx if y[i] == 0]
    return sum((p > q) + 0.5 * (p == q) for p in pos for q in neg) / (len(pos) * len(neg))


def short(text, n=QUOTE_WORDS):
    w = " ".join(str(text).split()).split(" ")
    return " ".join(w[:n]) + (" ..." if len(w) > n else "")


def main() -> int:
    rows = load_papers()
    write_features(rows, HERE / "features_v03.csv")
    y = np.array([r["y"] for r in rows])
    fold_of = folds(rows)

    # 1. compare the reasoned feature sets and L2 strengths by CV
    grid = []
    for name, feats in FEATURE_SETS.items():
        for lam in LAMBDAS:
            s = oof_scores(rows, feats, lam, fold_of)
            t = pick_threshold(s, y)
            tp, fn, fp, tn = rates(s >= t, y)
            grid.append({"set": name, "lam": lam, "logloss": logloss(s, y), "auc": auc_changed(s, y, rows),
                         "recall": tp / (tp + fn), "fa": fp / (fp + tn), "tp": tp, "fp": fp})
    # choose by out-of-fold log-loss (a smooth score, less noisy than recall at one threshold); candidates within
    # LOGLOSS_TIE of the best are tied, and the tie goes to the one that flags the fewest invented paraphrases
    # (model fitted on all 200, threshold from its own CV)
    para = invented_paraphrases()
    para_rows = [{"features": compute("T", o, "T", n)["features"], "identical": False} for o, n in para]
    floor = min(g["logloss"] for g in grid)
    for g in grid:
        if g["logloss"] <= floor + LOGLOSS_TIE:
            feats = FEATURE_SETS[g["set"]]
            t = pick_threshold(oof_scores(rows, feats, g["lam"], fold_of), y)
            g["para"] = int((predict(para_rows, feats, train(rows, feats, g["lam"])) >= t).sum())
    best = min((g for g in grid if "para" in g), key=lambda g: (g["para"], round(g["logloss"], 4), -g["auc"]))
    names, lam = FEATURE_SETS[best["set"]], best["lam"]

    # 2. out-of-fold scores of the chosen model, threshold, nested estimate
    s = oof_scores(rows, names, lam, fold_of)
    thr = pick_threshold(s, y)
    oof_pred = s >= thr
    nested = nested_predictions(rows, names, lam, fold_of)

    # 3. refit on all 200 and save
    mean, std, coef, b = train(rows, names, lam)
    model = {"version": __version__, "features": names, "transforms": [FEATURES[n][1] for n in names],
             "mean": [round(float(v), 6) for v in mean], "std": [round(float(v), 6) for v in std],
             "coef": [round(float(v), 6) for v in coef], "intercept": round(float(b), 6),
             "threshold": round(thr, 6), "l2_lambda": lam, "max_false_alarm_cv": MAX_FA, "cv_seed": SEED,
             "fitted_on": "200 development papers (E1 80 + v0.2 validation 120); identical cleaned "
                          "abstract+title pairs excluded from the fit (score 0 by rule)",
             "fitting_script": "dev/fit_v03.py"}
    (ROOT / "src" / "preprint_drift" / "model_v03.json").write_text(json.dumps(model, indent=2) + "\n")
    full = predict(rows, names, (mean, std, coef, b))

    # 4. results
    base_raw = np.array([r["ratio_raw"] < 0.95 for r in rows])
    base_clean = np.array([r["ratio_clean"] < 0.95 for r in rows])
    v02 = np.array([bool(r["v02"]) for r in rows])
    n_ident = sum(r["identical"] for r in rows)
    out = ["# v0.3 development results (200 papers; cross-validated)", "",
           f"preprint-drift {__version__}. Development papers: E1 (80) and the v0.2 validation sample (120), both "
           "already spent. Labels: E1 `final`, v0.2 validation `label`. Every number is on these 200 papers. "
           "The out-of-fold rows use models that did not see the scored paper; the feature set, L2 strength and "
           "threshold were still chosen on these papers, so even out-of-fold numbers are development numbers. "
           "Whether v0.3 works is decided only by the pre-registered test on a fresh sample (PROTOCOL.md A5).", "",
           f"Positives (label yes): {int(y.sum())}; negatives: {int((1 - y).sum())}; papers with identical cleaned "
           f"abstract and title (score 0 by rule): {n_ident} (all label no: "
           f"{all(r['y'] == 0 for r in rows if r['identical'])}). Folds: stratified 5-fold, numpy "
           f"default_rng({SEED}). All data read offline from the local caches (no network).", "",
           "## Feature sets compared (out-of-fold, same folds)", "",
           "| Set | L2 lambda | OOF log-loss | OOF AUC (changed papers) | Recall at its CV threshold | FA | "
           f"Invented paraphrases flagged (of {len(para)}; tied candidates only) |",
           "|---|---|---|---|---|---|---|"]
    for g in grid:
        out.append(f"| {g['set']} | {g['lam']} | {g['logloss']:.4f} | {g['auc']:.3f} | {g['tp']}/{int(y.sum())} = "
                   f"{g['recall']:.2f} | {g['fp']}/{int((1 - y).sum())} = {g['fa']:.2f} | {g.get('para', '')} |")
    out += ["", f"Chosen: **{best['set']}**, lambda {lam}. Rule: lowest out-of-fold log-loss; candidates within "
            f"{LOGLOSS_TIE} of the best are tied and the tie goes to the fewest invented paraphrases flagged "
            "(tests/test_paraphrase.py and tests/test_audit.py, invented text that the labelling instructions "
            "would call 'no'). Sets: " +
            "; ".join(f"{k} = {', '.join(v)}" for k, v in FEATURE_SETS.items()), "",
            "**Post-review rules (disclosure).** These were added or changed AFTER looking at development misses "
            "and false alarms, so they are informed by these 200 papers (all are general language rules, none names "
            "a paper): the `abstract_changed` feature (title-only changes were scoring as drift; the labels judge "
            "abstracts only); R4 atoms read from every abstract sentence, not only claim-cue sentences "
            "(DEVIATION from the spec's 'claim sentences': number changes in result sentences without a cue word, "
            "such as 'we forecast', were missed; set E keeps the literal version for comparison); a number that is "
            "only added does not count (added detail); 'that' = 'which'; 'one' + a verb in -s is a pronoun; 'no.' "
            "before a number is not a negation; scope windows of 2 content words, not 3; verb forms of listed "
            "words compared as one; a scope phrase whose words are all still in the other abstract is re-expressed, "
            "not changed; modal strength compared as presence; 'only' is an atom by itself; `sent_lost` (set F); "
            "thousands separators and 'percent' in the cleaner; the paraphrase tie-break. Out-of-fold numbers "
            "below are therefore still optimistic.", "",
            "## Out-of-fold verdicts vs baselines", "",
            "| Method | TP | FN | FP | TN | Recall (Wilson 95%) | False alarm (Wilson 95%) |",
            "|---|---|---|---|---|---|---|",
            row_md(f"v0.3 out-of-fold, threshold {thr:.3f} chosen on these OOF scores", oof_pred, y),
            row_md("v0.3 nested CV (threshold chosen inside each training part; honest)", nested, y),
            row_md("v0.3 IN-SAMPLE (final model refitted on all 200)", full >= thr, y),
            row_md("Baseline: raw ratio < 0.95 (difflib default, as registered)", base_raw, y),
            row_md("Baseline: cleaned ratio < 0.95 (autojunk off)", base_clean, y),
            row_md("v0.2.0 (E1: rerun offline; v0.2 validation: frozen run reports)", v02, y),
            "", "Changed-abstract negatives only (identical pairs removed): "
            + ", ".join(f"{nm} {int((p & (y == 0) & ~np.array([r['identical'] for r in rows])).sum())}/"
                        f"{sum(1 for r in rows if not r['identical'] and r['y'] == 0)}"
                        for nm, p in (("v0.3 OOF", oof_pred), ("nested", nested), ("raw baseline", base_raw),
                                      ("cleaned baseline", base_clean), ("v0.2", v02))), "",
            "## Final model (refitted on all 200)", "",
            f"drift_score = logistic({b:.4f} + sum coef * (T(x) - mean) / std); headline_drift = score >= {thr:.4f}",
            "", "| Feature | Resolution | Transform | Mean | Std | Coefficient |", "|---|---|---|---|---|---|"]
    for n, m_, sd, c in zip(names, mean, std, coef):
        out.append(f"| {n} | {FEATURES[n][0]} | {FEATURES[n][1]} | {m_:.4f} | {sd:.4f} | {c:+.4f} |")

    def top_feats(i):
        r = rows[i]
        cs = sorted(((n, c * (transform(n, r["features"][n]) - transform(n, 0)) / sd)
                     for n, sd, c in zip(names, std, coef)), key=lambda t: -abs(t[1]))[:3]
        return ", ".join(f"{n}={r['features'][n]:.2f} ({v:+.2f})" for n, v in cs)

    def atoms_line(i):
        ev = rows[i]["evidence"]
        rem = [f"{f}:{t}" for f, _, t in ev["atoms_removed"][:3]]
        add = [f"{f}:{t}" for f, _, t in ev["atoms_added"][:3]]
        return f"atoms removed {rem or '-'}, added {add or '-'}"

    out += ["", "## Out-of-fold misses (label yes, OOF score below threshold)", ""]
    for i in np.argsort(-s):
        if y[i] == 1 and not oof_pred[i]:
            r = rows[i]
            out.append(f"- {r['id']} ({r['set']}) OOF score {s[i]:.3f}; raw ratio {r['ratio_raw']:.3f}; "
                       f"top features {top_feats(i)}; {short(atoms_line(i), QUOTE_WORDS)}")
    out += ["", "## Out-of-fold false alarms (label no, OOF score at or above threshold)", ""]
    for i in np.argsort(-s):
        if y[i] == 0 and oof_pred[i]:
            r = rows[i]
            out.append(f"- {r['id']} ({r['set']}) OOF score {s[i]:.3f}; raw ratio {r['ratio_raw']:.3f}; "
                       f"top features {top_feats(i)}; {short(atoms_line(i), QUOTE_WORDS)}")
    out += ["", f"Quotes are cut to {QUOTE_WORDS} words or fewer; no abstract text is reproduced beyond that.", ""]
    (HERE / "dev_results_v03.md").write_text("\n".join(out))
    print("\n".join(out[:40]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
