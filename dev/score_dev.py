"""IN-SAMPLE development scoring for preprint-drift (not a validation).

Runs the tool offline (local cache only) on the 80 E1 development papers and compares the headline verdict
(`headline_drift`) with the frozen labels. v0.1 numbers come from the stored E1 reports; v0.2 numbers come
from rerunning the current code through the CLI with --offline. Output: dev/dev_results.md.

Usage:  python dev/score_dev.py [--labels PATH] [--sample PATH] [--v01-reports DIR] [--out PATH]

These numbers are measured on the papers the v0.2 rules were developed on, so they are optimistic.
Whether v0.2 works is decided only by the separate pre-registered validation test.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import sys
import tempfile
from collections import Counter
from contextlib import redirect_stderr
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))

from preprint_drift import __version__, claims  # noqa: E402
from preprint_drift.cli import main  # noqa: E402

DRIFT = "/home/claude/drift"
NEW_CODES = ("ABSTRACT_SCOPE_NARROWED", "ABSTRACT_ALTERNATIVE_DROPPED", "ABSTRACT_CLAIM_WEAKENED")
QUOTE_WORDS = 15   # never quote more than this many words of arXiv text


def wilson(k: int, n: int, z: float = 1.96) -> "tuple[float, float]":
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def short(text: str, n: int = QUOTE_WORDS) -> str:
    words = " ".join(str(text).split()).split(" ")
    return " ".join(words[:n]) + (" ..." if len(words) > n else "")


def run_v02(aid: str, latest: int, cache_dir: "str | None") -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "r.json"
        argv = [aid, "--offline", "--quiet", "--to", str(latest), "--json", str(out)]
        if cache_dir:
            argv += ["--cache-dir", cache_dir]
        err = io.StringIO()
        with redirect_stderr(err):
            code = main(argv)
        if code not in (0, 1):
            raise RuntimeError(f"{aid}: exit {code}: {err.getvalue().strip()}")
        return json.loads(out.read_text())


def high_codes(report: dict) -> "list[str]":
    return sorted({f["code"] for f in report["first_to_latest"]["flags"] if f["severity"] == "high"})


def table(rows, key):
    t = Counter((r["label"], r[key]) for r in rows)
    tp, fn = t[("yes", True)], t[("yes", False)]
    fp, tn = t[("no", True)], t[("no", False)]
    rec, fa = (tp / (tp + fn) if tp + fn else 0.0), (fp / (fp + tn) if fp + tn else 0.0)
    rl, rh = wilson(tp, tp + fn)
    fl, fh = wilson(fp, fp + tn)
    return tp, fn, fp, tn, rec, (rl, rh), fa, (fl, fh)


def main_dev(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--labels", default=str(ROOT / "eval" / "labels_frozen.csv"))
    p.add_argument("--sample", default=f"{DRIFT}/eval/sample.csv")
    p.add_argument("--v01-reports", default=f"{DRIFT}/e1/reports")
    p.add_argument("--cache-dir", default=None, help="preprint-drift cache (default ~/.cache/preprint-drift)")
    p.add_argument("--out", default=str(HERE / "dev_results.md"))
    args = p.parse_args(argv)

    labels = {r["arxiv_id"]: r["final"].strip().lower() for r in csv.DictReader(open(args.labels))}
    latest = {r["arxiv_id"]: int(r["latest_version"]) for r in csv.DictReader(open(args.sample))}

    rows, net = [], 0
    for aid in sorted(labels):
        old = json.loads((Path(args.v01_reports) / f"{aid}.json").read_text())
        lat = latest.get(aid, old["versions"][-1]["version"])
        new = run_v02(aid, lat, args.cache_dir)
        net += sum(int(n.split("network requests: ")[1]) for n in new["notes"] if "network requests: " in n)
        rows.append({"id": aid, "label": labels[aid], "v01": old["headline_drift"], "v02": new["headline_drift"],
                     "v01_high": high_codes(old), "v02_high": high_codes(new), "new": new, "lat": lat})
    # the same run without the POST-REVIEW list entries (added after the development misses were reviewed)
    claims.configure(post_review=False)
    try:
        for r in rows:
            r["v02_base"] = run_v02(r["id"], r["lat"], args.cache_dir)["headline_drift"]
    finally:
        claims.configure(post_review=True)

    out = ["# IN-SAMPLE DEVELOPMENT RESULTS - not a validation", "",
           f"preprint-drift {__version__}. These 80 papers (E1) are the development set the v0.2 rules were built "
           "on, so every number below is in-sample and optimistic. Whether v0.2 works is decided only by the "
           "separate pre-registered validation test on a fresh sample (PROTOCOL.md A3).", "",
           f"v0.1: stored E1 reports. v0.2: rerun now from the local cache with `--offline` "
           f"(network requests during this run: {net}). Label = `final` in eval/labels_frozen.csv; "
           "prediction = `headline_drift` (any high flag first -> latest).", "",
           "## Confusion tables", "",
           "| Version | TP | FN | FP | TN | Recall (Wilson 95%) | False-alarm rate (Wilson 95%) |",
           "|---|---|---|---|---|---|---|"]
    for name, key in (("v0.1", "v01"), ("v0.2 without post-review entries", "v02_base"),
                      ("v0.2 as shipped (with post-review entries)", "v02")):
        tp, fn, fp, tn, rec, (rl, rh), fa, (fl, fh) = table(rows, key)
        out.append(f"| {name} | {tp} | {fn} | {fp} | {tn} | {tp}/{tp + fn} = {rec:.2f} ({rl:.2f} to {rh:.2f}) "
                   f"| {fp}/{fp + tn} = {fa:.2f} ({fl:.2f} to {fh:.2f}) |")
    out += ["", "Targets for the later held-out test: recall >= 0.80 and false-alarm rate <= 0.20.", "",
            "**Post-review entries.** These list entries were added by the lead AFTER the development misses had "
            "been reviewed, so they are informed by this development set: hedges "
            + ", ".join(f"`{h}`" for h in claims.POST_REVIEW_HEDGES) + "; claim cues "
            + ", ".join(f"`{c.split('|')[0]}`" for c in claims.POST_REVIEW_CUES)
            + " (all inflections; `characterise` is normalised to `characterize`). The row 'without post-review "
            "entries' leaves them out. Every other section below uses the shipped lists.", ""]

    # per-flag counts: papers where the flag is HIGH first -> latest, split by label
    e0 = run_v02("2611.34924", 3, args.cache_dir)
    e0_terms = sorted(f["detail"]["term"] for f in e0["first_to_latest"]["flags"]
                      if f["severity"] == "high" and f["code"] == "HEADLINE_TERM_DROPPED")
    out += ["## E0 (arXiv:2611.34924, v1 -> v3, offline)", "",
            f"headline_drift = {e0['headline_drift']}; high flags: " + ", ".join(f"`{c}`" for c in high_codes(e0))
            + f"; high dropped terms: {e0_terms}", ""]
    out += ["## Per-flag counts (v0.2, high severity, first -> latest, papers)", "",
            "A 'hit' is a labelled-yes paper with this high flag; a 'false alarm' is a labelled-no paper with it.",
            "", "| Flag | Hits (of yes) | False alarms (of no) | Sole high flag on a false alarm |", "|---|---|---|---|"]
    codes = sorted({c for r in rows for c in r["v02_high"]} | set(NEW_CODES))
    n_yes = sum(r["label"] == "yes" for r in rows)
    n_no = len(rows) - n_yes
    for c in codes:
        hit = sum(c in r["v02_high"] for r in rows if r["label"] == "yes")
        fa = sum(c in r["v02_high"] for r in rows if r["label"] == "no")
        sole = sum(r["v02_high"] == [c] for r in rows if r["label"] == "no")
        out.append(f"| `{c}` | {hit}/{n_yes} | {fa}/{n_no} | {sole} |")
    out.append("")
    # medium counts for the new flags (they decide nothing but show how often they fire)
    out += ["New flags at medium severity (any label, papers): " + ", ".join(
        f"`{c}` {sum(any(f['code'] == c and f['severity'] == 'medium' for f in r['new']['first_to_latest']['flags']) for r in rows)}"
        for c in NEW_CODES), ""]

    def flag_lines(r):
        lines = []
        for f in r["new"]["first_to_latest"]["flags"]:
            if f["severity"] != "high":
                continue
            ev = f["detail"].get("inserted") or f["detail"].get("dropped") or f["detail"].get("removed_words") \
                or f["detail"].get("term") or (f["evidence"][-1] if f["evidence"] else "")
            lines.append(f"  - `{f['code']}`: {short(ev)}")
        return lines

    out += ["## Remaining misses (label yes, v0.2 no headline drift)", ""]
    for r in rows:
        if r["label"] == "yes" and not r["v02"]:
            meds = sorted({f["code"] for f in r["new"]["first_to_latest"]["flags"] if f["severity"] == "medium"})
            out.append(f"- {r['id']} (v0.1 {'caught' if r['v01'] else 'missed'}); medium flags: "
                       + (", ".join(f"`{m}`" for m in meds) or "none"))
    out += ["", "## Remaining false alarms (label no, v0.2 headline drift)", ""]
    for r in rows:
        if r["label"] == "no" and r["v02"]:
            out.append(f"- {r['id']} (v0.1 {'also flagged' if r['v01'] else 'not flagged'}); high flags: "
                       + ", ".join(f"`{c}`" for c in r["v02_high"]))
            out += flag_lines(r)
    out += ["", "## Changes against v0.1", ""]
    for r in rows:
        if r["v01"] != r["v02"]:
            out.append(f"- {r['id']} label {r['label']}: v0.1 {r['v01']} -> v0.2 {r['v02']}; v0.2 high flags: "
                       + (", ".join(f"`{c}`" for c in r["v02_high"]) or "none"))
    out += ["", f"Quotes are cut to {QUOTE_WORDS} words; no abstract text is reproduced beyond that.", ""]
    Path(args.out).write_text("\n".join(out))
    print("\n".join(out[:16]))
    return 0


if __name__ == "__main__":
    sys.exit(main_dev())
