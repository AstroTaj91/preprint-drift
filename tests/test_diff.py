import dataclasses

from preprint_drift.diff import (GENERIC, HIGH, INFO, LOW, MEDIUM, STOP, compare, key_terms, version_flags,
                                 watch_count)
from preprint_drift.extract import VersionRecord, split_sentences


def by_code(flags):
    out = {}
    for f in flags:
        out.setdefault(f.code, []).append(f)
    return out


def rec(version=1, abstract="", **kw):
    base = dict(version=version, date="2026-01-01", size="1 KB", route="html", title="T", abstract=abstract,
                abstract_sentences=split_sentences(abstract), comments="", headings=[], equations=[],
                text="", acknowledgments="", ai_disclosure=[])
    base.update(kw)
    return VersionRecord(**base)


# ---- key terms ----------------------------------------------------------------
def test_generic_words_never_become_headline_terms():
    abstract = ("In this paper we propose a novel method and show new results. We study the model and "
                "present an approach based on $\\alpha$ and 3.5 TeV with graviton scattering.")
    terms = key_terms(abstract)
    words = {w for t in terms if t.kind == "phrase" for w in t.text.split()}
    assert words, "expected some content words"
    assert not (words & GENERIC), words & GENERIC
    assert {"graviton", "scattering"} <= words
    assert len(GENERIC) >= 250 and {"we", "paper", "show", "result", "propose", "method", "model", "new"} <= GENERIC
    assert STOP <= GENERIC


def test_key_terms_cover_math_numbers_and_phrases():
    terms = key_terms(r"We find a finite closed form $\operatorname{Li}_2$ amplitude at 3.5 TeV; $x$ is free.")
    kinds = {(t.kind, t.text) for t in terms}
    assert ("math", r"\operatorname{Li}_2") in kinds
    assert not any(t.kind == "math" and t.text == "x" for t in terms)   # bare symbols are skipped
    assert ("number", "3.5 TeV") in kinds
    assert ("phrase", "finite closed form") in kinds and ("phrase", "closed form") in kinds


# ---- the three-version synthetic paper ------------------------------------------
def test_pair_v1_v2_flags_and_severities(records3):
    flags = by_code(compare(records3[0], records3[1], ["Li_2", "closed form"]))
    assert flags["ABSTRACT_SENTENCE_REMOVED"][0].severity == HIGH
    assert "closed form" in flags["ABSTRACT_SENTENCE_REMOVED"][0].evidence[0]
    assert flags["ABSTRACT_SENTENCE_ADDED"][0].severity == LOW
    assert flags["ABSTRACT_SENTENCE_REWORDED"][0].severity == LOW
    assert len(flags["ABSTRACT_SENTENCE_REWORDED"][0].evidence) == 2
    assert flags["NUMBER_CHANGED"][0].severity == HIGH  # lead decision 7 Dec: a changed abstract number is a headline change (SPEC amended)
    assert flags["NUMBER_CHANGED"][0].detail["old_numbers"] == ["5"]
    assert flags["SECTION_REMOVED"][0].severity == MEDIUM
    assert flags["SECTION_REMOVED"][0].evidence == ["2 Closed-form amplitude"]   # renumbering is ignored
    assert [f.evidence for f in flags["SECTION_ADDED"]] == [["Acknowledgments"]]
    assert flags["EQUATIONS_REMOVED"][0].severity == MEDIUM
    assert flags["EQUATIONS_REMOVED"][0].detail["removed"] == 2
    assert flags["COMMENTS_CHANGED"][0].severity == INFO
    assert flags["COMMENTS_CHANGED"][0].evidence == ["13 pages, 3 figures; amplitude section rewritten"]
    assert flags["AI_DISCLOSURE_CHANGED"][0].severity == MEDIUM
    assert "gpt-6 astra" in flags["AI_DISCLOSURE_CHANGED"][0].detail["added"]
    assert "TITLE_CHANGED" not in flags


def test_headline_terms_dropped_with_counts_and_severity(records3):
    flags = compare(records3[0], records3[1])
    dropped = {f.detail["term"]: f for f in flags if f.code == "HEADLINE_TERM_DROPPED"}
    li = dropped[r"\operatorname{Li}_2"]
    assert li.severity == HIGH and li.detail["in_newer_full_text"] is False
    assert li.detail["count_old_full_text"] > 0 and li.detail["count_new_full_text"] == 0
    assert dropped["finite closed form"].severity == HIGH
    # "amplitude" left the abstract but is still in the body of v2 -> only medium
    assert dropped["amplitude"].severity == MEDIUM and dropped["amplitude"].detail["in_newer_full_text"] is True
    assert dropped["5 percent"].severity == HIGH
    assert "graviton" not in dropped and "12 kinematic" not in dropped   # still in the newer abstract
    assert "finite" not in dropped      # covered by the longer dropped phrase


def test_pair_v2_v3_only_title(records3):
    flags = compare(records3[1], records3[2], ["Li_2"])
    assert [(f.code, f.severity) for f in flags] == [("TITLE_CHANGED", MEDIUM)]


def test_first_to_latest(records3):
    flags = by_code(compare(records3[0], records3[2], ["Li_2"]))
    for code in ("TITLE_CHANGED", "ABSTRACT_SENTENCE_REMOVED", "HEADLINE_TERM_DROPPED", "SECTION_REMOVED",
                 "EQUATIONS_REMOVED", "NUMBER_CHANGED", "AI_DISCLOSURE_CHANGED"):
        assert code in flags, code
    assert flags["WATCH_TERM_CHANGED"][0].severity == HIGH
    assert (flags["TITLE_CHANGED"][0].from_version, flags["TITLE_CHANGED"][0].to_version) == (1, 3)


def test_watch_term_counts_and_severity(records3):
    counts = [watch_count(r, "Li_2") for r in records3]
    assert counts[0] > 0 and counts[1:] == [0, 0]
    f = [x for x in compare(records3[0], records3[1], ["Li_2"]) if x.code == "WATCH_TERM_CHANGED"][0]
    assert f.detail["counts"] == {"1": counts[0], "2": 0}
    # an increase (or a drop that does not reach zero) is only low
    up = compare(records3[1], records3[0], ["Li_2"])
    assert [x.severity for x in up if x.code == "WATCH_TERM_CHANGED"] == [LOW]
    assert not [x for x in compare(records3[1], records3[2], ["Li_2"]) if x.code == "WATCH_TERM_CHANGED"]


def test_ai_disclosure_present_once_and_fulltext_flag(records3):
    vf = version_flags(records3)
    assert [f.code for f in vf] == ["AI_DISCLOSURE_PRESENT"]
    assert vf[0].severity == INFO and vf[0].detail["versions"] == [2, 3]
    gone = dataclasses.replace(records3[2], route="abs-only", text="", headings=[], equations=[],
                               ai_disclosure=[])
    assert [f.code for f in version_flags([records3[0], gone])] == ["FULLTEXT_UNAVAILABLE"]


# ---- edge cases -------------------------------------------------------------------
def test_identical_records_have_no_flags(records3):
    assert compare(records3[1], records3[1], ["Li_2"]) == []


def test_equation_removal_threshold_low_when_small():
    eqs = [f"e_{i}=1" for i in range(20)]
    old, new = rec(1, equations=eqs), rec(2, equations=eqs[1:])
    f = [x for x in compare(old, new) if x.code == "EQUATIONS_REMOVED"][0]
    assert f.severity == LOW          # 1 of 20 is under 3 and under 10%
    big = rec(2, equations=eqs[3:])
    assert [x.severity for x in compare(old, big) if x.code == "EQUATIONS_REMOVED"] == [MEDIUM]


def test_cross_route_comparison_skips_sections_and_equations():
    old = rec(1, route="html", headings=["1 Intro"], equations=["a=b"])
    new = rec(2, route="pdf", headings=[], equations=[])
    codes = {f.code for f in compare(old, new)}
    assert not codes & {"SECTION_REMOVED", "EQUATIONS_REMOVED", "SECTION_ADDED"}


def test_term_severity_is_medium_when_newer_fulltext_unknown():
    old = rec(1, "We measure the zeta gap.", text="zeta gap")
    new = rec(2, "We measure something.", route="abs-only")
    f = [x for x in compare(old, new) if x.code == "HEADLINE_TERM_DROPPED" and x.detail["term"] == "zeta gap"][0]
    assert f.severity == MEDIUM and f.detail["in_newer_full_text"] is None


def test_title_compare_ignores_case_and_spacing():
    assert compare(rec(1, title="A  Title"), rec(2, title="a title")) == []
