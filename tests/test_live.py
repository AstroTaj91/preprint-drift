"""One live check against arXiv. Skipped by default; run with:
    python -m pytest -q -m network tests/test_live.py
It makes ~10 requests with the 3-second politeness delay, so it takes about half a minute."""

import json

import pytest

from preprint_drift.cli import main

pytestmark = pytest.mark.network


def test_live_2611_34924(tmp_path, capsys):
    out = tmp_path / "r.json"
    code = main(["2611.34924", "--watch", "Li_2,closed form", "--json", str(out), "--quiet",
                 "--cache-dir", str(tmp_path / "cache")])
    rep = json.loads(out.read_text())
    print("exit", code, "| routes", [v["route"] for v in rep["versions"]], "| watch", rep["watch_terms"])
    assert len(rep["versions"]) == 3
    v1_v2 = {f["code"] for f in rep["pairs"][0]["flags"]}
    assert v1_v2 & {"HEADLINE_TERM_DROPPED", "ABSTRACT_SENTENCE_REMOVED"}
    li = rep["watch_terms"]["Li_2"]
    assert li[0] > 0 and li[2] == 0
    assert rep["watch_terms"]["closed form"][0] > 0     # v3 count is reported, not asserted
    assert code == 1 and rep["headline_drift"] is True
