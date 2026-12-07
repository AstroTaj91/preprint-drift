"""Round-2 (final) audit of preprint-drift v0.3.0 fix round 1 (commit 2829328). Invented text only, no network.

Only HIGH defects get a failing test here; medium and low items are in the audit report. Both defects below make
a changed result score exactly 0 ("No change"), the one outcome a reader cannot second-guess.
"""

import pytest

from preprint_drift import score as sc
from preprint_drift.clean import clean

T = "An invented title"
CTX = "We study an invented system. "
END = " The method is simple. It is also fast."


@pytest.mark.parametrize("old,new", [
    ("The drug lowers risk (HR 0.72, 95% C.I. 0.60 to 0.85) in adults.",
     "The drug lowers risk (HR 0.91, 95% C.I. 0.80 to 1.04) in adults."),
    ("Growth is inhibited (S. aureus, 60% reduction) at low dose.",
     "Growth is inhibited (S. aureus, 15% reduction) at low dose."),
    ("The yield improves (Fig. 2, from 40% to 55%) with heating.",
     "The yield improves (Fig. 2, from 40% to 43%) with heating."),
])
def test_result_in_brackets_with_an_abbreviation_is_not_deleted_as_a_citation(old, new):
    """HIGH (regression introduced by fix round 1). The new bibliographic-parenthetical rule removes any bracket
    that holds a digit and a capitalised abbreviation with a period (C.I., Fig., Eq., S. aureus), so results
    reported in brackets vanish before comparison and a changed hazard ratio or percentage scores exactly 0.
    On the 200 development papers the rule fires on 2 papers, both true citations; brackets like these are
    routine in clinical and biology abstracts."""
    assert clean(old) != clean(new)
    r = sc.score(T, CTX + old + END, T, CTX + new + END)
    assert r["drift_score"] > 0 and r["headline_drift"]


@pytest.mark.parametrize("old,new", [
    ("When a<b we need 12 steps, while for c>d none.", "When a<b we need 40 steps, while for c>d none."),
    ("For $q<p$ the error is 3% and for $r>s$ it vanishes.", "For $q<p$ the error is 9% and for $r>s$ it vanishes."),
])
def test_inequality_with_a_one_letter_variable_is_not_an_html_tag(old, new):
    """HIGH (round-1 fix incomplete). The tag rule now uses a list of tag names, but a, b, i, p and u are on it,
    so '<b ... >' and '<p ... >' written as math still delete everything up to the next '>' and the changed
    number in between scores exactly 0. Real tags never start with a space-free variable inside an inequality;
    require a closing partner or strip tags before unescaping, not after."""
    assert clean(old) != clean(new)
    r = sc.score(T, CTX + old + END, T, CTX + new + END)
    assert r["drift_score"] > 0 and r["headline_drift"]
