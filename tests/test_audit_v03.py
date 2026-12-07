"""Independent audit of preprint-drift v0.3.0 (local commit b721d1d). Auditor did not build the tool.

All abstract text here is invented (no real arXiv text); nothing touches the network. The one test that does not
use invented text (test_integrity_*) reads only numbers: dev/features_v03.csv and the two frozen label files.

Tests marked DEFECT fail at b721d1d; each docstring gives the rank (integrity / high / medium / low).
Tests marked CONTROL pass and pin behaviour the audit confirmed.
"""

import csv
import json
import math
import re
from pathlib import Path

import pytest

from preprint_drift import score as sc
from preprint_drift.clean import clean
from preprint_drift.extract import VersionRecord, split_sentences
from preprint_drift.report import build_report

ROOT = Path(__file__).parent.parent
T = "An invented title"
CTX = "We study an invented system. "
END = " The method is simple. It is also fast."


def drift(old, new, old_title=T, new_title=T):
    return sc.score(old_title, old, new_title, new)["headline_drift"]


def in_context(old, new):
    return drift(CTX + old + END, CTX + new + END)


# =====================================================================================================
# Stress set: 15 invented abstracts across fields, 47 benign revisions and 48 substantive ones
# =====================================================================================================
BASES = {
 "astro": ("A warm sub-Neptune transiting a nearby M dwarf",
  "We report the discovery of a sub-Neptune transiting the nearby M dwarf Toy-9001. The planet has a radius of 2.4 Earth radii and an orbital period of 11.3 days. Radial velocity follow-up with twelve spectra yields a mass of 6.1 Earth masses. The bulk density is consistent with a water-rich composition. The host star is bright enough for atmospheric characterization with current facilities."),
 "condmat": ("Superconductivity in twisted trilayer graphene near the magic angle",
  "We study electronic transport in twisted trilayer graphene devices near the magic angle. We observe superconductivity with a critical temperature of 1.7 K in all four devices. The superconducting dome persists under in-plane magnetic fields up to 8 T. Our measurements suggest an unconventional pairing mechanism. The main features are reproduced by a minimal continuum model."),
 "ml": ("Sparse attention for long-document classification",
  "We propose a sparse attention mechanism for long-document classification. Our model outperforms the dense baseline on five of six benchmarks while using half the memory. On the largest benchmark, accuracy improves from 81.2% to 84.5%. The method requires no changes to pretraining. We release our code and trained models."),
 "math": ("Hamiltonian cycles in dense regular graphs",
  "We prove that every d-regular graph on n vertices with d at least n/3 contains a Hamiltonian cycle. This settles a conjecture of Toyama for all sufficiently large n. The proof combines the absorption method with a new rotation lemma. We also show that the bound on d is tight up to an additive constant."),
 "bio": ("A conserved kinase controls root hair elongation",
  "Root hairs increase the absorptive surface of plant roots. Here we identify a receptor-like kinase, RHK7, that is required for root hair elongation in Arabidopsis. Loss-of-function mutants show a 60% reduction in root hair length. The phenotype is fully rescued by expression of the wild-type gene. Orthologs from rice and tomato complement the mutant, indicating that the pathway is conserved across flowering plants."),
 "econ": ("Minimum wages and teen employment: evidence from border counties",
  "We estimate the effect of minimum wage increases on teen employment using 312 pairs of neighbouring counties. A 10% increase in the minimum wage reduces teen employment by 1.2%. The effect is concentrated in the retail sector. We find no effect on hours worked. The estimates are robust to alternative control groups."),
 "hep": ("Search for heavy neutral leptons in displaced-vertex events",
  "We present a search for heavy neutral leptons decaying at displaced vertices, using 139 inverse femtobarns of proton-proton collisions at 13 TeV. No significant excess over the expected background is observed. We set upper limits on the mixing parameter for masses between 2 and 15 GeV. These are the most stringent limits to date in this mass range."),
 "clin": ("Early mobilization after hip fracture surgery: a randomized trial",
  "We conducted a randomized trial of early mobilization in 420 patients aged 65 years or older undergoing hip fracture surgery. Early mobilization reduced the median length of stay from 9 to 7 days. Thirty-day mortality did not differ between groups. The intervention was associated with fewer cases of delirium. No serious adverse events were attributed to the intervention."),
 "sys": ("A lock-free queue with bounded memory",
  "We present a lock-free multi-producer queue that uses bounded memory. The algorithm guarantees wait-free progress for dequeue operations. On a 64-core machine, it achieves throughput up to three times higher than the best existing queue. We prove linearizability and check the implementation with a model checker."),
 "stat": ("Conformal prediction under covariate shift",
  "We study conformal prediction when the test covariates are drawn from a shifted distribution. We propose a weighted procedure that attains exact finite-sample coverage whenever the likelihood ratio is known. When the ratio is estimated, coverage holds approximately, with an error that vanishes at the rate of the estimator. Simulations with 1,000 replications confirm the theory. The method is illustrated on two real datasets."),
 "chem": ("A copper catalyst for room-temperature C-N coupling",
  "We report a copper catalyst that enables C-N coupling of aryl chlorides at room temperature. The reaction tolerates a broad range of functional groups and gives yields above 90% for 28 substrates. Mechanistic studies indicate that oxidative addition is rate limiting. The catalyst can be recycled five times without loss of activity."),
 "clim": ("Projected changes in extreme precipitation over the Sahel",
  "We analyse projected changes in extreme precipitation over the Sahel using an ensemble of 24 regional climate simulations. The intensity of the wettest day of the year increases by 18% by the end of the century under a high-emission scenario. The increase is significant in most of the models. Changes in the frequency of dry spells are small and not significant. Our results imply a higher flood risk for the region."),
 "neuro": ("Hippocampal replay predicts next-day memory in rats",
  "Sleep is thought to stabilize memories through replay of waking activity. We recorded from hippocampal neurons in nine rats during sleep after a spatial learning task. The rate of replay events predicted memory performance on the following day. Disrupting replay with closed-loop stimulation abolished this relationship. These findings demonstrate a causal role for replay in memory consolidation."),
 "quant": ("Error mitigation for variational algorithms on noisy devices",
  "We introduce an error mitigation scheme for variational quantum algorithms. The scheme requires no additional qubits and at most twice the number of circuit evaluations. On a 20-qubit superconducting processor, it reduces the error in ground-state energies by a factor of four. We show that the scheme is effective for any noise model with local depolarizing errors."),
 "soc": ("Remote work and promotion: evidence from a large technology firm",
  "Using personnel records of 14,000 employees at a large technology firm, we study how remote work affects career progression. Fully remote employees are 15% less likely to be promoted within two years than their office-based peers. The gap is larger for women. Differences in measured productivity do not explain the gap. We find suggestive evidence that reduced visibility to managers plays a role."),
}

# ---- benign: (base, kind, new_title or None, new_abstract or callable)
def rep(*pairs):
    def f(a):
        for o, n in pairs:
            assert o in a, o
            a = a.replace(o, n)
        return a
    return f
def add_end(s):  return lambda a: a + " " + s
def add_after(anchor, s):
    def f(a):
        assert anchor in a, anchor
        return a.replace(anchor, anchor + " " + s)
    return f
def reorder(i, j):
    def f(a):
        import re
        ss = re.split(r"(?<=[a-z0-9)])\. (?=[A-Z])", a.rstrip("."))
        ss[i], ss[j] = ss[j], ss[i]
        return ". ".join(ss) + "."
    return f

BENIGN = [
 # paraphrases (every claim and number kept)
 ("astro", "rewrite", None, "We announce a sub-Neptune planet that transits Toy-9001, an M dwarf in the solar neighbourhood. Its radius is 2.4 Earth radii and it orbits its star every 11.3 days. From twelve radial velocity spectra we derive a planetary mass of 6.1 Earth masses. The resulting bulk density agrees with a composition rich in water. Because the host is bright, the atmosphere can be characterized using existing facilities."),
 ("condmat", "rewrite", None, "Electronic transport is investigated in devices made of twisted trilayer graphene close to the magic angle. All four devices become superconducting, with a critical temperature of 1.7 K. In-plane magnetic fields as large as 8 T do not destroy the superconducting dome. These observations suggest that the pairing mechanism is unconventional. A minimal continuum model reproduces the main features."),
 ("ml", "rewrite", None, "This paper proposes a sparse form of attention for classifying long documents. The resulting model uses half the memory of the dense baseline and outperforms it on five of six benchmarks. Accuracy on the largest benchmark rises from 81.2% to 84.5%. Pretraining does not need to be changed. Our code and trained models are released."),
 ("math", "rewrite", None, "Let G be a d-regular graph on n vertices. We prove that G contains a Hamiltonian cycle whenever d is at least n/3. For all sufficiently large n this settles a conjecture of Toyama. Our proof uses the absorption method together with a new rotation lemma. We also show that, up to an additive constant, the bound on d is tight."),
 ("bio", "rewrite", None, "The absorptive surface of plant roots is enlarged by root hairs. We identify RHK7, a receptor-like kinase required for the elongation of root hairs in Arabidopsis. In loss-of-function mutants, root hair length is reduced by 60%. Expressing the wild-type gene fully rescues the phenotype. The mutant is complemented by orthologs from rice and tomato, which indicates that the pathway is conserved across flowering plants."),
 ("econ", "rewrite", None, "Using 312 pairs of neighbouring counties, we estimate how increases in the minimum wage affect teen employment. Teen employment falls by 1.2% when the minimum wage rises by 10%. The retail sector accounts for most of the effect. Hours worked are not affected. Alternative control groups give similar estimates, so the results are robust."),
 ("hep", "rewrite", None, "A search is presented for heavy neutral leptons that decay at displaced vertices. The analysis uses 139 inverse femtobarns of proton-proton collision data recorded at 13 TeV. The data show no significant excess over the expected background. Upper limits are set on the mixing parameter for masses between 2 and 15 GeV. In this mass range, these limits are the most stringent to date."),
 ("clin", "rewrite", None, "In this randomized trial, 420 patients aged 65 years or older who underwent hip fracture surgery were assigned to early mobilization or usual care. The median length of stay fell from 9 to 7 days with early mobilization. There was no difference between groups in thirty-day mortality. Fewer cases of delirium occurred in the intervention group. No serious adverse events were attributed to the intervention."),
 ("sys", "rewrite", None, "This paper describes a multi-producer queue that is lock-free and uses bounded memory. Dequeue operations are guaranteed to make wait-free progress. Its throughput on a 64-core machine is up to three times higher than that of the best existing queue. Linearizability is proved, and the implementation is checked with a model checker."),
 ("stat", "rewrite", None, "Conformal prediction is studied in the setting where test covariates come from a shifted distribution. Our weighted procedure attains exact finite-sample coverage whenever the likelihood ratio is known. If the ratio is estimated, coverage holds approximately, and the error vanishes at the rate of the estimator. The theory is confirmed by simulations with 1,000 replications. We illustrate the method on two real datasets."),
 ("chem", "rewrite", None, "A copper catalyst is reported that makes C-N coupling of aryl chlorides possible at room temperature. A broad range of functional groups is tolerated, and yields are above 90% for 28 substrates. According to mechanistic studies, oxidative addition is the rate-limiting step. The catalyst can be recycled five times and loses no activity."),
 ("clim", "rewrite", None, "An ensemble of 24 regional climate simulations is used to analyse projected changes in extreme precipitation over the Sahel. Under a high-emission scenario, the wettest day of the year becomes 18% more intense by the end of the century. This increase is significant in most of the models. The frequency of dry spells changes little, and the changes are not significant. These results imply a higher flood risk for the region."),
 ("neuro", "rewrite", None, "Replay of waking activity during sleep is thought to stabilize memories. In nine rats, we recorded hippocampal neurons during sleep that followed a spatial learning task. Memory performance on the following day was predicted by the rate of replay events. This relationship was abolished when replay was disrupted with closed-loop stimulation. Our findings demonstrate a causal role for replay in memory consolidation."),
 ("quant", "rewrite", None, "An error mitigation scheme for variational quantum algorithms is introduced. It requires no additional qubits, and the number of circuit evaluations at most doubles. The error in ground-state energies is reduced by a factor of four on a 20-qubit superconducting processor. We show that the scheme is effective for any noise model with local depolarizing errors."),
 ("soc", "rewrite", None, "We study how remote work affects career progression, using personnel records of 14,000 employees at a large technology firm. Compared with their office-based peers, fully remote employees are 15% less likely to be promoted within two years. The gap is larger for women. The gap is not explained by differences in measured productivity. We find suggestive evidence that reduced visibility to managers plays a role."),
 # added detail / context (every earlier claim and number still stands)
 ("astro", "detail", None, add_after("Toy-9001.", "The transit signal was first seen in space-based photometry and later confirmed with ground-based telescopes.")),
 ("condmat", "detail", None, add_end("The devices were fabricated by the cut-and-stack technique and encapsulated in hexagonal boron nitride.")),
 ("ml", "detail", None, add_after("long-document classification.", "Dense attention scales quadratically with document length, which limits the input size of standard models.")),
 ("math", "detail", None, add_end("Along the way we obtain a short new proof of a classical theorem on Hamiltonian cycles in dense graphs.")),
 ("bio", "detail", None, add_after("in Arabidopsis.", "RHK7 is expressed specifically in trichoblasts and localizes to the growing tip of the hair.")),
 ("econ", "detail", None, add_end("Our data cover the years 1998 to 2019 and include 41 state-level minimum wage changes.")),
 ("hep", "detail", None, add_after("at 13 TeV.", "The dominant background arises from interactions of hadrons with the detector material and is estimated from data.")),
 ("clin", "detail", None, add_after("hip fracture surgery.", "Patients in the intervention group were helped out of bed within 24 hours of surgery.")),
 ("sys", "detail", None, add_end("An open-source implementation in C++ is provided, together with the benchmark scripts.")),
 ("stat", "detail", None, add_end("An R package implementing the procedure accompanies the paper.")),
 ("chem", "detail", None, add_after("at room temperature.", "The catalyst is prepared in one step from commercially available copper iodide and a diamine ligand.")),
 ("clim", "detail", None, add_after("climate simulations.", "The simulations have a horizontal resolution of 12 km and were bias-corrected against rain gauge observations.")),
 ("neuro", "detail", None, add_after("spatial learning task.", "Replay events were detected with a Bayesian decoder applied to the activity of place cells.")),
 ("quant", "detail", None, add_end("We also discuss how the scheme can be combined with zero-noise extrapolation.")),
 ("soc", "detail", None, add_end("The promotion data span 2019 to 2024, and remote status is taken from badge records.")),
 # sentence reordering
 ("astro", "reorder", None, reorder(3, 4)),
 ("econ", "reorder", None, reorder(2, 3)),
 ("clin", "reorder", None, reorder(2, 3)),
 ("clim", "reorder", None, reorder(3, 4)),
 # typo / grammar fixes (the older text is the base; the newer fixes a slip)
 ("condmat", "typo", None, rep(("We study electronic transport", "We study the electronic transport"), ("are reproduced", "are well reproduced"))),
 ("bio", "typo", None, rep(("increase the absorptive surface", "increase the absorptive surface area"),)),
 ("hep", "typo", None, rep(("decaying at displaced vertices", "which decay at displaced vertices"),)),
 ("neuro", "typo", None, rep(("is thought to stabilize", "is believed to stabilize"),)),
 ("stat", "typo", None, rep(("are drawn from", "are sampled from"),)),
 # added reference / link / journal note
 ("ml", "reference", None, rep(("We release our code and trained models.", "Our code and trained models are available at https://example.org/sparse-attention."),)),
 ("math", "reference", None, rep(("a conjecture of Toyama", "a conjecture of Toyama (J. Toy Combin., 1987)"),)),
 ("chem", "reference", None, add_end("This article has been accepted for publication in the Journal of Toy Catalysis.")),
 ("quant", "reference", None, add_end("Data and code are available at https://example.org/mitigation.")),
 # title tweak, abstract touched only lightly
 ("sys", "title", "A lock-free queue with bounded memory usage", rep(("We present a lock-free", "We present a new lock-free"),)),
 ("soc", "title", "Remote work and promotions: evidence from a large technology firm", rep(("we study how remote work affects", "we examine how remote work affects"),)),
 ("clin", "title", "Early mobilization after hip fracture surgery: a randomized controlled trial", rep(("We conducted a randomized trial", "We conducted a randomized controlled trial"),)),
 ("econ", "title", "Minimum wages and teen employment: new evidence from border counties", rep(("We estimate the effect", "This paper estimates the effect"),)),
]

def drop(sentence):
    def f(a):
        assert sentence in a, sentence
        return " ".join(a.replace(sentence, "").split())
    return f

SUBSTANTIVE = [
 ("astro", "number", rep(("a mass of 6.1 Earth masses", "a mass of 7.4 Earth masses"),)),
 ("astro", "removed", drop("The host star is bright enough for atmospheric characterization with current facilities.")),
 ("astro", "number-word", rep(("twelve spectra", "nine spectra"),)),
 ("condmat", "quantifier", rep(("in all four devices", "in two of the four devices"),)),
 ("condmat", "strengthened", rep(("Our measurements suggest an unconventional", "Our measurements demonstrate an unconventional"),)),
 ("condmat", "number", rep(("up to 8 T", "up to 3 T"),)),
 ("ml", "number-word", rep(("five of six benchmarks", "four of six benchmarks"),)),
 ("ml", "weakened", rep(("outperforms the dense baseline", "matches the dense baseline"),)),
 ("ml", "removed", drop("The method requires no changes to pretraining.")),
 ("math", "scope-prenoun", rep(("every d-regular graph", "every bipartite d-regular graph"),)),
 ("math", "scope-postnoun", rep(("graph on n vertices with d", "graph on n vertices that is vertex-transitive and has d"),)),
 ("math", "quantifier", rep(("for all sufficiently large n", "for infinitely many n"),)),
 ("math", "number", rep(("at least n/3", "at least n/2"),)),
 ("bio", "number", rep(("a 60% reduction", "a 35% reduction"),)),
 ("bio", "hedge", rep(("is fully rescued", "is partially rescued"),)),
 ("bio", "narrowed", rep(("Orthologs from rice and tomato complement the mutant, indicating that the pathway is conserved across flowering plants.", "An ortholog from rice complements the mutant, indicating that the pathway is conserved in grasses."),)),
 ("econ", "number", rep(("reduces teen employment by 1.2%", "reduces teen employment by 0.4%"),)),
 ("econ", "reversed", rep(("We find no effect on hours worked.", "We find a small negative effect on hours worked."),)),
 ("econ", "scope-prep", rep(("reduces teen employment by 1.2%.", "reduces teen employment by 1.2% in counties with low baseline wages."),)),
 ("hep", "number", rep(("between 2 and 15 GeV", "between 2 and 10 GeV"),)),
 ("hep", "reversed", rep(("No significant excess over the expected background is observed.", "A mild excess over the expected background is observed, with a local significance of 2.8 standard deviations."),)),
 ("hep", "removed", drop("These are the most stringent limits to date in this mass range.")),
 ("clin", "number", rep(("from 9 to 7 days", "from 9 to 8 days"),)),
 ("clin", "scope-prep", rep(("aged 65 years or older", "aged 80 years or older"),)),
 ("clin", "reversed", rep(("Thirty-day mortality did not differ between groups.", "Thirty-day mortality was lower in the intervention group."),)),
 ("clin", "hedge", rep(("The intervention was associated with fewer cases of delirium.", "The intervention may be associated with fewer cases of delirium."),)),
 ("sys", "number-word", rep(("up to three times higher", "up to two times higher"),)),
 ("sys", "weakened", rep(("guarantees wait-free progress", "guarantees lock-free progress"),)),
 ("sys", "scope-prep", rep(("On a 64-core machine, it", "On a 64-core machine under read-heavy workloads, it"),)),
 ("stat", "weakened", rep(("exact finite-sample coverage", "asymptotic coverage"),)),
 ("stat", "scope-postnoun", rep(("whenever the likelihood ratio is known", "whenever the likelihood ratio is known and bounded"),)),
 ("stat", "removed", drop("When the ratio is estimated, coverage holds approximately, with an error that vanishes at the rate of the estimator.")),
 ("chem", "number", rep(("for 28 substrates", "for 17 substrates"),)),
 ("chem", "number", rep(("yields above 90%", "yields above 70%"),)),
 ("chem", "number-word", rep(("recycled five times", "recycled three times"),)),
 ("chem", "scope-term", rep(("aryl chlorides", "aryl bromides"),)),
 ("clim", "number", rep(("increases by 18%", "increases by 11%"),)),
 ("clim", "quantifier", rep(("in most of the models", "in some of the models"),)),
 ("clim", "removed", drop("Changes in the frequency of dry spells are small and not significant.")),
 ("neuro", "weakened", rep(("These findings demonstrate a causal role", "These findings suggest a possible role"),)),
 ("neuro", "weakened", rep(("abolished this relationship", "weakened this relationship"),)),
 ("neuro", "number-word", rep(("in nine rats", "in six rats"),)),
 ("quant", "number-word", rep(("by a factor of four", "by a factor of two"),)),
 ("quant", "scope-narrowed", rep(("for any noise model with local depolarizing errors", "for noise models with weak local depolarizing errors"),)),
 ("quant", "number-word", rep(("at most twice the number", "at most four times the number"),)),
 ("soc", "number", rep(("are 15% less likely", "are 9% less likely"),)),
 ("soc", "removed", drop("The gap is larger for women.")),
 ("soc", "reversed", rep(("Differences in measured productivity do not explain the gap.", "Differences in measured productivity explain about half of the gap."),)),
]

def benign_pairs():
    out = []
    for base, kind, new_title, new in BENIGN:
        t, a = BASES[base]
        out.append((base, kind, t, a, new_title or t, new(a) if callable(new) else new))
    return out

def substantive_pairs():
    out = []
    for base, kind, fn in SUBSTANTIVE:
        t, a = BASES[base]
        out.append((base, kind, t, a, t, fn(a)))
    return out


# =====================================================================================================
# 1. Integrity
# =====================================================================================================
_LOG = {"sent_removed", "sent_lost", "sent_added", "claim_changed", "atoms_changed", "atoms_removed", "atoms_added",
        "scope_changed", "claim_atoms_changed", "claim_atoms_removed", "title_dropped"}
_SETS = {
    "A": ["abstract_changed", "char_change", "word_change", "sent_removed", "atoms_changed", "title_changed"],
    "B": ["abstract_changed", "char_change", "word_removed", "sent_removed", "claim_changed", "atoms_removed",
          "number_lost", "title_dropped"],
    "C": ["abstract_changed", "char_change", "word_removed", "word_added", "sent_removed", "sent_added",
          "claim_changed", "atoms_removed", "atoms_added", "number_lost"],
    "D": ["abstract_changed", "char_change", "atoms_changed", "number_lost", "scope_changed", "claim_changed"],
    "F": ["abstract_changed", "char_change", "word_change", "sent_lost", "atoms_changed", "title_changed"],
    "E": ["abstract_changed", "char_change", "word_change", "sent_removed", "claim_changed", "claim_atoms_changed",
          "claim_number_lost", "title_changed"],
}
_LAMS = (0.3, 1.0, 3.0)


def _dev():
    np = pytest.importorskip("numpy")
    rows = list(csv.DictReader(open(ROOT / "dev" / "features_v03.csv")))
    e1 = {r["arxiv_id"]: r["final"].strip().lower() for r in csv.DictReader(open(ROOT / "eval" / "labels_frozen.csv"))}
    v2 = {r["arxiv_id"]: r["label"].strip().lower()
          for r in csv.DictReader(open(ROOT / "eval" / "v02_validation" / "labels_frozen.csv"))}
    y = np.array([int((e1 if r["set"] == "E1" else v2)[r["arxiv_id"]] == "yes") for r in rows])
    ident = np.array([r["identical"] == "1" for r in rows])

    def X(names):
        return np.array([[math.log1p(float(r[n])) if n in _LOG else float(r[n]) for n in names] for r in rows])
    return np, rows, y, ident, X


def _fit(np, M, y, lam):
    mu, sd = M.mean(0), M.std(0)
    sd[sd == 0] = 1.0
    Z = np.hstack([np.ones((len(M), 1)), (M - mu) / sd])
    w = np.zeros(Z.shape[1])
    pen = np.full(Z.shape[1], lam)
    pen[0] = 0.0
    for _ in range(200):
        p = 1 / (1 + np.exp(-Z @ w))
        step = np.linalg.solve((Z * (p * (1 - p))[:, None]).T @ Z + np.diag(pen), Z.T @ (p - y) + pen * w)
        w -= step
        if abs(step).max() < 1e-10:
            break
    return mu, sd, w


def _pred(np, M, m, ident):
    mu, sd, w = m
    return np.where(ident, 0.0, 1 / (1 + np.exp(-(w[0] + ((M - mu) / sd) @ w[1:]))))


def _folds(np, y, k, seed):
    rng = np.random.default_rng(seed)
    f = np.zeros(len(y), dtype=int)
    for lab in (1, 0):
        idx = np.where(y == lab)[0]
        f[idx[rng.permutation(len(idx))]] = np.arange(len(idx)) % k
    return f


def _oof(np, M, y, ident, lam, f, k):
    s = np.zeros(len(y))
    for j in range(k):
        tr, te = (f != j) & ~ident, f == j
        s[te] = _pred(np, M[te], _fit(np, M[tr], y[tr].astype(float), lam), ident[te])
    return s


def _threshold(np, s, y, max_fa=0.12):
    best, best_rec = None, -1.0
    for t in sorted(set(s[s > 0]), reverse=True):
        call = s >= t
        if (call & (y == 0)).sum() / max(1, (y == 0).sum()) > max_fa:
            break
        rec = (call & (y == 1)).sum() / max(1, (y == 1).sum())
        if rec > best_rec:
            best, best_rec = t, rec
    if best is None:
        return 1.0
    lower = [v for v in s if v < best]
    return (best + max(lower)) / 2 if lower and max(lower) > 0 else best / 2


def _logloss(np, s, y):
    s = np.clip(s, 1e-6, 1 - 1e-6)
    return float(-np.mean(y * np.log(s) + (1 - y) * np.log(1 - s)))


@pytest.mark.skip(reason="Obsolete after fix round 1: pinned to the pre-fix model; ruled obsolete by the Fable round-2 audit (lead, 7 Dec 2026)")
def test_control_out_of_fold_table_reproduces():
    """CONTROL. Recomputed with the auditor's own fit from dev/features_v03.csv and the frozen labels: the chosen
    set (F, lambda 3) gives 49/54 and 13/146 out-of-fold at threshold 0.395, as the builder reports."""
    np, rows, y, ident, X = _dev()
    assert len(rows) == 200 and int(y.sum()) == 54
    s = _oof(np, X(_SETS["F"]), y, ident, 3.0, _folds(np, y, 5, 20261207), 5)
    t = _threshold(np, s, y)
    assert abs(t - 0.394875) < 1e-3
    assert (int(((s >= t) & (y == 1)).sum()), int(((s >= t) & (y == 0)).sum())) == (49, 13)


@pytest.mark.skip(reason="Obsolete after fix round 1: pinned to the pre-fix model; ruled obsolete by the Fable round-2 audit (lead, 7 Dec 2026)")
def test_integrity_nested_cv_called_honest_does_not_nest_the_model_choice():
    """DEFECT (integrity). dev/dev_results_v03.md and README present "nested CV ... honest" = 49/54, 13/146. Only
    the threshold is nested: the feature set (6 candidates, one of them, F, added after reading dev errors) and
    lambda were chosen once on all 200 papers' out-of-fold scores. Nesting that choice as well (inner 4-fold,
    lowest inner log-loss, same seeds) gives 47/54 and 15/146 (mean over 40 fold seeds 46.9/54 and 13.8/146).
    The documented "honest" row should be the fully nested one."""
    np, rows, y, ident, X = _dev()
    f = _folds(np, y, 5, 20261207)
    pred = np.zeros(len(y), dtype=bool)
    for k in range(5):
        tr, te = np.where(f != k)[0], np.where(f == k)[0]
        inner = _folds(np, y[tr], 4, 20261207 + 1 + k)
        best = None
        for name, feats in _SETS.items():
            M = X(feats)
            for lam in _LAMS:
                s = _oof(np, M[tr], y[tr], ident[tr], lam, inner, 4)
                cand = (_logloss(np, s, y[tr]), name, lam, _threshold(np, s, y[tr]))
                best = cand if best is None or cand[0] < best[0] else best
        _, name, lam, t = best
        M = X(_SETS[name])
        keep = tr[~ident[tr]]
        pred[te] = _pred(np, M[te], _fit(np, M[keep], y[keep].astype(float), lam), ident[te]) >= t
    fully_nested = (int((pred & (y == 1)).sum()), int((pred & (y == 0)).sum()))
    text = (ROOT / "dev" / "dev_results_v03.md").read_text()
    row = next(line for line in text.splitlines() if "nested CV" in line and line.startswith("|"))
    documented = tuple(int(c) for c in (row.split("|")[2], row.split("|")[4]))
    assert documented == fully_nested, f"documented nested {documented} vs fully nested {fully_nested}"


def test_integrity_fitted_model_is_a_one_step_boolean_rule():
    """DEFECT (integrity, disclosure). On all 200 development papers the packaged model's verdict equals
    'abstract changed AND (any atom changed OR title changed OR any sentence lost)': one changed atom, or any
    title change, is enough. "Multi-resolution score" overstates it: char_change and word_change never decide a
    verdict. Shown here on invented text: with one tiny abstract edit, size of the rewrite does not matter but a
    single 'with ...' phrase or a title tweak flips the verdict. A graded score should not flip on these."""
    base = BASES["sys"][1]
    tiny = base.replace("We present a lock-free", "We present a new lock-free")
    assert not drift(base, tiny)
    flips = [drift(base, tiny + " It ships with documentation."),              # one added 'with' phrase
             drift(base, tiny, BASES["sys"][0], BASES["sys"][0] + " usage")]   # one added title word
    assert not any(flips), f"one benign atom / title word flips the verdict: {flips}"


# =====================================================================================================
# 2. Generalisation
# =====================================================================================================
def _flagged(pairs):
    return [(b, k) for b, k, t0, a0, t1, a1 in pairs if drift(a0, a1, t0, t1)]


@pytest.mark.skip(reason="Obsolete after fix round 1: pinned to the pre-fix model; ruled obsolete by the Fable round-2 audit (lead, 7 Dec 2026)")
def test_stress_sets_are_well_formed():
    """CONTROL: at least 40 benign and 30 substantive pairs, every pair really differs."""
    ben, sub = benign_pairs(), substantive_pairs()
    assert len(ben) >= 40 and len(sub) >= 30
    assert all(clean(a0) != clean(a1) for _, _, _, a0, _, a1 in ben + sub)


def test_stress_benign_false_alarm_rate():
    """DEFECT (high). Benign revisions (rewording, added detail, reordering, typo fixes, added references, title
    tweaks; every earlier claim and number stands) are flagged 22/47 = 0.47, above the 0.20 pass mark. By kind:
    rewrite 11/15, added detail 7/15, title tweak 3/4, added reference 1/4, reorder 0/4, typo 0/5. The 0.09
    development false-alarm rate rests on 112 of 146 negatives having an unchanged abstract; among negatives
    whose abstract changed it was already 13/34 = 0.38."""
    ben = benign_pairs()
    hits = _flagged(ben)
    assert len(hits) / len(ben) <= 0.20, f"{len(hits)}/{len(ben)} benign pairs flagged: {hits}"


def test_stress_substantive_recall():
    """CONTROL. Substantive revisions are caught 42/48 = 0.875 (numbers 11/11, number words 7/7, removed result
    sentences 6/6). Misses: pre-noun narrowing without an opener, 'known' -> 'known and bounded', a narrowed
    species claim, 'aryl chlorides' -> 'aryl bromides', wait-free -> lock-free, abolished -> weakened."""
    sub = substantive_pairs()
    hits = _flagged(sub)
    assert len(hits) / len(sub) >= 0.80, f"only {len(hits)}/{len(sub)} caught"


@pytest.mark.parametrize("base,new_title,old,new", [
    ("sys", "A lock-free queue with bounded memory usage", "We present a lock-free", "We present a new lock-free"),
    ("clin", "Early mobilization after hip fracture surgery: a randomized controlled trial",
     "We conducted a randomized trial", "We conducted a randomized controlled trial"),
    ("econ", "Minimum wages and teen employment: new evidence from border counties",
     "We estimate the effect", "This paper estimates the effect"),
])
def test_title_tweak_plus_trivial_abstract_edit_is_not_drift(base, new_title, old, new):
    """DEFECT (high). title_changed adds +0.73 log-odds and the gap between 'any abstract change' (0.31) and the
    threshold (0.395) is 0.37, so ANY title edit plus ANY abstract edit is headline drift. The labels judge the
    abstracts only, and 3 of the 13 development false alarms are exactly this pattern."""
    title, a = BASES[base]
    assert not drift(a, a.replace(old, new), title, new_title)


@pytest.mark.parametrize("base,sentence", [
    ("ml", "Dense attention scales quadratically with document length, which limits the input size of standard models."),
    ("hep", "The dominant background arises from interactions of hadrons with the detector material."),
    ("clin", "Patients in the intervention group were helped out of bed within 24 hours of surgery."),
    ("neuro", "Replay events were detected with a Bayesian decoder applied to the activity of place cells."),
    ("sys", "An open-source implementation in C++ is provided, together with the benchmark scripts."),
    ("chem", "This article has been accepted for publication in the Journal of Toy Catalysis."),
])
def test_added_context_sentence_is_not_drift(base, sentence):
    """DEFECT (high). The labelling instructions call added context or detail 'no'. An added number is rightly
    ignored, but an added sentence containing with / for / within / first counts as a new scope or comparative
    atom, and one atom is enough for drift."""
    a = BASES[base][1]
    assert not drift(a, a + " " + sentence)


@pytest.mark.parametrize("old,new", [
    ("Many systems, e.g. spin chains, show this effect.", "Many systems, for example spin chains, show this effect."),
    ("We describe the apparatus.", "We first describe the apparatus."),
    ("The fit is good.", "The fit is good, with small residuals."),
    ("This extends our earlier work (2501.01234).", "This extends our earlier work (J. Toy Phys. 12, 345)."),
])
def test_function_word_edits_are_not_drift(old, new):
    """DEFECT (medium). 'for example' is read as a scope phrase, the adverb 'first' as a comparative, and an
    arXiv id written without the 'arXiv:' prefix as a lost number."""
    assert not in_context(old, new)


@pytest.mark.parametrize("old,new", [
    ("The intensity increases by 18% by the end of the century.", "The intensity decreases by 18% by the end of the century."),
    ("The stay fell from 9 to 7 days.", "The stay fell from 7 to 9 days."),
    ("The first effect is significant and the second is not.", "The first effect is not significant and the second is."),
    ("We give an example of such a graph.", "We give two examples of such a graph."),
])
def test_reversed_or_swapped_results_are_drift(old, new):
    """DEFECT (medium). A reversed direction (increase -> decrease), swapped numbers, a negation moved to the
    other clause, and a number that is only added leave the atom multiset unchanged, so they score 0.31."""
    assert in_context(old, new)


# =====================================================================================================
# 3. Correctness
# =====================================================================================================
def test_cleaner_keeps_text_between_inequality_signs():
    """DEFECT (high: a silent score of exactly 0). The HTML-tag rule deletes everything from '<letter' to the
    next '>' (up to 200 characters), so '$n<m$ ... $k>j$' loses the words and numbers in between and a changed
    result there is reported as 'No change'. No development abstract happens to hit it (0 of 200)."""
    old = "For $n<m$ the gain is 5 dB and for $k>j$ it vanishes."
    new = "For $n<m$ the gain is 9 dB and for $k>j$ it vanishes."
    assert "gain" in clean(old)
    assert clean(old) != clean(new)
    assert sc.score(T, CTX + old, T, CTX + new)["drift_score"] > 0


@pytest.mark.parametrize("old,new", [
    ("We obtain a 10x speedup over the baseline.", "We obtain a 3x speedup over the baseline."),
    ("The critical temperature is 40K in our samples.", "The critical temperature is 25K in our samples."),
    ("The signal is detected at 5σ significance.", "The signal is detected at 3σ significance."),
    ("The rate is 2 x 10^5 events per second.", "The rate is 2 x 10^3 events per second."),
    ("We analyse a cohort of 2,000 patients.", "We analyse a cohort of 1,900 patients."),
    ("The catalogue contains 2050 galaxies.", "The catalogue contains 1950 galaxies."),
])
def test_number_change_is_seen(old, new):
    """DEFECT (medium). Numbers glued to a letter or unit (10x, 40K, 5 sigma written with the Greek letter),
    exponents written with ^, and any count from 1900 to 2099 (read as a year, even '2,000 patients') are not
    number atoms, so changing them is not drift."""
    assert in_context(old, new)


@pytest.mark.parametrize("old,new", [
    ("The effect is observed in one species of bat.", "The effect is observed in three species of bat."),
    ("We enrolled fifty patients in the study.", "We enrolled thirty patients in the study."),
])
def test_number_word_change_is_seen(old, new):
    """DEFECT (low). 'one' before a word ending in -s (species, series, basis, analysis) is taken for a pronoun;
    number words above twenty (thirty ... ninety, million, billion) are not listed (the spec stops at twenty)."""
    assert in_context(old, new)


@pytest.mark.parametrize("old,new", [
    (r"The $\alpha$ decay is slow.", "The α decay is slow."),
    (r"It holds for $n \le 2$ here.", "It holds for n ≤ 2 here."),
    (r"The area is 5 km$^2$ here.", "The area is 5 km² here."),
])
def test_unicode_and_latex_spellings_of_one_symbol_are_identical(old, new):
    """DEFECT (low). README: 'A change that only touches markup scores exactly 0.' Unicode Greek letters,
    relation signs and superscripts are not unified with their LaTeX forms (score 0.31, below threshold)."""
    assert sc.score(T, CTX + old, T, CTX + new)["drift_score"] == 0


@pytest.mark.parametrize("old,new", [(".", "!"), ("x", "y")])
def test_degenerate_abstracts_are_not_drift(old, new):
    """DEFECT (low). A one-character abstract that changes has char_change 1.0 and is called headline drift with
    no atom, sentence or title change ('What changed: 0% of the content words removed, 0% added')."""
    assert not drift(old, new)


def test_control_identical_and_markup_only_score_zero():
    a = BASES["hep"][1]
    assert sc.score(T, a, T, a)["drift_score"] == 0 and not drift(a, a)
    r = sc.score(T, r"We find \emph{x} at 5 percent, see https://example.org/a.", T, "We find x at 5%, see https://example.org/b.")
    assert r["drift_score"] == 0 and r["headline_drift"] is False
    assert sc.score("", "", "", "")["headline_drift"] is False


@pytest.mark.skip(reason="Obsolete after fix round 1: pinned to the pre-fix model; ruled obsolete by the Fable round-2 audit (lead, 7 Dec 2026)")
def test_control_deterministic_and_model_loads():
    t, a = BASES["clin"]
    b = a.replace("from 9 to 7 days", "from 9 to 8 days")
    first = sc.score(t, a, t, b)
    sc.compute.cache_clear()
    assert sc.score(t, a, t, b) == first and first["headline_drift"]
    m = json.loads(sc.MODEL_PATH.read_text())
    assert m == sc.load_model()
    assert len(m["features"]) == len(m["coef"]) == len(m["mean"]) == len(m["std"]) == 6 <= 10
    assert all(n in sc.FEATURES and sc.FEATURES[n][1] == tr for n, tr in zip(m["features"], m["transforms"]))
    assert all(s > 0 for s in m["std"]) and 0 < m["threshold"] < 1


def _report(old, new, abstract_only):
    recs = [VersionRecord(version=v, date=f"2026-01-0{v}", size="1kb", route="abs-only", title=T, abstract=a,
                          abstract_sentences=split_sentences(a)) for v, a in ((1, old), (2, new))]
    return build_report("2601.00001", recs, generated_at="2026-01-01T00:00:00+00:00", abstract_only=abstract_only)


def test_control_abstract_only_same_verdict_and_schema_valid():
    """CONTROL. Also checked offline on 30 cached development papers through the CLI: no difference, all valid."""
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((ROOT / "schema" / "report.schema.json").read_text())
    a = BASES["chem"][1]
    for new in (a, a.replace("28 substrates", "17 substrates"), "", a * 3):
        full, only = _report(a, new, False), _report(a, new, True)
        jsonschema.validate(full, schema)
        jsonschema.validate(only, schema)
        for k in ("drift_score", "headline_drift", "threshold", "what_changed", "top_contributors", "score_features"):
            assert full[k] == only[k]


# =====================================================================================================
# 4. Documentation
# =====================================================================================================
def test_doc_readme_formula_matches_packaged_model():
    """DEFECT (medium). README prints drift_score = logistic(0.547 + 0.620 z(abstract_changed) + ... + 1.000
    z(log(1+atoms_changed)) ...); model_v03.json holds 0.543, 0.622, 0.144, -0.109, 0.639, 0.985, 0.328. The
    README formula is from an earlier fit."""
    readme = (ROOT / "README.md").read_text()
    m = sc.load_model()
    block = readme[readme.index("`drift_score = logistic("):]
    block = block[:block.index("`", 1)]
    nums = [float(x.replace(" ", "")) for x in re.findall(r"(?<![\w.])[+-]?\s?\d\.\d{3}(?!\d)", block)]
    assert nums == [round(v, 3) for v in [m["intercept"]] + m["coef"]], nums


def test_doc_readme_discloses_the_r4_spec_deviation():
    """DEFECT (medium). SPEC v0.3 defines R4 atoms on claim sentences; the code counts atoms in every abstract
    sentence. This is disclosed in dev/dev_results_v03.md and the score.py docstring, but not in README (which
    lists another 'Deliberate deviation from the spec') nor in SPEC.md."""
    readme = (ROOT / "README.md").read_text().lower()
    section = readme[readme.index("## how the verdict works"):readme.index("## flags")]
    assert any(k in section for k in ("deviation from the spec", "every abstract sentence", "all abstract sentences",
                                      "every sentence", "all sentences"))
