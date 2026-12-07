"""Round-2 audit of preprint-drift v0.2.0 fix round 1 (commit d8d754e). Invented text only, no network.

Only HIGH-severity new defects get a failing test here; medium/low items are in the audit report.
"""

import pytest

# Lead (7 Dec 2026): known v0.2.0 limitations after the second and final audit round. Kept as strict xfail so CI stays
# green and the tests turn into errors if a later version fixes them. Taj chose to freeze v0.2.0 with these open.
KNOWN = pytest.mark.xfail(strict=True, reason="known v0.2.0 limitation (audit round 2)")

from preprint_drift.extract import VersionRecord, split_sentences
from preprint_drift.report import build_report

CTX = "We study a toy model of the process. "


def high_codes(old, new):
    recs = [VersionRecord(version=v, date=f"2026-01-0{v}", size="1kb", route="abs-only", title="T", abstract=a,
                          abstract_sentences=split_sentences(a)) for v, a in ((1, CTX + old), (2, CTX + new))]
    flags = build_report("2601.00001", recs, generated_at="2026-01-01T00:00:00+00:00")["first_to_latest"]["flags"]
    return sorted({f["code"] for f in flags if f["severity"] == "high"})


@pytest.mark.parametrize("old,new", [
    ("We prove that the bound holds for the graphs in this class.",
     "We prove that the bound holds for the planar graphs in this class."),
    ("We show that the solution is unique in the regime of interest.",
     "We show that the solution is unique in the weakly coupled regime of interest."),
    ("We find that the treatment helps the patients in our cohort.",
     "We find that the treatment helps the diabetic patients in our cohort."),
])
@KNOWN
def test_narrowing_inside_definite_noun_phrase_is_still_high(old, new):
    """HIGH (recall regression introduced by fix c). A modifier after the/this/these/its/our is now always
    MEDIUM, so 'the graphs' -> 'the planar graphs' in a claim sentence no longer gives headline drift. It was
    HIGH at 9903959. The fix separates 'the classical X' from 'the planar X' by the article alone."""
    assert "ABSTRACT_SCOPE_NARROWED" in high_codes(old, new)


def test_definite_fix_still_quiet_for_round1_case():
    """Passes: the round-1 false alarm stays fixed (guards against undoing fix c wholesale)."""
    assert high_codes("We prove an analogue of the Sobolev inequality.",
                      "We prove an analogue of the classical Sobolev inequality.") == []
