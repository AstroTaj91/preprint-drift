"""Check on the 200 development papers that --abstract-only gives the identical verdict to full mode.

Runs the CLI twice per paper, offline from the local caches (no network): full mode and --abstract-only.
Compares drift_score, headline_drift, threshold, what_changed and top_contributors, and the exit code.
Writes dev/abstract_only_check.md.  Usage: python dev/check_abstract_only.py
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
from contextlib import redirect_stderr
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
sys.path.insert(0, str(HERE))

from fit_v03 import E1_LABELS, E1_SAMPLE, V02_CACHE, V02_LABELS, V02_SAMPLE  # noqa: E402,F401
from preprint_drift import __version__  # noqa: E402
from preprint_drift.cli import main  # noqa: E402

import csv  # noqa: E402

KEYS = ("drift_score", "headline_drift", "threshold", "what_changed", "top_contributors", "score_features")


def papers():
    lat = {r["arxiv_id"]: r["latest_version"] for r in csv.DictReader(open(E1_SAMPLE))}
    for r in csv.DictReader(open(E1_LABELS)):
        yield r["arxiv_id"], lat[r["arxiv_id"]], None
    lat = {r["arxiv_id"]: r["latest_version"] for r in csv.DictReader(open(V02_SAMPLE))}
    for r in csv.DictReader(open(V02_LABELS)):
        yield r["arxiv_id"], lat[r["arxiv_id"]], str(V02_CACHE)


def run(aid, latest, cache, extra):
    with tempfile.TemporaryDirectory() as t:
        out = Path(t) / "r.json"
        argv = [aid, "--offline", "--quiet", "--from", "1", "--to", latest, "--json", str(out)] + extra
        if cache:
            argv += ["--cache-dir", cache]
        with redirect_stderr(io.StringIO()):
            code = main(argv)
        return code, json.loads(out.read_text())


def main_check() -> int:
    n, diffs, net = 0, [], 0
    for aid, latest, cache in papers():
        c1, full = run(aid, latest, cache, [])
        c2, abs_only = run(aid, latest, cache, ["--abstract-only"])
        n += 1
        for rep in (full, abs_only):
            net += sum(int(x.split("network requests: ")[1]) for x in rep["notes"] if "network requests: " in x)
        bad = [k for k in KEYS if full[k] != abs_only[k]] + (["exit code"] if c1 != c2 else [])
        if bad:
            diffs.append((aid, bad))
    lines = ["# --abstract-only equals full mode (development papers)", "",
             f"preprint-drift {__version__}; {n} papers, each run offline in full mode and with --abstract-only. "
             f"Compared: {', '.join(KEYS)}, exit code. Network requests during the check: {net}.", "",
             f"Papers with any difference: {len(diffs)}."]
    lines += [f"- {a}: {', '.join(b)}" for a, b in diffs]
    (HERE / "abstract_only_check.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 1 if diffs else 0


if __name__ == "__main__":
    sys.exit(main_check())
