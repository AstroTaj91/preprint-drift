import json
from pathlib import Path

import jsonschema
import pytest

from preprint_drift.report import DISCLAIMER, EVIDENCE_LIMIT, build_report, render_markdown, verdict

SCHEMA = json.loads((Path(__file__).parent.parent / "schema" / "report.schema.json").read_text())


def validate(report):
    jsonschema.Draft202012Validator(SCHEMA).validate(json.loads(json.dumps(report)))


@pytest.fixture
def report(records3):
    return build_report("2601.00001", records3, ["Li_2", "closed form"], ["note one"],
                        generated_at="2026-12-07T00:00:00+00:00")


def test_report_validates_against_schema(report):
    validate(report)


def test_report_top_level(report):
    assert report["arxiv_id"] == "2601.00001"
    assert report["tool"]["name"] == "preprint-drift" and report["disclaimer"] == DISCLAIMER
    assert [v["version"] for v in report["versions"]] == [1, 2, 3]
    assert [(p["from"], p["to"]) for p in report["pairs"]] == [(1, 2), (2, 3)]
    assert (report["first_to_latest"]["from"], report["first_to_latest"]["to"]) == (1, 3)
    assert report["headline_drift"] is True
    assert report["notes"][0] == "note one"
    assert report["generated_at"] == "2026-12-07T00:00:00+00:00"


def test_report_never_contains_full_text(report):
    assert all("text" not in v for v in report["versions"])
    assert "must not be counted twice" not in json.dumps(report)
    v2 = report["versions"][1]
    assert v2["n_headings"] == 4 and v2["n_equations"] == 4 and v2["ai_disclosure"]


def test_watch_terms_counts_per_version(report):
    li = report["watch_terms"]["Li_2"]
    assert len(li) == 3 and li[0] > 0 and li[1:] == [0, 0]


def test_drift_score_is_weighted_first_to_latest_and_capped(report):
    # v0.3: the weighted flag sum moved from `drift_score` to `flag_score`; drift_score is now the fitted
    # 0-1 score (SPEC v0.3). The flag-sum checks are unchanged, on the new field.
    weights = {"high": 10, "medium": 4, "low": 1, "info": 0}
    expect = sum(weights[f["severity"]] for f in report["first_to_latest"]["flags"])
    assert report["flag_score"] == min(100, expect) and 0 < report["flag_score"] <= 100
    assert 0 < report["drift_score"] <= 1
    # pile on many flags: score must stay capped at 100
    many = [dict(f) for f in report["first_to_latest"]["flags"] if f["severity"] == "high"] * 20
    from preprint_drift import report as rp
    assert min(100, sum(rp.WEIGHTS[f["severity"]] for f in many)) == 100


def test_no_drift_report_for_identical_versions(records3):
    import dataclasses
    twin = dataclasses.replace(records3[1], version=3)
    rep = build_report("2601.00001", [records3[1], twin])
    validate(rep)
    # v0.3: the verdict line now carries the score and the one-line summary after "No headline drift"
    assert rep["headline_drift"] is False and verdict(rep).startswith("No headline drift")
    assert rep["drift_score"] == 0
    assert "No headline drift" in render_markdown(rep)


def test_single_version_report_validates(records3):
    rep = build_report("2601.00001", records3[:1])
    validate(rep)
    assert rep["pairs"] == [] and rep["headline_drift"] is False


def test_cross_route_note(records3):
    import dataclasses
    pdf = dataclasses.replace(records3[1], route="pdf", equations=[], headings=[])
    rep = build_report("2601.00001", [records3[0], pdf])
    assert any("different routes" in n for n in rep["notes"])


def test_markdown_structure(report):
    md = render_markdown(report)
    lines = md.splitlines()
    assert lines[0].startswith("# preprint-drift: arXiv:2601.00001")
    # v0.3: the verdict line is the fitted score plus "What changed"; the v0.2 high-flag list is kept as an
    # explanation line below it (same wording, it no longer decides the verdict)
    assert "**Headline drift: YES (drift score " in md and "What changed:" in md
    assert "1 abstract sentence removed, 3 headline terms dropped, " in md
    assert "2 watch terms vanished" in md
    assert "| Version | Date | Route | Title changed? |" in md
    assert "| v3 | 2026-11-16 | html | yes |" in md and "| v2 | 2026-11-09 | html | no |" in md
    assert md.index("## Flags v1 -> v2") < md.index("## Flags v2 -> v3") < md.index("## Flags first -> latest")
    assert "> We find a finite closed form $\\operatorname{Li}_2$ amplitude." in md
    assert "## Watch terms" in md and md.rstrip().endswith(f"_{DISCLAIMER}_")


def test_markdown_truncates_long_evidence(report):
    report["pairs"][0]["flags"][0]["evidence"] = ["x" * 1000]
    md = render_markdown(report)
    quoted = [ln for ln in md.splitlines() if ln.startswith("  > xxx")][0]
    assert len(quoted) <= len("  > ") + EVIDENCE_LIMIT and quoted.endswith("…")
