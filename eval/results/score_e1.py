"""Score E1 and E2 for preprint-drift (the code that produced eval/results/m13_e1_*.{csv,json}).

Inputs (paths set below): the frozen labels (eval/labels_frozen.csv), the per-paper JSON reports written by
run_e1.sh, and the v1/latest abstracts fetched for labelling (not redistributed; re-fetch them from arXiv).
"""
import collections, csv, json, math, sys
import numpy as np

LABELS = "eval/labels_frozen.csv"
REPORTS = sys.argv[1] if len(sys.argv) > 1 else "e1/reports"
ABSTRACTS = sys.argv[2] if len(sys.argv) > 2 else "eval/abstracts.jsonl"


def wilson(k, n, z=1.96):
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return p, c - h, c + h


labs = {r["arxiv_id"]: r for r in csv.DictReader(open(LABELS))}
abst = {json.loads(l)["arxiv_id"]: json.loads(l) for l in open(ABSTRACTS)}
rows = []
for aid, r in labs.items():
    rep = json.load(open(f"{REPORTS}/{aid.replace('/', '_')}.json"))
    fl = rep["first_to_latest"]["flags"]
    a = abst[aid]
    rows.append(dict(id=aid, pool=r["pool"], label=r["final"], L1=r["L1"], L2=r["L2"],
                     drift=bool(rep["headline_drift"]), flags=fl,
                     high=[f["code"] for f in fl if f["severity"] == "high"],
                     same_abs=a["v1_abstract"].strip() == a["latest_abstract"].strip(),
                     stub="withdraw" in a["latest_abstract"].lower()))
pos = [r for r in rows if r["label"] == "yes"]
neg = [r for r in rows if r["label"] == "no"]
tp = sum(r["drift"] for r in pos)
fp = sum(r["drift"] for r in neg)
rec, far = wilson(tp, len(pos)), wilson(fp, len(neg))
print(f"recall {tp}/{len(pos)} = {rec[0]:.3f} [{rec[1]:.3f}, {rec[2]:.3f}]")
print(f"false-alarm {fp}/{len(neg)} = {far[0]:.3f} [{far[1]:.3f}, {far[2]:.3f}]")
print("E1 verdict:", "PASS" if rec[0] >= 0.80 and far[0] <= 0.20 else "KILLED")

a = [r["L1"] == "yes" for r in rows]
b = [r["L2"] == "yes" for r in rows]
po = np.mean([x == y for x, y in zip(a, b)])
pe = np.mean(a) * np.mean(b) + (1 - np.mean(a)) * (1 - np.mean(b))
print(f"kappa L1-L2 = {(po - pe) / (1 - pe):.3f}")
nc = [r for r in neg if not r["same_abs"]]
print(f"false alarms, label-no with changed abstract: {sum(r['drift'] for r in nc)}/{len(nc)}")
rng = np.random.default_rng(20261207)
P = np.array([r["drift"] for r in pos])
N = np.array([r["drift"] for r in neg])
B = 1000
fr = sum(rng.choice(P, len(P)).mean() < 0.80 for _ in range(B)) / B
ff = sum(rng.choice(N, len(N)).mean() > 0.20 for _ in range(B)) / B
print(f"bootstrap: recall < 0.80 in {fr:.3f}; false-alarm > 0.20 in {ff:.3f}")

# Exploratory only (rule chosen after seeing the data; not a result)
ABS = {"ABSTRACT_SENTENCE_REMOVED", "ABSTRACT_NEGATION_CHANGED", "NUMBER_CHANGED", "HEADLINE_TERM_DROPPED", "TITLE_CHANGED"}
expl = lambda r: any(f["severity"] in ("high", "medium") and f["code"] in ABS for f in r["flags"])
print(f"EXPLORATORY abstract-level medium+: recall {sum(map(expl, pos))}/{len(pos)}, false-alarm {sum(map(expl, neg))}/{len(neg)}")
