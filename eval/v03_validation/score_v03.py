"""Score the v0.3 validation run (PROTOCOL A5/A6). Written and committed before any result is read."""
import csv, json, math, random, difflib, sys
from pathlib import Path
sys.path.insert(0, "/home/claude/drift/preprint-drift/src")
from preprint_drift.clean import clean
R = Path("/home/claude/drift/v03_validation")
def wilson(k, n, z=1.96):
    p = k / n; d = 1 + z*z/n; c = (p + z*z/(2*n)) / d; h = z*math.sqrt(p*(1-p)/n + z*z/(4*n*n)) / d
    return (round(c-h, 3), round(c+h, 3))
lab = {r["arxiv_id"]: r for r in csv.DictReader(open(R/"labels_out/labels_frozen.csv"))}
ab = {json.loads(l)["arxiv_id"]: json.loads(l) for l in open(R/"private/abstracts.jsonl")}
def rates(pred, col="label"):
    yes = [a for a in lab if lab[a][col] == "yes"]; no = [a for a in lab if lab[a][col] == "no"]
    tp = sum(bool(pred[a]) for a in yes); fp = sum(bool(pred[a]) for a in no)
    return dict(recall=f"{tp}/{len(yes)}", recall_v=round(tp/len(yes), 3), recall_ci=wilson(tp, len(yes)),
                fa=f"{fp}/{len(no)}", fa_v=round(fp/len(no), 3), fa_ci=wilson(fp, len(no)),
                passed=(tp/len(yes) >= 0.80 and fp/len(no) <= 0.20))
rep = {}
for a in lab:
    f = R/"run/reports_v03"/f"{a.replace('/', '_')}.json"
    rep[a] = json.load(open(f)) if f.exists() and f.stat().st_size else None
missing = [a for a, r in rep.items() if r is None]
pred = {a: bool(r and r["headline_drift"]) for a, r in rep.items()}
score = {a: (r["drift_score"] if r else 0.0) for a, r in rep.items()}
out = {"v0.3": rates(pred), "missing_reports": missing}
out["v0.3_with_rerun_based_labels"] = rates(pred, "label_rerun_based")
for pool in ("positive", "negative"):
    no = [a for a in lab if lab[a]["label"] == "no" and lab[a]["pool"] == pool]
    out[f"fa_{pool}_pool"] = f"{sum(pred[a] for a in no)}/{len(no)}"
chg_no = [a for a in lab if lab[a]["label"] == "no" and ab[a]["v1_abstract"] != ab[a]["latest_abstract"]]
out["fa_on_changed_abstract_no"] = f"{sum(pred[a] for a in chg_no)}/{len(chg_no)}"
rnd = random.Random(20261209); ids = list(lab); br = bf = 0
for _ in range(1000):
    s = [rnd.choice(ids) for _ in ids]
    y = [a for a in s if lab[a]["label"] == "yes"]; n = [a for a in s if lab[a]["label"] == "no"]
    br += sum(pred[a] for a in y)/len(y) < 0.80; bf += sum(pred[a] for a in n)/len(n) > 0.20
out["bootstrap_recall_below_0.80"] = br/1000; out["bootstrap_fa_above_0.20"] = bf/1000
raw = {a: difflib.SequenceMatcher(None, ab[a]["v1_abstract"], ab[a]["latest_abstract"]).ratio() < 0.95 for a in lab}
cl = {a: difflib.SequenceMatcher(None, clean(ab[a]["v1_abstract"]), clean(ab[a]["latest_abstract"]), autojunk=False).ratio() < 0.95 for a in lab}
anyc = {a: ab[a]["v1_abstract"] != ab[a]["latest_abstract"] for a in lab}
out["baseline_raw_ratio_lt_0.95"] = rates(raw); out["baseline_cleaned_ratio_lt_0.95"] = rates(cl); out["any_change_rule"] = rates(anyc)
# ROC AUC of drift_score
pos = [score[a] for a in lab if lab[a]["label"] == "yes"]; neg = [score[a] for a in lab if lab[a]["label"] == "no"]
out["auc_drift_score"] = round(sum((p > q) + 0.5*(p == q) for p in pos for q in neg)/(len(pos)*len(neg)), 3)
out["misses"] = [a for a in lab if lab[a]["label"] == "yes" and not pred[a]]
out["false_alarms"] = [a for a in lab if lab[a]["label"] == "no" and pred[a]]
L1 = [lab[a]["L1"] for a in lab]; L2 = [lab[a]["L2"] for a in lab]; n = len(L1)
po = sum(x == y for x, y in zip(L1, L2))/n; p1 = L1.count("yes")/n; p2 = L2.count("yes")/n; pe = p1*p2 + (1-p1)*(1-p2)
out["kappa_L1_L2"] = round((po-pe)/(1-pe), 3); out["L1_rerun_flips"] = sum(lab[a]["L1"] != lab[a]["L1_rerun"] for a in lab)
json.dump(out, open(R/"run/v03_validation_summary.json", "w"), indent=1)
print(json.dumps(out, indent=1))
