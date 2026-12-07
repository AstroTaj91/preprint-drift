"""Score the v0.2 validation run (PROTOCOL A3/A3.1). Written before any result was read."""
import csv, json, math, random, sys, difflib
from pathlib import Path
R = Path("/home/claude/drift/v02_validation")
def wilson(k, n, z=1.96):
    if n == 0: return (float("nan"),) * 2
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(c - h, 3), round(c + h, 3))
lab = {r["arxiv_id"]: r for r in csv.DictReader(open(R / "labels_out/labels_frozen.csv"))}
abs_ = {json.loads(l)["arxiv_id"]: json.loads(l) for l in open(R / "private/abstracts.jsonl")}
def load(d):
    out = {}
    for aid in lab:
        f = R / "run" / d / f"{aid.replace('/', '_')}.json"
        out[aid] = json.load(open(f)) if f.exists() and f.stat().st_size else None
    return out
def rates(pred, labels=None):
    labels = labels or {a: lab[a]["label"] for a in lab}
    yes = [a for a in labels if labels[a] == "yes"]; no = [a for a in labels if labels[a] == "no"]
    tp = sum(bool(pred[a]) for a in yes); fp = sum(bool(pred[a]) for a in no)
    return dict(recall=f"{tp}/{len(yes)}", recall_v=round(tp / len(yes), 3), recall_ci=wilson(tp, len(yes)),
                fa=f"{fp}/{len(no)}", fa_v=round(fp / len(no), 3), fa_ci=wilson(fp, len(no)),
                passed=(tp / len(yes) >= 0.80 and fp / len(no) <= 0.20))
res = {}
for tag, d in (("v0.2", "reports_v02"), ("v0.1", "reports_v01")):
    rep = load(d)
    missing = [a for a, r in rep.items() if r is None]
    if len(missing) == len(rep): continue
    pred = {a: (r["headline_drift"] if r else False) for a, r in rep.items()}
    res[tag] = rates(pred); res[tag]["missing_reports"] = missing
    if tag == "v0.2":
        # A3.1 secondaries
        for pool in ("positive", "negative"):
            no = [a for a in lab if lab[a]["label"] == "no" and lab[a]["pool"] == pool]
            fp = sum(bool(pred[a]) for a in no); res[tag][f"fa_{pool}_pool"] = f"{fp}/{len(no)}"
        changed_no = [a for a in lab if lab[a]["label"] == "no" and abs_[a]["v1_abstract"] != abs_[a]["latest_abstract"]]
        res[tag]["fa_on_changed_no"] = f"{sum(bool(pred[a]) for a in changed_no)}/{len(changed_no)}"
        rr = {a: lab[a]["L1_rerun"] if lab[a]["L1_rerun"] == (lab[a]["L2"]) else lab[a]["label"] for a in lab}
        alt = {a: (lab[a]["L1_rerun"] if lab[a]["L1_rerun"] == lab[a]["L2"] else (lab[a]["L3"] or lab[a]["label"])) for a in lab}
        res[tag]["with_L1_rerun_labels"] = rates(pred, alt)
        rnd = random.Random(20261208); flips_r = flips_f = 0
        ids = list(lab)
        for _ in range(1000):
            s = [rnd.choice(ids) for _ in ids]
            y = [a for a in s if lab[a]["label"] == "yes"]; n = [a for a in s if lab[a]["label"] == "no"]
            if y and sum(bool(pred[a]) for a in y) / len(y) < 0.80: flips_r += 1
            if n and sum(bool(pred[a]) for a in n) / len(n) > 0.20: flips_f += 1
        res[tag]["bootstrap_recall_below_0.80"] = flips_r / 1000; res[tag]["bootstrap_fa_above_0.20"] = flips_f / 1000
        codes = {}
        for a, r in rep.items():
            if not r: continue
            for f in r["first_to_latest"]["flags"]:
                if f["severity"] == "high":
                    k = codes.setdefault(f["code"], {"yes": set(), "no": set()}); k[lab[a]["label"]].add(a)
        res[tag]["high_flag_breakdown"] = {c: {"on_yes": len(v["yes"]), "on_no": len(v["no"])} for c, v in sorted(codes.items())}
        res[tag]["misses"] = [a for a in lab if lab[a]["label"] == "yes" and not pred[a]]
        res[tag]["false_alarms"] = [a for a in lab if lab[a]["label"] == "no" and pred[a]]
base = {a: difflib.SequenceMatcher(None, abs_[a]["v1_abstract"], abs_[a]["latest_abstract"]).ratio() < 0.95 for a in lab}
res["baseline_ratio_lt_0.95"] = rates(base)
n = len(lab); L1 = [lab[a]["L1"] for a in lab]; L2 = [lab[a]["L2"] for a in lab]
po = sum(x == y for x, y in zip(L1, L2)) / n; p1 = L1.count("yes") / n; p2 = L2.count("yes") / n
res["kappa_L1_L2"] = round((po - (p1 * p2 + (1 - p1) * (1 - p2))) / (1 - (p1 * p2 + (1 - p1) * (1 - p2))), 3)
res["L1_rerun_flips"] = sum(lab[a]["L1"] != lab[a]["L1_rerun"] for a in lab)
json.dump(res, open(R / "run/v02_validation_summary.json", "w"), indent=1, default=list)
print(json.dumps(res, indent=1, default=list))
