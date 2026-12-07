"""v0.2 sentence-level flags and precision fixes. Every sentence here is invented for this file."""

from preprint_drift.claims import is_claim, pair_flags
from preprint_drift.diff import GENERIC, HIGH, LOW, MEDIUM, compare
from preprint_drift.extract import VersionRecord, split_sentences

NEW_CODES = {"ABSTRACT_SCOPE_NARROWED", "ABSTRACT_ALTERNATIVE_DROPPED", "ABSTRACT_CLAIM_WEAKENED"}


def rec(v, abstract, body=None, route="html"):
    return VersionRecord(version=v, date="2026-01-01", size="1 KB", route=route, title="T", abstract=abstract,
                         abstract_sentences=split_sentences(abstract),
                         text=(abstract if body is None else body) + " Section 1 sets up. Section 2 ends.")


def flags(old, new, **kw):
    return compare(rec(1, old, **kw), rec(2, new, **kw))


def codes(old, new, sev=None):
    return {f.code for f in flags(old, new) if sev is None or f.severity == sev}


def one(old, new, code):
    got = [f for f in flags(old, new) if f.code == code]
    assert len(got) == 1, [(f.code, f.severity) for f in flags(old, new)]
    return got[0]


# ---- claim sentences ----------------------------------------------------------------
def test_claim_cue_detection():
    assert is_claim("We prove that the toy lattice is rigid.")
    assert is_claim("Our main result is a bound on toy widths.")
    assert is_claim("This is shown here for the first time.")
    assert not is_claim("We study toy lattices in two dimensions.")
    assert not is_claim("The derivative of the toy potential is smooth.")   # "derivative" is not "derive"


def test_lead_added_claim_cues():   # added by the lead, 7 Dec 2026
    for v in ("We construct a toy sheaf on the disc.", "We compute the toy index of the operator.",
              "We classify toy orbits of rank two.", "We characterise toy fixed points of the map.",
              "We characterize toy fixed points of the map.", "We determine the toy ground state."):
        assert is_claim(v), v
    assert not is_claim("The toy construction of the sheaf is reviewed.")
    assert not is_claim("A toy computer cluster stores the data.")
    assert not is_claim("Toy classifiers are trained on images.")


def test_weakening_in_construct_sentence_is_high_and_in_plain_sentence_medium():
    f = one("We construct a toy module for every toy rack.", "We construct a toy module for toy racks.",
            "ABSTRACT_CLAIM_WEAKENED")
    assert f.severity == HIGH
    f = one("Toy modules exist for every toy rack.", "Toy modules exist for toy racks.", "ABSTRACT_CLAIM_WEAKENED")
    assert f.severity == MEDIUM


# ---- ABSTRACT_SCOPE_NARROWED ------------------------------------------------------------
def test_scope_modifier_inserted_before_kept_noun_is_high_in_claim_sentence():
    f = one("We prove the toy bound in a regular lattice.",
            "We prove the toy bound in a compact cubic regular lattice.", "ABSTRACT_SCOPE_NARROWED")
    assert f.severity == HIGH and f.detail["claim_sentence"] is True
    assert any("compact cubic" in x for x in f.detail["inserted"])
    assert len(f.evidence) == 2


def test_scope_restricting_word_added():
    f = one("We show that the toy flow is stable for small data.",
            "We show that the toy flow is stable only for small data.", "ABSTRACT_SCOPE_NARROWED")
    assert f.severity == HIGH and "only" in f.detail["inserted"]


def test_scope_restrictive_with_phrase_added():
    # fix round 1 (audit item b): a "with" phrase may only name a method, so it is reported at MEDIUM
    f = one("We find that the toy entropy equals twice the area term in flat space.",
            "We find that the toy entropy equals twice the area term with a rigid boundary wall in flat space.",
            "ABSTRACT_SCOPE_NARROWED")
    assert f.severity == MEDIUM and any(x.startswith("with") for x in f.detail["inserted"])


def test_scope_restrictive_when_clause_added_is_high():
    f = one("We find that the toy film superconducts down to 4 nm.",
            "We find that the toy film superconducts down to 4 nm when the substrate is strained.",
            "ABSTRACT_SCOPE_NARROWED")
    assert f.severity == HIGH


def test_scope_assumption_added_in_non_claim_sentence_is_medium():
    f = one("The toy solver handles stiff systems.",
            "Assuming bounded coefficients, the toy solver handles stiff systems.", "ABSTRACT_SCOPE_NARROWED")
    assert f.severity == MEDIUM and f.detail["claim_sentence"] is False


def test_scope_not_flagged_for_definition_after_comma():
    assert "ABSTRACT_SCOPE_NARROWED" not in codes(
        "We derive the toy decay rate of the condensate.",
        "We derive the toy decay rate of the condensate, where the rate is measured in units of the gap.")


def test_scope_not_flagged_for_evaluative_adjective():
    assert "ABSTRACT_SCOPE_NARROWED" not in codes("We obtain the toy spectrum of the chain.",
                                                  "We obtain the full toy spectrum of the chain.")


def test_scope_not_flagged_when_with_phrase_only_reattaches_old_content():
    assert "ABSTRACT_SCOPE_NARROWED" not in codes(
        "Bounds are obtained for the toy rate of decay as the size grows.",
        "Bounds are obtained for the toy constant, with an explicit rate of decay as the size grows.")


def test_scope_not_flagged_for_quantifier_swap_or_not_only():
    assert "ABSTRACT_SCOPE_NARROWED" not in codes("We prove that all toy graphs are planar.",
                                                  "We prove that every toy graph is planar.")
    assert "ABSTRACT_SCOPE_NARROWED" not in codes("We show the toy effect in films and wires.",
                                                  "We show the toy effect not only in films but also in wires.")


# ---- ABSTRACT_ALTERNATIVE_DROPPED -------------------------------------------------------
def test_alternative_dropped_from_or_list():
    f = one("We derive toy intervals when the inner or outer condition holds.",
            "We derive toy intervals when the inner condition holds.", "ABSTRACT_ALTERNATIVE_DROPPED")
    assert f.severity == HIGH and f.detail["dropped"] == ["outer"]


def test_alternative_dropped_from_comma_list():
    f = one("We measure toy yields for copper, nickel and zinc targets.",
            "We measure toy yields for copper and zinc targets.", "ABSTRACT_ALTERNATIVE_DROPPED")
    assert f.detail["dropped"] == ["nickel"]


def test_alternative_dropped_from_slash_pair_in_non_claim_sentence_is_medium():
    f = one("The toy detector records muon/pion tracks.", "The toy detector records muon tracks.",
            "ABSTRACT_ALTERNATIVE_DROPPED")
    assert f.severity == MEDIUM and f.detail["dropped"] == ["pion"]


def test_alternative_not_dropped_when_list_is_reordered():
    assert "ABSTRACT_ALTERNATIVE_DROPPED" not in codes("We find toy signals in dust and gas.",
                                                       "We find toy signals in gas and dust.")


def test_alternative_not_dropped_when_item_survives_elsewhere_in_abstract():
    assert "ABSTRACT_ALTERNATIVE_DROPPED" not in codes(
        "We derive toy rates for elastic or inelastic channels. Data cover two years.",
        "We derive toy rates for elastic channels. Data cover two years of inelastic runs.")


def test_alternative_not_flagged_for_joined_clauses_or_fractions():
    assert "ABSTRACT_ALTERNATIVE_DROPPED" not in codes(
        "We solve the toy constraints on a bounded subregion and obtain the reduced space.",
        "We solve the toy constraints and obtain the reduced space.")
    assert "ABSTRACT_ALTERNATIVE_DROPPED" not in codes("We study toy spin-1/2 chains in a field.",
                                                       "We study toy spin-$\\frac{1}{2}$ chains in a field.")


# ---- ABSTRACT_CLAIM_WEAKENED -------------------------------------------------------------
def test_strength_word_removed():
    f = one("We construct a toy map that assigns a module to every toy rack, and we prove it is a functor.",
            "We construct a toy map that assigns a module to toy racks, and we prove it is a functor.",
            "ABSTRACT_CLAIM_WEAKENED")
    assert f.severity == HIGH and f.detail["removed_words"] == ["every"]


def test_hedge_added():
    f = one("We show that the toy scheme converges.", "We show that the toy scheme may converge.",
            "ABSTRACT_CLAIM_WEAKENED")
    assert f.severity == HIGH and f.detail["hedges_added"] == ["may"]


def test_exact_to_approximate_in_non_claim_sentence_is_medium():
    f = one("The toy energy is exactly conserved by the integrator.",
            "The toy energy is approximately conserved by the integrator.", "ABSTRACT_CLAIM_WEAKENED")
    assert f.severity == MEDIUM
    assert f.detail["removed_words"] == ["exactly"] and f.detail["hedges_added"] == ["approximately"]


def test_lead_added_hedges():   # "almost" and "nearly", added by the lead, 7 Dec 2026
    f = one("We show that one can always find a toy cover.", "We show that one can (almost) always find a toy cover.",
            "ABSTRACT_CLAIM_WEAKENED")
    assert f.severity == HIGH and f.detail["hedges_added"] == ["almost"]
    f = one("We prove the toy bound is tight.", "We prove the toy bound is nearly tight.", "ABSTRACT_CLAIM_WEAKENED")
    assert f.detail["hedges_added"] == ["nearly"]
    assert "ABSTRACT_CLAIM_WEAKENED" not in codes("We show that almost every toy orbit is dense.",
                                                  "We show that almost every toy orbit is dense in the box.")
    assert "ABSTRACT_CLAIM_WEAKENED" not in codes("Nearly all toy samples are red, we find.",
                                                  "We find that nearly all toy samples are red.")


def test_strength_word_swap_is_not_weakening():
    assert "ABSTRACT_CLAIM_WEAKENED" not in codes("We prove the toy bound for all primes.",
                                                  "We prove the toy bound for every prime.")


def test_first_author_is_not_a_strength_phrase():
    assert "ABSTRACT_CLAIM_WEAKENED" not in codes(
        "Extending work of the first author, we prove a toy trace formula.",
        "Extending earlier work, we prove a toy trace formula.")


def test_identical_sentences_have_no_new_flags():
    s = "We show that every toy orbit is periodic only for rational slopes."
    assert not codes(s, s) & NEW_CODES
    assert pair_flags(s, s, s, GENERIC) == []


def test_loose_pairs_are_capped_at_medium():
    out = pair_flags("We show that every toy orbit is periodic.", "Toy orbits close up in a box.",
                     "Toy orbits close up in a box.", GENERIC, loose_pair=True)
    assert out and all(sev == MEDIUM for _, sev, _, _ in out)


# ---- precision fixes ------------------------------------------------------------------------
def test_single_generic_verbs_and_gerunds_never_high():
    old = "By employing toy polynomials, we construct a reduction for toy oscillators."
    new = "Using toy polynomials, we develop a reduction for toy oscillators."
    dropped = {f.detail["term"]: f.severity for f in flags(old, new) if f.code == "HEADLINE_TERM_DROPPED"}
    assert dropped.get("construct") == MEDIUM and dropped.get("employing") == MEDIUM


def test_single_technical_noun_and_multiword_terms_stay_high():
    old = "We find a closed form toy amplitude. The gluon loop dominates."
    new = "We find a toy amplitude. The loop dominates."
    dropped = {f.detail["term"]: f.severity for f in flags(old, new) if f.code == "HEADLINE_TERM_DROPPED"}
    assert dropped.get("gluon") == HIGH
    assert any(" " in t and "closed form" in t and sev == HIGH for t, sev in dropped.items())


def test_consistent_rename_is_term_renamed_not_high():
    old = ("Toy routers hold packets in a buffer. We present a buffer aware router. "
           "Routers drain the buffer at a fixed rate.")
    new = ("Toy routers hold packets in a queue. We present a queue aware router. "
           "Routers drain the queue at a fixed rate.")
    fl = flags(old, new)
    assert not [f for f in fl if f.severity == HIGH]
    ren = [f for f in fl if f.code == "TERM_RENAMED"]
    assert ren and ren[0].severity == LOW and ren[0].detail["renamed"] == {"buffer": "queue"}


def test_single_replacement_is_not_a_rename():
    fl = flags("We find that the toy boson is a scalar. Its mass is small.",
               "We find that the toy boson is a vector. Its mass is small.")
    assert "TERM_RENAMED" not in {f.code for f in fl}
    assert any(f.code == "HEADLINE_TERM_DROPPED" and f.detail["term"] == "scalar" and f.severity == HIGH
               for f in fl)


def test_asymptotic_notation_is_not_a_number():
    fl = flags("Toy protocols that commit with $O(1)$ latency need $2\\delta$ periods.",
               "Toy protocols that commit with constant latency need $2\\delta$ periods.")
    assert "NUMBER_CHANGED" not in {f.code for f in fl}
    assert not [f for f in fl if f.severity == HIGH]
    fl = flags("The toy sort runs in O(n log n) time on 3 cores.", "The toy sort runs in O(n) time on 3 cores.")
    assert "NUMBER_CHANGED" not in {f.code for f in fl}


def test_deleted_negated_clause_is_not_a_high_negation_flip():
    f = one("We present three toy schemes, two of which are local and one of which is not.",
            "We present three toy schemes, two of which are local.", "ABSTRACT_NEGATION_CHANGED")
    assert f.severity == LOW and f.detail["polarity_flip"] is False


def test_real_polarity_flip_stays_high():
    f = one("We find evidence for a toy dipole.", "We find no evidence for a toy dipole.",
            "ABSTRACT_NEGATION_CHANGED")
    assert f.severity == HIGH and f.detail["polarity_flip"] is True


# ---- synthetic paraphrases: no new HIGH flag ------------------------------------------------
PARAPHRASES = [
    ("We show that every toy lattice admits a flat embedding.",
     "We show that each toy lattice admits a flat embedding."),
    ("We prove that all toy graphs of girth five are colourable.",
     "We prove that every toy graph of girth five is colorable."),
    ("We find that toy dust and toy gas trace the same potential.",
     "We find that toy gas and toy dust trace the same potential."),
    ("We derive bounds for toy kernels with a smooth cutoff.", "With a smooth cutoff, we derive bounds for toy kernels."),
    ("We obtain the toy spectrum using density functional theory.",
     "We obtain the toy spectrum using density functional theory (DFT)."),
    ("We show that the toy estimator is consistent.", "We show that the proposed toy estimator is consistent."),
    ("Our toy model outperforms the baselines on three benchmarks.",
     "On three benchmarks, our toy model outperforms the baselines."),
    ("We demonstrate the toy effect only in thin films.", "Only in thin films do we demonstrate the toy effect."),
    ("We find that the toy rate depends on temperature and pressure.",
     "We find that the toy rate depends on both temperature and pressure."),
    ("We confirm the toy prediction for both the red and blue samples.",
     "We confirm the toy prediction for the blue and red samples."),
    ("We show the toy flow converges for any initial data.", "We show the toy flow converges for arbitrary initial data."),
    ("We obtain toy rates for the elastic and inelastic channels.",
     "We obtain toy rates for the inelastic and elastic channels."),
    ("The toy result holds in two and three dimensions.", "The toy result holds in dimensions two and three."),
    ("We predict a toy resonance near the threshold.",
     "We predict a toy resonance near threshold, with a width set by the coupling."),
    ("We show that toy solitons are stable, and we compute their mass.",
     "We show that toy solitons are stable and compute their mass."),
    ("We derive the toy Green function, which is regular at the origin.",
     "We derive the toy Green function and show that it is regular at the origin."),
    ("We find the toy transition is first order for strong coupling.",
     "For strong coupling, we find that the toy transition is first order."),
    ("We show that the toy algorithm is optimal for sparse inputs.",
     "We show that for sparse inputs the toy algorithm is optimal."),
    ("We achieve toy accuracy of 90% on images and text.", "We achieve a toy accuracy of 90% on text and images."),
    ("We derive exact toy solutions for the linear and quadratic cases.",
     "Exact toy solutions are derived for the linear and quadratic cases."),
    ("We show that the toy runtime is O(1) per update.", "We show that the toy runtime per update is constant."),
    ("We find that toy galaxies in groups and clusters are redder.",
     "We find that toy galaxies in clusters and groups are redder."),
    ("We show the toy bound is sharp for all primes.", "We show the toy bound is sharp for every prime."),
    ("We obtain the toy phase diagram from Monte Carlo simulations.",
     "We obtain the toy phase diagram with Monte Carlo simulations."),
    ("We compute the toy spectrum of the chain.", "We compute the complete toy spectrum of the chain."),
    ("We show that the toy code corrects all single errors, where an error is a bit flip.",
     "We show that the toy code corrects all single errors (an error is a bit flip)."),
]


def test_paraphrases_raise_no_new_high_flag():
    bad = []
    for i, (o, n) in enumerate(PARAPHRASES):
        hi = [f.code for f in flags(o, n) if f.severity == HIGH and
              (f.code in NEW_CODES or f.code in ("ABSTRACT_NEGATION_CHANGED", "TERM_RENAMED"))]
        if hi:
            bad.append((i, hi))
    assert not bad, bad


def test_e0_style_removal_still_drifts():
    old = "We find a finite closed form $\\operatorname{Li}_2$ toy amplitude. Toy gravitons pair up."
    new = "Toy gravitons pair up."
    assert codes(old, new, HIGH) >= {"ABSTRACT_SENTENCE_REMOVED", "HEADLINE_TERM_DROPPED"}
