"""Second-round independent audit (offline, synthetic inputs only; no real arXiv text).

Each failing test is a proven defect. Tests marked "passes" document behaviour that was checked and holds.
Body convention (same as test_paraphrase.py): the newer full text is the newer abstract plus generic filler,
unless a test says otherwise.
"""

import json

from conftest import AX, EX, FakeClock, FakeWeb, abs_page, fx, make_pdf
from preprint_drift import fetch
from preprint_drift.cli import main
from preprint_drift.diff import HIGH, compare
from preprint_drift.extract import VersionRecord, build_record, split_sentences
from preprint_drift.fetch import Fetcher, VersionInfo
from preprint_drift.ids import parse_id

FILLER = " Section 1 introduces the setting. Section 2 gives the method. Section 3 lists the tables."


def rec(v, abstract, text=None, route="html"):
    return VersionRecord(version=v, date="2026-01-01", size="1 KB", route=route, title="T",
                         abstract=abstract, abstract_sentences=split_sentences(abstract),
                         text=(abstract + FILLER) if text is None else text)


def high(flags):
    return [(f.code, f.evidence[:1]) for f in flags if f.severity == HIGH]


def drift(old, new, **kw):
    return bool(high(compare(old, new, **kw)))


# =====================================================================================
# (1) Over-correction: real claim changes that are now missed
# =====================================================================================
# A claim sentence removed from the abstract. It shares its subject phrase with the kept sentences (normal in
# real abstracts), so its best SequenceMatcher partner is a DIFFERENT kept sentence and it is called
# "reworded". The distinctive term survives in the newer body only in the acknowledgments.
REMOVED_OLD = ("We compute the one-loop toy graviton pair amplitude. We find that the one-loop toy graviton pair "
               "amplitude takes a closed form in terms of dilogarithms. The one-loop toy graviton pair amplitude "
               "is infrared finite.")
REMOVED_NEW = ("We compute the one-loop toy graviton pair amplitude. The one-loop toy graviton pair amplitude is "
               "infrared finite.")
ACK_ONLY_BODY = (REMOVED_NEW + FILLER + " Acknowledgments. We thank A. Person for discussions on closed form "
                 "dilogarithms.")


def test_removed_claim_sharing_subject_with_kept_sentence_is_not_called_reworded():
    # Integrity: the report says the sentence was "reworded" and quotes, as its new wording, a sentence that
    # is already the exact counterpart of another old sentence. Matching is not one-to-one.
    flags = compare(rec(1, REMOVED_OLD), rec(2, REMOVED_NEW))
    reworded = [f for f in flags if f.code == "ABSTRACT_SENTENCE_REWORDED"]
    assert reworded == [], [f.evidence for f in reworded]


def test_removed_claim_is_drift_when_term_survives_only_in_acknowledgments():
    # The claim is gone from the abstract and from the body proper; only a thank-you line mentions the words.
    assert drift(rec(1, REMOVED_OLD), rec(2, REMOVED_NEW, ACK_ONLY_BODY)), compare(
        rec(1, REMOVED_OLD), rec(2, REMOVED_NEW, ACK_ONLY_BODY))


def test_removed_claim_is_drift_when_term_survives_only_in_references():
    body = REMOVED_NEW + FILLER + (" References. [1] B. Author, Closed form dilogarithms in toy graviton "
                                   "amplitudes, Toy J. 1 2026.")
    assert drift(rec(1, REMOVED_OLD), rec(2, REMOVED_NEW, body))


def test_removed_claim_with_body_gone_is_drift():   # passes: control for the two tests above
    assert drift(rec(1, REMOVED_OLD), rec(2, REMOVED_NEW))


def test_number_change_41_to_38_in_identical_sentence_is_drift():   # passes
    old = rec(1, "We study toy perovskite cells. The toy cell efficiency is 41.0 percent at room temperature.")
    new = rec(2, "We study toy perovskite cells. The toy cell efficiency is 38.2 percent at room temperature.")
    assert drift(old, new)


def test_number_change_is_drift_even_if_old_value_appears_elsewhere_in_body():
    # The headline number changed (NUMBER_CHANGED is only medium); the old value 41.0 percent is still in a
    # comparison table of the newer body, so the term check calls it medium too. No headline drift.
    a_old = "We study toy perovskite cells. The toy cell efficiency is 41.0 percent at room temperature."
    a_new = "We study toy perovskite cells. The toy cell efficiency is 38.2 percent at room temperature."
    body = a_new + FILLER + " Table 2 lists a toy reference cell at 41.0 percent."
    assert drift(rec(1, a_old), rec(2, a_new, body))


def test_number_change_inside_inline_math_is_flagged():
    # Numbers inside $...$ are excluded from NUMBER_CHANGED, and math terms are matched by SUBSTRING, so
    # "\sigma_8=0.8" is "found" inside "\sigma_8=0.86". No flag of any kind is raised.
    old = rec(1, r"We fit toy lensing data. We find $\sigma_8 = 0.8$ from the toy data.")
    new = rec(2, r"We fit toy lensing data. We find $\sigma_8 = 0.86$ from the toy data.")
    flags = compare(old, new)
    assert any(f.code in ("NUMBER_CHANGED", "HEADLINE_TERM_DROPPED") for f in flags), flags


def test_uncertainty_growth_inside_math_is_flagged():
    old = rec(1, r"We measure toy expansion. We obtain $H_0 = 67 \pm 1$ from toy masers.")
    new = rec(2, r"We measure toy expansion. We obtain $H_0 = 67 \pm 10$ from toy masers.")
    assert any(f.code in ("NUMBER_CHANGED", "HEADLINE_TERM_DROPPED") for f in compare(old, new))


def test_negation_flip_we_find_to_we_do_not_find_is_drift():
    old = rec(1, "We search toy pulsar data. We find evidence for a toy gravitational wave background.")
    new = rec(2, "We search toy pulsar data. We do not find evidence for a toy gravitational wave background.")
    assert drift(old, new), compare(old, new)


def test_negation_flip_no_evidence_to_evidence_is_drift():
    # Only flag raised today: none at all (ratio > 0.95, "no" is a stop word).
    old = rec(1, "We search toy pulsar data. We find no evidence for a toy gravitational wave background.")
    new = rec(2, "We search toy pulsar data. We find evidence for a toy gravitational wave background.")
    assert drift(old, new), compare(old, new)


# =====================================================================================
# (2) Remaining false-alarm paths from rewording / formatting
# =====================================================================================
def test_trailing_zero_is_not_a_changed_number():
    old = rec(1, "We detect a toy transit. The toy planet radius is 1.4 Earth radii.")
    new = rec(2, "We detect a toy transit. The toy planet radius is 1.40 Earth radii.")
    assert high(compare(old, new)) == []


def test_en_dash_used_as_minus_is_not_a_sign_change():
    # norm_text keeps U+2212 and '-' before a number, but turns an en dash (common minus in pasted text) into
    # a space, so -0.5 "vanishes".
    old = rec(1, "We fit toy radio spectra. The toy spectral index is -0.5 in the core.")
    new = rec(2, "We fit toy radio spectra. The toy spectral index is –0.5 in the core.")
    assert high(compare(old, new)) == []


def test_per_cent_to_percent_sign_is_not_drift():
    # MNRAS-style "per cent" -> "%" on transfer to another journal: 'cent' becomes a dropped headline term.
    old = rec(1, "We measure toy binaries. The toy binary fraction is 5 per cent.")
    new = rec(2, "We measure toy binaries. The toy binary fraction is 5%.")
    assert high(compare(old, new)) == []


def test_uk_to_us_spelling_is_not_drift():
    old = rec(1, "We map toy colour gradients in toy galaxies.")
    new = rec(2, "We map toy color gradients in toy galaxies.")
    assert high(compare(old, new)) == []


# =====================================================================================
# (3) Bugs in the fixes: cache marker, rate stamp, exit codes
# =====================================================================================
HIST2 = [(1, "Mon, 2 Nov 2026 12:00:00 UTC", "1 KB"), (2, "Mon, 9 Nov 2026 12:00:00 UTC", "1 KB")]


def test_truncated_pdf_is_not_cached_as_final(tmp_path):
    # A body starting with %PDF but cut off (dropped connection) is cached as full.pdf. It fails to parse, the
    # record degrades to abs-only, and every later run (online too) reuses the broken file: no retry.
    aid, info = parse_id("2601.00012"), VersionInfo(1, "2026-11-02", "1 KB")
    page = (200, abs_page("2601.00012", 1, "T", "Abstract one.", HIST2))
    cut = FakeWeb({f"{EX}/abs/2601.00012v1": page, f"{AX}/pdf/2601.00012v1": (200, b"%PDF-1.4\n1 0 obj\n<<")})
    assert build_record(Fetcher(cache_dir=tmp_path, http_get=cut, sleep=lambda s: None)
                        .get_version(aid, info)).route == "abs-only"
    good = FakeWeb({f"{EX}/abs/2601.00012v1": page,
                    f"{AX}/pdf/2601.00012v1": (200, make_pdf(["1 Introduction", "hello"]))})
    again = build_record(Fetcher(cache_dir=tmp_path, http_get=good, sleep=lambda s: None).get_version(aid, info))
    assert again.route == "pdf", "a truncated PDF was cached as final; the version is abs-only forever"


def _web3():
    r = {f"{EX}/abs/2601.00001": (200, fx("abs_v3.html"))}
    for n in (1, 2, 3):
        r[f"{EX}/abs/2601.00001v{n}"] = (200, fx(f"abs_v{n}.html"))
        r[f"{AX}/html/2601.00001v{n}"] = (200, fx(f"html_v{n}.html"))
    return FakeWeb(r)


def test_rate_limit_holds_across_runs_with_different_cache_dirs(tmp_path):
    # The cross-run stamp lives in the cache dir, so two successive runs with different --cache-dir (or one
    # with --cache-dir and one with --no-cache) fire back to back.
    clock, times, web = FakeClock(), [], _web3()

    def spy(url, headers, timeout):
        times.append(clock.now())
        return web(url, headers, timeout)

    for cache in ("A", "B"):
        main(["2601.00001", "--cache-dir", str(tmp_path / cache), "--quiet", "--json", str(tmp_path / "r.json")],
             http_get=spy, sleep=clock.sleep, clock=clock.now)
    gaps = [b - a for a, b in zip(times, times[1:])]
    assert min(gaps) >= fetch.MIN_INTERVAL, f"smallest gap {min(gaps)} s"


def test_unexpected_internal_error_exits_2_not_1(web3, tmp_path, monkeypatch):
    # Any exception other than ValueError/FetchError/OSError escapes main(); as a process that is exit 1,
    # which AGENTS.md and the E1 run read as "headline drift found".
    import preprint_drift.cli as cli

    def boom(raw):
        raise KeyError("unexpected page layout")
    monkeypatch.setattr(cli, "build_record", boom)
    try:
        code = main(["2601.00001", "--no-cache", "--quiet", "--json", str(tmp_path / "r.json")],
                    http_get=web3, sleep=lambda s: None)
    except Exception as exc:   # noqa: BLE001
        code = f"uncaught {type(exc).__name__} (process exit 1 = 'drift')"
    assert code == 2


# =====================================================================================
# (4) Integrity: the report must not state things that are untrue
# =====================================================================================
def test_note_does_not_say_mirror_listed_zero_when_it_did_not_answer():
    pg = lambda n: (200, abs_page("2601.00011", n, "T", "We study toy pairs.", HIST2))
    web = FakeWeb({f"{EX}/abs/2601.00011": (503, b""), f"{AX}/abs/2601.00011": pg(2)})
    f = Fetcher(use_cache=False, http_get=web, sleep=lambda s: None)
    f.list_versions(parse_id("2601.00011"))
    assert not any("listed 0 version" in e for e in f.events), f.events


def test_watch_term_severity_capped_when_both_versions_abs_only():
    # AGENTS.md: "abs-only means the full text was unreadable ... severities that depend on full-text counts
    # are capped at medium". WATCH_TERM_CHANGED treats abs-only -> abs-only as "same route" and says high.
    old = rec(1, "We study toy pairs. We find a Li_2 amplitude.", text="", route="abs-only")
    new = rec(2, "We study toy pairs. We find an amplitude.", text="", route="abs-only")
    watch = [f for f in compare(old, new, ["Li_2"]) if f.code == "WATCH_TERM_CHANGED"]
    assert watch and watch[0].severity != HIGH, [(f.severity, f.detail) for f in watch]


def test_end_to_end_report_json_matches_flags(run_cli, web3):   # passes: verdict and score are consistent
    code, out, _ = run_cli(["2601.00001", "--json", "-", "--quiet", "--watch", "Li_2"], web3)
    rep = json.loads(out)
    assert code == (1 if rep["headline_drift"] else 0)
    # v0.3: the verdict is the fitted score, not "any high flag" (SPEC v0.3); the consistency check is now
    # verdict <-> score/threshold
    assert rep["headline_drift"] == (rep["drift_score"] >= rep["threshold"])
