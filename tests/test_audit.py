"""Independent audit tests (offline, synthetic inputs only; no real arXiv text).

Every test here encodes behaviour the SPEC / PROTOCOL needs. A failing test is a proven defect.
"""

import json

import pytest

from conftest import AX, EX, FakeClock, FakeWeb, abs_page, fx, make_pdf
from preprint_drift import fetch
from preprint_drift.cli import main
from preprint_drift.diff import HIGH, compare, watch_count
from preprint_drift.extract import (RawVersion, VersionRecord, build_record, count_term, parse_pdf,
                                    split_sentences)
from preprint_drift.fetch import Fetcher, VersionInfo
from preprint_drift.ids import parse_id


def rec(version, abstract, text="", route="html"):
    return VersionRecord(version=version, date="2026-01-01", size="1 KB", route=route, title="T",
                         abstract=abstract, abstract_sentences=split_sentences(abstract), text=text)


def codes(flags, severity=None):
    return [f.code for f in flags if severity is None or f.severity == severity]


# =====================================================================================
# (1) Scientific integrity: false headline drift from rewording / re-rendering
# =====================================================================================
def test_math_whitespace_only_change_is_not_a_dropped_term():
    # "$z = 2.5$" -> "$z=2.5$" is the same claim; the body also has it.
    old = rec(1, "We fit the toy rotation curve at $z = 2.5$ with a cored profile.", "fit at $z = 2.5$")
    new = rec(2, "We fit the toy rotation curve at $z=2.5$ with a cored profile.", "fit at $z=2.5$")
    flags = compare(old, new)
    assert "HEADLINE_TERM_DROPPED" not in codes(flags), [f.evidence for f in flags]


def test_hyphenation_only_change_is_not_a_dropped_term():
    old = rec(1, "We derive a closed-form toy amplitude.", "the closed-form toy amplitude")
    new = rec(2, "We derive a closed form toy amplitude.", "the closed form toy amplitude")
    assert "HEADLINE_TERM_DROPPED" not in codes(compare(old, new))


def test_noun_phrase_reordered_is_not_high():
    # Same words, same claim, only "measurement of cosmic shear" -> "cosmic shear measurement".
    old = rec(1, "We present a robust measurement of cosmic shear.", "robust cosmic shear measurement")
    new = rec(2, "We present a robust cosmic shear measurement.", "robust cosmic shear measurement")
    assert codes(compare(old, new), HIGH) == []


def test_thousands_separator_is_not_a_number_change():
    old = rec(1, "We observe 1,000 toy galaxies.", "we observe 1000 toy galaxies")
    new = rec(2, "We observe 1000 toy galaxies.", "we observe 1000 toy galaxies")
    flags = compare(old, new)
    assert codes(flags, HIGH) == [] and "NUMBER_CHANGED" not in codes(flags)


def test_merging_a_short_sentence_into_its_neighbour_is_not_a_removal():
    old = rec(1, "We study axion dark matter. It is cold. Haloes form early in our toy simulations.")
    new = rec(2, "We study cold axion dark matter. Haloes form early in our toy simulations.")
    assert "ABSTRACT_SENTENCE_REMOVED" not in codes(compare(old, new))


# 20 synthetic paraphrase pairs written for this audit: claims and numbers kept, wording restructured.
PARAPHRASES = [
    ("We measure the mass of the toy boson with a new calorimeter. The mass is 125 units. Our error budget is dominated by calibration.",
     "Using a new calorimeter, we measure the toy boson mass. We obtain a mass of 125 units. Calibration dominates our error budget."),
    ("We present a robust measurement of cosmic shear from a synthetic survey. The amplitude agrees with the fiducial cosmology.",
     "From a synthetic survey we present a robust cosmic shear measurement. Its amplitude is consistent with the fiducial cosmology."),
    ("We constrain the axion coupling with pulsar timing. No signal is detected. The resulting bound improves earlier limits by a factor of 3.",
     "Pulsar timing is used to constrain the axion coupling. We detect no signal. The bound we obtain is a factor of 3 stronger than earlier limits."),
    ("We study cold dark matter haloes in toy simulations. The haloes are triaxial. Their concentration declines with mass.",
     "We study the haloes of cold dark matter in toy simulations, which are triaxial. Halo concentration declines with mass."),
    ("A closed-form expression for the toy partition function is derived. It reproduces the low temperature expansion.",
     "We derive a closed form expression for the toy partition function, which reproduces the low-temperature expansion."),
    ("We introduce a graph neural network for toy protein folding. The network predicts contact maps with 90% precision. Training takes 2 days on one GPU.",
     "We introduce a graph neural network that predicts toy protein contact maps with 90% precision. It trains in 2 days on a single GPU."),
    ("The toy solar wind is modelled with a kinetic code. We find that proton heating is anisotropic. Electron heating is negligible.",
     "We model the toy solar wind with a kinetic code and find anisotropic proton heating. Electron heating is negligible."),
    ("We prove a sharp upper bound for the toy spectral gap. The bound is attained by regular graphs. Applications to mixing times are discussed.",
     "A sharp upper bound on the toy spectral gap is proved, and it is attained by regular graphs. We discuss applications to mixing times."),
    ("We report the detection of a toy exoplanet transit in archival photometry. The planet radius is 1.4 Earth radii. The orbital period is 3.2 days.",
     "We detect a toy exoplanet transit in archival photometry. The planet has a radius of 1.4 Earth radii and an orbital period of 3.2 days."),
    ("Quantum error correction thresholds are estimated for a toy surface code under biased noise. The threshold rises to 4%.",
     "For a toy surface code under biased noise we estimate quantum error correction thresholds. Under this noise the threshold rises to 4%."),
    ("We analyse 1,200 toy supernova light curves. The Hubble residuals show no trend with host mass.",
     "We analyse 1200 toy supernova light curves and find no trend of Hubble residuals with host mass."),
    ("Toy turbulence spectra are computed with direct numerical simulation. The inertial range follows a power law with index -5/3.",
     "Using direct numerical simulation we compute toy turbulence spectra. In the inertial range they follow a -5/3 power law."),
    ("We fit the toy rotation curve at $z = 2$ with a cored profile. The core radius is 3 kpc.",
     "We fit the toy rotation curve at $z=2$ with a cored profile, finding a core radius of 3 kpc."),
    ("We benchmark toy sorting algorithms on random inputs. Merge sort is fastest for large arrays. Insertion sort wins below 50 elements.",
     "Toy sorting algorithms are benchmarked on random inputs. For large arrays merge sort is fastest, while insertion sort wins below 50 elements."),
    ("We compute the toy graviton scattering amplitude at one loop. It is infrared finite. Its soft limit matches the known theorem.",
     "The one-loop toy graviton scattering amplitude is computed. We show it is infrared finite and that its soft limit matches the known theorem."),
    ("The toy glacier retreated by 2 km between surveys. Melt rates correlate with summer temperature.",
     "Between surveys the toy glacier retreated by 2 km. Summer temperature correlates with melt rates."),
    ("We characterise the noise of a toy superconducting qubit. Coherence times exceed 100 microseconds. Flux noise dominates dephasing.",
     "We characterise toy superconducting qubit noise. The coherence time exceeds 100 microseconds, and dephasing is dominated by flux noise."),
    ("A toy model of opinion dynamics with stubborn agents is solved exactly. Consensus is never reached when stubborn agents disagree.",
     "We exactly solve a toy opinion dynamics model with stubborn agents. When stubborn agents disagree, consensus is never reached."),
    ("We estimate the toy basic reproduction number from case counts. It is 2.5 in the early phase.",
     "From case counts we estimate the toy basic reproduction number, which is 2.5 in the early phase."),
    ("We search for toy periodic signals in pulsar data. None are found above 5 sigma.",
     "A search of pulsar data for toy periodic signals finds none above 5 sigma."),
]


def _false_alarm_rate(make):
    hits = sum(bool(codes(compare(*make(o, n)), HIGH)) for o, n in PARAPHRASES)
    return hits / len(PARAPHRASES)


def test_paraphrase_false_alarm_rate_within_protocol_threshold_best_case_body():
    # Best case for the tool: the newer body still contains the old wording verbatim.
    rate = _false_alarm_rate(lambda o, n: (rec(1, o, o), rec(2, n, o + " " + n)))
    assert rate <= 0.20, f"pure paraphrase -> headline_drift in {rate:.0%} of pairs"


def test_sentence_reordering_alone_never_high():   # passes: documents that pure reordering is safe
    for o, _ in PARAPHRASES:
        s = split_sentences(o)
        assert codes(compare(rec(1, o, o), rec(2, " ".join(reversed(s)), o)), HIGH) == []


def test_rm_style_latex_counts_as_the_same_watch_term():
    assert count_term(r"we find ${\rm Li}_2(x)$ here", "Li_2") >= 1


def test_pdf_ligatures_do_not_hide_terms():
    pdf = make_pdf([r"We find a \256nite closed form amplitude"])   # \256 = 'fi' ligature glyph
    text = parse_pdf(pdf)["text"]
    r = rec(2, "", text, route="pdf")
    assert watch_count(r, "finite") >= 1, repr(text)


def test_route_change_alone_does_not_make_a_watch_term_vanish():
    # Same content: v1 via LaTeXML HTML (math flattened to $alttext$), v2 via PDF text extraction.
    html_text = r"We evaluate $\operatorname{Li}_{2}(x)$ at the soft point."
    pdf_text = parse_pdf(make_pdf(["We evaluate Li2 of x at the soft point."]))["text"]
    a = rec(1, "We study a toy amplitude.", html_text, route="html")
    b = rec(2, "We study a toy amplitude.", pdf_text, route="pdf")
    high = [f for f in compare(a, b, ["Li_2"]) if f.code == "WATCH_TERM_CHANGED" and f.severity == HIGH]
    assert high == [], high[0].detail if high else None


def test_escaped_dollar_does_not_glue_sentences():
    s = r"The toy mission cost \$5 billion. We argue it is worth \$10 billion. Next point."
    assert len(split_sentences(s)) == 3, split_sentences(s)


def test_display_dollar_math_is_not_split():
    s = r"We find $$E = m. X$$ in the toy limit. Next point."
    assert split_sentences(s) == [r"We find $$E = m. X$$ in the toy limit.", "Next point."]


# =====================================================================================
# (1) Scientific integrity: cache and stale data
# =====================================================================================
HIST2 = [(1, "Mon, 2 Nov 2026 12:00:00 UTC", "1 KB"), (2, "Mon, 9 Nov 2026 12:00:00 UTC", "1 KB")]


def test_transient_non_pdf_200_does_not_pin_version_to_abs_only(tmp_path):
    aid = parse_id("2601.00007")
    info = VersionInfo(1, "2026-11-02", "1 KB")
    page = (200, abs_page("2601.00007", 1, "T", "Abstract one.", HIST2))
    busy = FakeWeb({f"{EX}/abs/2601.00007v1": page,
                    f"{AX}/pdf/2601.00007v1": (200, b"<html>PDF is being generated, retry later</html>")})
    assert Fetcher(cache_dir=tmp_path, http_get=busy, sleep=lambda s: None).get_version(aid, info).route == "abs-only"
    ready = FakeWeb({f"{EX}/abs/2601.00007v1": page,
                     f"{AX}/pdf/2601.00007v1": (200, make_pdf(["1 Introduction", "hello"]))})
    again = Fetcher(cache_dir=tmp_path, http_get=ready, sleep=lambda s: None).get_version(aid, info)
    assert again.route == "pdf", "a transient non-PDF 200 was cached as permanent 'no full text'"


def test_offline_report_says_version_list_may_be_stale(run_cli, web3, tmp_path):
    cache = tmp_path / "c"
    run_cli(["2601.00001", "--json", "-", "--quiet"], web3, cache=cache)
    _, out, _ = run_cli(["2601.00001", "--json", "-", "--quiet", "--offline"], web3, cache=cache)
    notes = json.loads(out)["notes"]
    assert any("offline" in n.lower() or "cached version list" in n.lower() for n in notes), notes


def test_lagging_mirror_used_alone_is_disclosed(run_cli):
    # arxiv.org is down; export answers with a (possibly lagging) 2-version list. Report must say so.
    pg = lambda n: (200, abs_page("2601.00008", n, "T", "We study toy graviton pairs.", HIST2))
    web = FakeWeb({f"{EX}/abs/2601.00008": pg(2), f"{AX}/abs/2601.00008": (503, b""),
                   f"{EX}/abs/2601.00008v1": pg(1), f"{EX}/abs/2601.00008v2": pg(2),
                   f"{AX}/html/2601.00008v1": (200, fx("html_v2.html")),
                   f"{AX}/html/2601.00008v2": (200, fx("html_v2.html"))})
    _, out, _ = run_cli(["2601.00008", "--json", "-", "--quiet", "--no-cache"], web)
    notes = json.loads(out)["notes"]
    assert any("arxiv.org" in n or "mirror" in n.lower() for n in notes), notes


# =====================================================================================
# (2) Politeness
# =====================================================================================
def test_rate_limit_holds_across_successive_runs(web3, tmp_path, capsys):
    clock, times = FakeClock(), []

    def spy(url, headers, timeout):
        times.append(clock.now())
        return web3(url, headers, timeout)

    for _ in range(2):   # AGENTS.md: "run ids one after another"
        main(["2601.00001", "--no-cache", "--quiet", "--json", str(tmp_path / "r.json")],
             http_get=spy, sleep=clock.sleep, clock=clock.now)
    gaps = [b - a for a, b in zip(times, times[1:])]
    assert min(gaps) >= fetch.MIN_INTERVAL, f"smallest gap {min(gaps)} s"


def test_listing_asks_export_first_then_main_and_keeps_longer():
    # CHANGED from "export listing is enough, main site not contacted". The stale-mirror bug is real
    # (export showed only v1 of a 3-version paper on 7 Dec 2026), so the version list deliberately asks
    # both hosts, export first, and keeps the longer list (README: "Deliberate deviation from the spec").
    web = FakeWeb({f"{EX}/abs/2601.00001": (200, fx("abs_v3.html")), f"{AX}/abs/2601.00001": (200, fx("abs_v3.html"))})
    Fetcher(use_cache=False, http_get=web, sleep=lambda s: None).list_versions(parse_id("2601.00001"))
    abs_calls = [c for c in web.calls if "/abs/" in c]
    assert abs_calls == [f"{EX}/abs/2601.00001", f"{AX}/abs/2601.00001"], web.calls


# =====================================================================================
# (3) Correctness
# =====================================================================================
def test_unwritable_output_path_exits_2_not_1(web_single, tmp_path, capsys):
    # An uncaught exception exits with status 1, which callers read as "headline drift found".
    code = main(["2601.00002", "--no-cache", "--quiet", "--json", str(tmp_path / "missing" / "r.json")],
                http_get=web_single, sleep=lambda s: None)
    assert code == 2


def test_schemeless_url_is_accepted():
    assert str(parse_id("arxiv.org/abs/2611.34924v2")) == "2611.34924v2"


def test_versions_above_nine_order_and_pairing(run_cli):   # passes: no defect found
    hist = [(n, f"Mon, {n} Nov 2026 12:00:00 UTC", f"{n} KB") for n in range(1, 12)]
    routes = {f"{EX}/abs/2601.00009": (200, abs_page("2601.00009", 11, "T", "We study toy pairs.", hist))}
    for n in range(1, 12):
        routes[f"{EX}/abs/2601.00009v{n}"] = (200, abs_page("2601.00009", n, "T", "We study toy pairs.", hist))
    _, out, _ = run_cli(["2601.00009", "--json", "-", "--quiet", "--no-cache"], FakeWeb(routes))
    rep = json.loads(out)
    assert [v["version"] for v in rep["versions"]] == list(range(1, 12))
    assert [(p["from"], p["to"]) for p in rep["pairs"]][-1] == (10, 11)
    assert (rep["first_to_latest"]["from"], rep["first_to_latest"]["to"]) == (1, 11)


def test_old_style_id_end_to_end(run_cli):   # passes: no defect found
    pg = lambda n: (200, abs_page("hep-th/9901001", n, "T", "We study toy strings.", HIST2))
    web = FakeWeb({f"{EX}/abs/hep-th/9901001": pg(2), f"{EX}/abs/hep-th/9901001v1": pg(1),
                   f"{EX}/abs/hep-th/9901001v2": pg(2)})
    code, out, _ = run_cli(["https://arxiv.org/pdf/hep-th/9901001v1.pdf", "--json", "-", "--quiet"], web)
    assert code == 0 and json.loads(out)["arxiv_id"] == "hep-th/9901001"
