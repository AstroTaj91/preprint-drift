"""v0.3 multi-resolution score: cleaner, claim atoms, features, verdict, determinism, --abstract-only.

All text here is invented for the tests (never real arXiv text)."""

import json
from pathlib import Path

import jsonschema
import pytest

from preprint_drift import score as sc
from preprint_drift.atoms import atom_diff, sentence_atoms
from preprint_drift.clean import clean, clean_sentences

SCHEMA = json.loads((Path(__file__).parent.parent / "schema" / "report.schema.json").read_text())
T = "A toy title"


def atoms(text):
    return [(a.family, a.key) for s in clean_sentences(text) for a in sentence_atoms(s)]


def diff(old, new):
    a = [x for s in clean_sentences(old) for x in sentence_atoms(s)]
    b = [x for s in clean_sentences(new) for x in sentence_atoms(s)]
    return atom_diff(a, b, clean(old), clean(new))


def feats(old, new, old_title=T, new_title=T):
    return sc.compute(old_title, old, new_title, new)["features"]


# ----------------------------------------------------------------------------------------------- cleaner
@pytest.mark.parametrize("a,b", [
    (r"a condition we call \emph{toy pure}.", "a condition we call toy pure."),
    (r"exchange ($J_H$) and the $Q$-term", "exchange (J_H) and the Q-term"),
    (r"spin-$\frac{1}{2}$ chains", "spin-1/2 chains"),
    (r"over the last $\simeq3$~Gyr", r"over the last $\simeq 3$ Gyr"),
    ("see this http URL for code", "see for code"),
    ("as in arXiv:2501.01234v2 and doi:10.1000/xyz.12", "as in and"),
    ("write to toy@example.org today", "write to today"),
    (r"Schr\"odinger operators", "Schrödinger operators"),
    ("a “quoted” term – here", 'a "quoted" term - here'),
    ("1,200 toy stars", "1200 toy stars"),
    ("5 percent accuracy", "5% accuracy"),
    (r"as shown in \cite{Toy2020} the", "as shown in the"),
    (r"the {\it toy} model", "the toy model"),
    (r"the \toymacro model", "the model"),
    ("we analyse the colour", "we analyze the color"),
    ("<p>toy <b>text</b></p>", "toy text"),
])
def test_cleaner_unifies_markup(a, b):
    assert clean(a) == clean(b)


def test_cleaner_keeps_greek_relations_and_numbers():
    assert "alpha" in clean(r"$\alpha$ decay") and "<=" in clean(r"$n\le 2$")
    assert clean(r"$5.8\%$ error") == "5.8% error"
    assert clean("A Toy Model") == "a toy model"


def test_markup_only_change_scores_zero():
    old = r"We find a \emph{toy} gap of $3$ units in the $\Lambda$ phase."
    new = "We find a toy gap of 3 units in the $\\Lambda$ phase."
    v = sc.score(T, old, T, new)
    assert v["drift_score"] == 0 and v["headline_drift"] is False


# ----------------------------------------------------------------------------------------- claim atoms
def test_number_changed_digit_and_word():
    assert diff("We find a toy gap of 4.2 units.", "We find a toy gap of 4.3 units.")["number_lost"]
    assert diff("It is tested on two toy examples.", "It is tested on a toy example.")["number_lost"]
    assert diff("We find 5% toy error.", "We find 5 percent toy error.")["n_changes"] == 0


def test_numbers_that_are_not_results():
    assert ("number", "2021") not in atoms("As shown by Toy (2021), the gap closes.")
    assert not [a for a in atoms("We compute N^2LO terms and H_2 lines.") if a[0] == "number"]
    assert ("number", "3d") in atoms("We solve the model in 3D.")      # fix round: 3D -> 2D is a real change
    assert not [a for a in atoms("One can show that one obtains the toy bound.") if a[0] == "number"]
    assert ("number", "1") in atoms("We give one toy example.")


def test_number_only_added_is_detail():
    d = diff("We study toy collisions at the collider energy.", "We study toy collisions at 7.5 units.")
    assert not d["number_lost"] and d["n_changes"] == 0


@pytest.mark.parametrize("old,new,family", [
    ("The toy bound holds for all graphs.", "The toy bound holds for graphs.", "quantifier"),
    ("The toy bound holds.", "The toy bound may hold.", "hedge"),
    ("The toy flow does not converge.", "The toy flow does converge.", "negation"),
    ("The toy code is faster.", "The toy code is fast.", "comparative"),
    ("The toy code runs longer than the old code.", "The toy code runs as long as the old code.", "comparative"),
    ("We prove the toy bound.", "We suggest the toy bound.", "modal"),
    ("The toy bound holds for every planar graph.", "The toy bound holds for every graph.", "scope"),
    ("The toy gas obeys the law.", "The toy gas obeys the law in the dilute limit.", "scope"),
    ("The toy bound holds for graphs.", "The toy bound holds only for graphs.", "scope"),
    ("We bound toy graphs.", "We bound toy graphs that admit a cover.", "scope"),
])
def test_each_atom_family_detects_its_change(old, new, family):
    d = diff(old, new)
    assert d["n_changes"] >= 1
    assert family in {f for f, _, _ in d["removed"] + d["added"]}


@pytest.mark.parametrize("old,new", [
    ("We prove the toy bound.", "We show the toy bound."),                    # both strong claim verbs
    ("We show X. We show Y in toy cases.", "We show X and Y in toy cases."),  # modal presence, not count
    ("We measure the toy mass with a new calorimeter.", "Using a new calorimeter we measure the toy mass."),
    ("Toy cells which divide fast are rare.", "Toy cells that divide fast are rare."),
    ("The toy method outperforms the old one.", "The toy method outperformed the old one."),
    ("The paper is no. 5 in the toy series.", "The paper is number 5 in the toy series."),
    ("Not only toy graphs but also toy trees are covered.", "Not only toy graphs but also toy trees are covered here."),
])
def test_rewordings_are_not_atom_changes(old, new):
    assert diff(old, new)["n_changes"] == 0


# -------------------------------------------------------------------------------- resolutions R1 - R5
def test_identical_abstracts_give_zero_features_and_score():
    a = "We prove a toy bound for every planar graph. The constant is 3."
    f = feats(a, a)
    assert all(v == 0 for v in f.values())
    v = sc.score(T, a, T, a)
    assert v["drift_score"] == 0 and v["headline_drift"] is False and v["top_contributors"] == []
    assert v["summary"].startswith("No change")


def test_r1_r2_character_and_word_changes():
    f = feats("We study toy foams and toy gels.", "We study toy foams.")
    assert f["abstract_changed"] == 1 and 0 < f["char_change"] < 1
    assert f["word_removed"] > 0 and f["word_added"] == 0 and f["word_change"] > 0


def test_r3_sentences_removed_lost_added_and_claims():
    old = "We study toy foams. We prove that toy foams never collapse. Gels are soft."
    new = "We study toy foams. Gels are soft. We also list toy data sets."
    f = feats(old, new)
    assert f["sent_removed"] == 1 and f["sent_lost"] == 1 and f["sent_added"] == 1 and f["claim_changed"] == 1
    # a merged sentence is unmatched but its content is still there: removed, not lost
    f = feats("We study toy foams. They are dry.", "We study toy foams, which are dry.")
    assert f["sent_lost"] == 0


def test_r5_title():
    f = feats("Same toy text.", "Same toy text.", "Toy foams in two dimensions", "Toy foams")
    assert f["title_changed"] == 1 and f["title_dropped"] == 2 and f["abstract_changed"] == 0
    f = feats("Same toy text.", "Same toy text.", "Toy Foams", "toy foams")
    assert f["title_changed"] == 0


# --------------------------------------------------------------------------------------- the verdict
def test_model_file_is_small_and_known():
    m = sc.load_model()
    assert 1 <= len(m["features"]) <= 10 and set(m["features"]) <= set(sc.FEATURES)
    assert len(m["coef"]) == len(m["mean"]) == len(m["std"]) == len(m["features"])
    assert 0 < m["threshold"] < 1


def test_one_word_narrowings_raise_the_score():
    base = "We prove a toy bound for every graph. The toy constant is 4.2."
    same = sc.score(T, base, T, base + " ")["drift_score"]
    for new in ("We prove a toy bound for every planar graph. The toy constant is 4.2.",
                "We prove a toy bound for every graph. The toy constant is 4.3."):
        v = sc.score(T, base, T, new)
        assert v["drift_score"] > same and v["headline_drift"] is True
        assert v["top_contributors"] and v["summary"].startswith("What changed:")


def test_score_explains_itself():
    v = sc.score(T, "We find a toy gap of 4.2 units.", T, "We find a toy gap of 4.3 units.")
    assert "'4.2' became '4.3'" in v["summary"]
    top = [c for c in v["top_contributors"] if c["feature"] == "atoms_lost"][0]   # fix round: atoms split
    assert any("4.2" in e for e in top["evidence"]) and top["resolution"] == "R4"


def test_determinism():
    old = "We prove a toy bound for all graphs. The constant is 2. Trees are easy."
    new = "We suggest a toy bound for planar graphs. Trees are easy, and forests too."
    first = sc.score(T, old, T, new)
    sc.compute.cache_clear()
    assert sc.score(T, old, T, new) == first


def test_invented_paraphrases_and_removals():
    """Invented pure rewordings rarely give drift; invented claim removals almost always do. (These pairs were
    also used to break a tie in model selection, see dev/dev_results_v03.md.)"""
    import test_audit
    import test_paraphrase
    para = list(test_paraphrase.PARAPHRASES) + list(test_audit.PARAPHRASES)
    flagged = sum(sc.score(T, o, T, n)["headline_drift"] for o, n in para)
    assert flagged <= 0.20 * len(para), flagged
    caught = sum(sc.score(T, o, T, n)["headline_drift"] for o, n in test_paraphrase.REMOVALS)
    assert caught >= 9


# ------------------------------------------------------------------------------------- abstract-only
def test_abstract_only_equals_full_mode(run_cli, web3, tmp_path):
    code_full, out_full, _ = run_cli(["2601.00001", "--json", "-", "--quiet"], web3, cache=tmp_path / "a")
    n_calls = len(web3.calls)
    code_abs, out_abs, _ = run_cli(["2601.00001", "--json", "-", "--quiet", "--abstract-only"], web3,
                                   cache=tmp_path / "b")
    new_calls = web3.calls[n_calls:]
    assert not any("/html/" in u or "/pdf/" in u for u in new_calls)       # abs pages only
    full, abs_only = json.loads(out_full), json.loads(out_abs)
    jsonschema.Draft202012Validator(SCHEMA).validate(abs_only)
    for k in ("drift_score", "headline_drift", "threshold", "what_changed", "top_contributors", "score_features"):
        assert full[k] == abs_only[k], k
    assert code_full == code_abs and abs_only["abstract_only"] is True and full["abstract_only"] is False
    assert not any(f["code"] == "FULLTEXT_UNAVAILABLE" for f in abs_only["first_to_latest"]["flags"])


def test_abstract_only_offline_needs_only_abs_pages(run_cli, web3, tmp_path):
    cache = tmp_path / "c"
    run_cli(["2601.00001", "--json", "-", "--quiet", "--abstract-only"], web3, cache=cache)
    code, out, err = run_cli(["2601.00001", "--json", "-", "--quiet", "--abstract-only", "--offline"], web3,
                             cache=cache)
    assert code in (0, 1) and json.loads(out)["abstract_only"] is True


# ---------------------------------------------------------------------------- fix round 1 (after the audit)
def test_atoms_split_lost_inserted_detail():
    base = "We prove a toy bound for graphs. The toy constant is 4.2."
    f = feats(base, "We prove a toy bound for graphs. The toy constant is 4.3.")
    assert f["atoms_lost"] == 1 and f["atoms_inserted"] == 1 and f["atoms_detail"] == 0
    f = feats(base, "We prove a toy bound for graphs that are planar. The toy constant is 4.2.")
    assert f["atoms_lost"] == 0 and f["atoms_inserted"] >= 1 and f["atoms_detail"] == 0
    f = feats(base, base + " The toy code runs with a small cache on all machines.")
    assert f["atoms_lost"] == 0 and f["atoms_inserted"] == 0 and f["atoms_detail"] >= 1


def test_swapped_numbers_and_moved_negation_in_a_lightly_edited_sentence():
    assert feats("The toy stay fell from 9 to 7 days here.", "The toy stay fell from 7 to 9 days here.")["atoms_lost"] == 1
    assert feats("The toy A is large and the toy B is not.", "The toy A is not large and the toy B is.")["atoms_lost"] == 1


def test_title_only_change_scores_zero():
    v = sc.score("Toy foams in two dimensions", "Same toy text here.", "Toy foams", "Same toy text here.")
    assert v["drift_score"] == 0 and v["headline_drift"] is False and "only the title changed" in v["summary"]


def test_verdict_matches_the_displayed_numbers():
    for old, new in [("We find a toy gap of 4.2 units.", "We find a toy gap of 4.3 units."),
                     ("We find a toy gap.", "We find a toy gap here."),
                     ("Toy foams are dry. They age.", "Toy foams are dry.")]:
        v = sc.score(T, old, T, new)
        assert v["headline_drift"] == (v["drift_score"] >= v["threshold"])
        assert v["drift_score"] == round(v["drift_score"], 4) and v["threshold"] == round(v["threshold"], 4)


def test_cleaner_keeps_math_inequalities_and_removes_citations():
    assert "gain is 5" in clean("For $n<m$ the gain is 5 dB and for $k>j$ it vanishes.")
    assert clean("as in earlier work (2501.01234).") == clean("as in earlier work (J. Toy Phys. 12, 345).")
    assert clean("as in earlier work (Toy et al. 2020).") == clean("as in earlier work.")


def test_numbers_glued_exponents_and_counts():
    assert diff("A 10x toy speedup.", "A 3x toy speedup.")["number_lost"]
    assert diff("A toy rate of 2 x 10^5 per second.", "A toy rate of 2 x 10^3 per second.")["number_lost"]
    assert diff("A toy cohort of 2,000 patients.", "A toy cohort of 1,900 patients.")["number_lost"]
    assert not [a for a in atoms("Toy data from 1998 to 2019 (Toy 2020).") if a[0] == "number"]
    assert diff("We enrolled fifty toy patients.", "We enrolled thirty toy patients.")["number_lost"]


def test_direction_family():
    assert diff("The toy rate increases by 3%.", "The toy rate decreases by 3%.")["n_changes"] >= 1
    assert diff("The toy rate increases by 3%.", "The toy rate rises by 3%.")["n_changes"] == 0
