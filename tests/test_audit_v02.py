"""Independent audit of preprint-drift v0.2.0 (commit 9903959). Auditor did not build the tool.

All text is invented; no network. Tests in the DEFECTS section are expected to FAIL on 9903959: each one is
a defect claimed in the audit report. Tests in the STRESS and SANITY sections pass and record measured rates.
Records are built directly (abs-only route unless a body is given), so only abstract-level flags can be high.
"""

import json
from pathlib import Path

import pytest

from preprint_drift import diff
from preprint_drift.extract import VersionRecord, split_sentences
from preprint_drift.report import build_report

HIGH = "high"
CTX = "We study a toy model of the process. "


def _rec(v, abstract, route="abs-only", body=""):
    return VersionRecord(version=v, date=f"2026-01-0{v}", size="10kb", route=route, title="T", abstract=abstract,
                         abstract_sentences=split_sentences(abstract), text=body)


def report(old, new, route="abs-only", body_old="", body_new=""):
    return build_report("2601.00001", [_rec(1, old, route, body_old), _rec(2, new, route, body_new)],
                        generated_at="2026-01-01T00:00:00+00:00")


def high_codes(old, new, **kw):
    return sorted({f["code"] for f in report(old, new, **kw)["first_to_latest"]["flags"] if f["severity"] == HIGH})


# ==========================================================================
# STRESS CORPUS (written before any tool run on it; nothing was removed afterwards)
# ==========================================================================
BENIGN = [
# ---- reordering
("B01", "We study the thermal conductivity of a two-dimensional Heisenberg antiferromagnet on the kagome lattice. Using tensor network simulations, we show that the conductivity scales linearly with temperature below the spin gap. Our results agree with recent measurements on herbertsmithite.",
        "We study the thermal conductivity of a two-dimensional Heisenberg antiferromagnet on the kagome lattice. Our results agree with recent measurements on herbertsmithite. Using tensor network simulations, we show that the conductivity scales linearly with temperature below the spin gap."),
("B02", "We prove that every compact hyperbolic surface of genus at least two admits a filling pair of closed geodesics. The proof uses a counting argument for intersection numbers.",
        "Using a counting argument for intersection numbers, we prove that every compact hyperbolic surface of genus at least two admits a filling pair of closed geodesics."),
("B03", "We introduce a caching scheme for transformer inference that reuses attention maps across decoding steps. On three translation benchmarks, the scheme reduces latency by 31% without loss in translation quality. Code is available online.",
        "We introduce a caching scheme for transformer inference that reuses attention maps across decoding steps. The scheme reduces latency by 31% on three translation benchmarks without loss in translation quality. Code is available online."),
("B04", "Seed dispersal by ants is common in temperate forests. We tracked 640 seeds of two violet species over three seasons. We find that ants moved 72% of seeds within one day, and that dispersal distance did not differ between species.",
        "Seed dispersal by ants is common in temperate forests. Over three seasons, we tracked 640 seeds of two violet species. We find that dispersal distance did not differ between species, and that ants moved 72% of seeds within one day."),
("B05", "We derive a concentration inequality for sums of weakly dependent random matrices. As an application, we obtain sharp bounds for the sample covariance of a stationary time series. Simulations confirm the theory.",
        "We derive a concentration inequality for sums of weakly dependent random matrices. Simulations confirm the theory. As an application, we obtain sharp bounds for the sample covariance of a stationary time series."),
("B06", "In this paper we measure the muon flux at a depth of 1400 m in a salt mine. The measured flux is 3.1 per square metre per day, in agreement with simulations. The detector consists of four scintillator panels.",
        "The detector consists of four scintillator panels. In this paper we measure the muon flux at a depth of 1400 m in a salt mine. The measured flux is 3.1 per square metre per day, in agreement with simulations."),
# ---- added context
("B07", "We sequenced the gut microbiome of 212 wild house mice across four islands. We find that island of origin explains 18% of the variance in community composition. Host genotype explains a further 6%.",
        "The factors that shape gut microbial communities in wild mammals remain poorly understood. We sequenced the gut microbiome of 212 wild house mice across four islands. We find that island of origin explains 18% of the variance in community composition. Host genotype explains a further 6%."),
("B08", "We propose a permutation test for conditional independence in high dimensions. We show that the test controls the type I error under mild moment conditions. Experiments on gene expression data illustrate its power.",
        "We propose a permutation test for conditional independence in high dimensions. We show that the test controls the type I error under mild moment conditions. Experiments on gene expression data illustrate its power. An R package implementing the test is available from the authors."),
("B09", "We compute the optical conductivity of a moire superlattice in the flat-band regime. We find a sharp absorption peak at 12 meV that originates from interband transitions.",
        "This work is motivated by recent infrared experiments on layered heterostructures. We compute the optical conductivity of a moire superlattice in the flat-band regime. We find a sharp absorption peak at 12 meV that originates from interband transitions."),
("B10", "We show that the chromatic number of the Kneser-type graphs studied here grows logarithmically in the number of vertices. The argument is topological.",
        "We show that the chromatic number of the Kneser-type graphs studied here grows logarithmically in the number of vertices. The argument is topological. Colouring problems of this kind go back to the 1970s and have many applications in combinatorics."),
("B11", "We present a benchmark for code summarisation in low-resource programming languages. Fine-tuned models achieve a ROUGE score of 41.2 on the benchmark, well below human performance.",
        "We present a benchmark for code summarisation in low-resource programming languages. The benchmark was collected from public repositories and manually cleaned by three annotators. Fine-tuned models achieve a ROUGE score of 41.2 on the benchmark, well below human performance."),
("B12", "We recorded from 340 neurons in the mouse auditory cortex during a tone discrimination task. We find that 45% of neurons encode the upcoming choice before the stimulus ends.",
        "Decisions about sounds unfold over hundreds of milliseconds. How sensory cortex contributes to them is debated. We recorded from 340 neurons in the mouse auditory cortex during a tone discrimination task. We find that 45% of neurons encode the upcoming choice before the stimulus ends."),
# ---- synonyms
("B13", "We show that spin waves in thin ferrite films can be excited with microwave pulses of 2 ns. We utilize a coplanar waveguide to detect them.",
        "We demonstrate that spin waves in thin ferrite films can be excited by microwave pulses of 2 ns. We use a coplanar waveguide to detect them."),
("B14", "We present a method for clustering big graphs in near-linear time. The method finds communities whose quality matches that of spectral clustering on 12 benchmark networks.",
        "We present an approach for clustering large graphs in near-linear time. The approach finds communities whose quality matches that of spectral clustering on 12 benchmark networks."),
("B15", "We propose a novel algorithm for sparse phase retrieval. We prove that it recovers the signal from a number of measurements that is linear in the sparsity.",
        "We introduce a new algorithm for sparse phase retrieval. We prove that it recovers the signal from a number of measurements which is linear in the sparsity."),
("B16", "We examine the stability of travelling waves in a reaction-diffusion system with delay. We obtain an explicit formula for the critical wave speed.",
        "We investigate the stability of travelling waves in a reaction-diffusion system with delay. We derive an explicit formula for the critical wave speed."),
("B17", "Our model significantly outperforms existing baselines on protein function prediction. It also needs less training data.",
        "Our model substantially outperforms previous baselines on protein function prediction. It also requires less training data."),
("B18", "We prove that all finite simple groups of Lie type of rank at least three satisfy the conjecture. The proof relies on the classification.",
        "We prove that every finite simple group of Lie type of rank at least three satisfies the conjecture. The proof depends on the classification."),
("B19", "This study demonstrates that drought lowers nectar production in alpine meadows. Employing a field experiment with 48 plots, we find a 27% decline in nectar volume.",
        "This study shows that drought reduces nectar production in alpine meadows. Using a field experiment with 48 plots, we find a 27% decline in nectar volume."),
# ---- added detail that keeps every claim
("B20", "We measure the Hall coefficient of thin bismuth films. We find that it changes sign at a thickness of 40 nm.",
        "We measure the Hall coefficient of thin bismuth films grown by molecular beam epitaxy. We find that it changes sign at a thickness of 40 nm."),
("B21", "We train a convolutional network on 50,000 labelled histology images. The network achieves an accuracy of 94% in detecting tumour tissue.",
        "We train a convolutional network (a residual architecture with 50 layers) on 50,000 labelled histology images. The network achieves an accuracy of 94% in detecting tumour tissue."),
("B22", "We prove the divisibility conjecture for all primes congruent to 1 modulo 4. Our method is elementary.",
        "We prove the divisibility conjecture for all primes congruent to 1 modulo 4, which settles a question raised in an earlier survey. Our method is elementary."),
("B23", "Knockout mice showed reduced bone density at 12 weeks. We conclude that the gene is required for normal bone formation.",
        "Knockout mice showed reduced bone density at 12 weeks, as measured by micro-computed tomography. We conclude that the gene is required for normal bone formation."),
("B24", "We study a kernel estimator of the spectral density. We show that the estimator is consistent and asymptotically normal.",
        "We study a kernel estimator of the spectral density. We show that the estimator is consistent and asymptotically normal, with an asymptotic variance that we give in closed form."),
("B25", "We report a detection of the molecular line in the disc around a young star. The line traces gas at radii of 30 to 80 au.",
        "We report a detection of the molecular line, at a significance of 6 sigma, in the disc around a young star. The line traces gas at radii of 30 to 80 au."),
("B26", "We evaluate the defence on two image datasets. We find that it lowers the attack success rate from 88% to 9%.",
        "We evaluate the defence on two image datasets, one of natural photographs and one of handwritten digits. We find that it lowers the attack success rate from 88% to 9%."),
# ---- grammar and typo fixes
("B27", "We present a efficient solver for the shallow water equations on the sphere. The solver recieves its inputs from a reanalysis product and conserve mass to machine precision.",
        "We present an efficient solver for the shallow water equations on the sphere. The solver receives its inputs from a reanalysis product and conserves mass to machine precision."),
("B28", "We showed that the mixing time of the chain are polynomial in the size of the graph. This result extend earlier work on trees.",
        "We show that the mixing time of the chain is polynomial in the size of the graph. This result extends earlier work on trees."),
("B29", "We study non linear oscillations of a gas bubble in a viscous liquid. Using a multiple scale expansion we derive an amplitude equation and find that damping is dominated by viscosity.",
        "We study nonlinear oscillations of a gas bubble in a viscous liquid. Using a multiple-scale expansion, we derive an amplitude equation and find that damping is dominated by viscosity."),
("B30", "The data is collected from 31 hospitals which take part in the registry. We find that readmission rates is lower in hospitals which use the checklist.",
        "The data are collected from 31 hospitals that take part in the registry. We find that readmission rates are lower in hospitals that use the checklist."),
("B31", "We study behaviour of colloidal particles near a charged wall. We find that particles form a ordered layer at distance of 200 nm from wall.",
        "We study the behavior of colloidal particles near a charged wall. We find that the particles form an ordered layer at a distance of 200 nm from the wall."),
("B32", "We construct a family of quasi-periodic solutions of the nonlinear wave equation on the torus and we show that these solutions are linearly stable for a set of frequencies of full measure.",
        "We construct a family of quasi-periodic solutions of the nonlinear wave equation on the torus. We show that these solutions are linearly stable for a set of frequencies of full measure."),
# ---- descriptive "with X"
("B33", "We present a spectrometer for terahertz imaging. We show that it resolves features of 50 micrometres.",
        "We present a spectrometer with a compact footprint for terahertz imaging. We show that it resolves features of 50 micrometres."),
("B34", "We simulate mergers of disc galaxies and find that bars form in 60% of the remnants.",
        "We simulate mergers of disc galaxies with a smoothed-particle hydrodynamics code and find that bars form in 60% of the remnants."),
("B35", "We analyse survival data from 1,900 patients and find that early treatment lowers the hazard of relapse by 22%.",
        "We analyse survival data from 1,900 patients with a Bayesian hierarchical model and find that early treatment lowers the hazard of relapse by 22%."),
("B36", "We fit the light curves of 85 supernovae and obtain a Hubble diagram with a scatter of 0.14 mag.",
        "We fit the light curves of 85 supernovae with standard templates and obtain a Hubble diagram with a scatter of 0.14 mag."),
("B37", "We compute the mass spectrum of the lightest glueballs. We find that the scalar state is the lightest.",
        "We compute the mass spectrum of the lightest glueballs and compare it with earlier lattice calculations. We find that the scalar state is the lightest."),
("B38", "Root tips were imaged every 10 minutes for two days. We find that cell division peaks at dawn.",
        "Root tips were imaged with a light-sheet microscope every 10 minutes for two days. We find that cell division peaks at dawn."),
# ---- lists extended
("B39", "We evaluate our pruning method on ImageNet and CIFAR-10. We show that it removes 80% of the weights with no loss in accuracy.",
        "We evaluate our pruning method on ImageNet, CIFAR-10 and Places365. We show that it removes 80% of the weights with no loss in accuracy."),
("B40", "We find that the peptide extends lifespan in mice and rats. The effect depends on diet.",
        "We find that the peptide extends lifespan in mice, rats and zebrafish. The effect depends on diet."),
("B41", "We derive debiased confidence intervals for linear and logistic regression. We show that they have correct coverage in high dimensions.",
        "We derive debiased confidence intervals for linear, logistic and Poisson regression. We show that they have correct coverage in high dimensions."),
("B42", "We prove that the regularity estimate holds in dimensions two and three. The proof is based on a monotonicity formula.",
        "We prove that the regularity estimate holds in dimensions two, three and four. The proof is based on a monotonicity formula."),
("B43", "We measure the work function of copper and silver films. We find that it rises with film thickness.",
        "We measure the work function of copper, silver and gold films. We find that it rises with film thickness."),
("B44", "We show that the lifting property holds for groups or rings. Several examples are given.",
        "We show that the lifting property holds for groups, rings or modules. Several examples are given."),
]

SUBSTANTIVE = [
# ---- scope narrowed
("S01", "scope", "We prove that the edge-colouring bound holds for all graphs of maximum degree at least five. The proof is constructive.",
        "We prove that the edge-colouring bound holds for all planar graphs of maximum degree at least five. The proof is constructive."),
("S02", "scope", "We study a stochastic gradient method for matrix factorisation. We show that the method converges to a global minimum.",
        "We study a stochastic gradient method for matrix factorisation. We show that the method converges to a global minimum provided that the step size is sufficiently small and the initial point is close to the solution."),
("S03", "scope", "We report a randomised trial of the drug in 2,400 patients with heart failure. We find that the drug reduces mortality in patients with heart failure.",
        "We report a randomised trial of the drug in 2,400 patients with heart failure. We find that the drug reduces mortality in patients younger than 60 years with heart failure."),
("S04", "scope", "We analyse the generalisation error of deep networks. We show that the bound holds for Lipschitz losses.",
        "We analyse the generalisation error of deep networks. We show that the bound holds only for convex Lipschitz losses."),
("S05", "scope", "We grow thin films of a nickelate compound. We find that superconductivity persists in films down to a thickness of 4 nm.",
        "We grow thin films of a nickelate compound. We find that superconductivity persists in films down to a thickness of 4 nm when the substrate applies compressive strain."),
# ---- alternative dropped
("S06", "alternative", "We profile immune cells after infection. We find that the receptor is required for memory formation in mice and humans.",
        "We profile immune cells after infection. We find that the receptor is required for memory formation in mice."),
("S07", "alternative", "We study transport in a one-dimensional lattice gas. We show that the conductance is quantised for bosons or fermions.",
        "We study transport in a one-dimensional lattice gas. We show that the conductance is quantised for bosons."),
("S08", "alternative", "We redesign the storage layer of a key-value store. Our design improves throughput, latency and memory use on standard workloads.",
        "We redesign the storage layer of a key-value store. Our design improves throughput and latency on standard workloads."),
("S09", "alternative", "We consider robust mean estimation. We prove that the estimator attains the minimax rate under Gaussian or heavy-tailed noise.",
        "We consider robust mean estimation. We prove that the estimator attains the minimax rate under Gaussian noise."),
# ---- quantifier removed
("S10", "quantifier", "We study closed Riemannian manifolds of positive curvature. We prove that every such manifold admits a metric with the pinching property.",
        "We study closed Riemannian manifolds of positive curvature. We prove that such manifolds of dimension three admit a metric with the pinching property."),
("S11", "quantifier", "We test a scheduling policy on a production cluster. We find that the policy always meets the deadline of interactive jobs.",
        "We test a scheduling policy on a production cluster. We find that the policy meets the deadline of interactive jobs in most runs."),
("S12", "quantifier", "We survey 90 coral reefs. We find that all reefs recovered within five years of bleaching.",
        "We survey 90 coral reefs. We find that most reefs recovered within five years of bleaching."),
("S13", "quantifier", "We study a convex relaxation of the clustering problem. We show that the relaxation has a unique solution, which is optimal.",
        "We study a convex relaxation of the clustering problem. We show that the relaxation has a solution, which is near-optimal."),
# ---- hedge added
("S14", "hedge", "We analyse a cohort of 12,000 adults. We find that night-shift work causes an increase in blood pressure.",
        "We analyse a cohort of 12,000 adults. We find that night-shift work may cause an increase in blood pressure."),
("S15", "hedge", "We model the radio emission of the source. We conclude that a precessing jet is the origin of the periodicity.",
        "We model the radio emission of the source. We conclude that a precessing jet is possibly the origin of the periodicity."),
("S16", "hedge", "We study the zeros of a family of L-functions. We prove that the zeros are simple.",
        "We study the zeros of a family of L-functions. We give numerical evidence which suggests that the zeros are simple."),
("S17", "hedge", "We simulate the collapse of a rotating core. We find that magnetic braking explains the low spin of the remnant.",
        "We simulate the collapse of a rotating core. We find that magnetic braking could explain the low spin of the remnant."),
# ---- number changed
("S18", "number", "We introduce a compression scheme for language models. The scheme reduces memory use by 31% at equal accuracy.",
        "We introduce a compression scheme for language models. The scheme reduces memory use by 13% at equal accuracy."),
("S19", "number", "We search for a resonance in the dimuon spectrum. We observe an excess with a significance of 5.2 sigma.",
        "We search for a resonance in the dimuon spectrum. We observe an excess with a significance of 3.1 sigma."),
("S20", "number", "We surveyed 212 households in the district. Vaccine uptake was 64% among children under five.",
        "We surveyed 112 households in the district. Vaccine uptake was 46% among children under five."),
("S21", "number", "We study the roughness of a growing interface. We find a growth exponent of 0.50, as predicted by the linear theory.",
        "We study the roughness of a growing interface. We find a growth exponent of 0.43, below the value predicted by the linear theory."),
("S22", "number", "We present a solver for sparse linear systems. The solver is three orders of magnitude faster than direct methods.",
        "We present a solver for sparse linear systems. The solver is two orders of magnitude faster than direct methods."),
# ---- sentence removed
("S23", "removed", "We study the phase diagram of a frustrated magnet. We find a spin liquid phase at intermediate coupling. We also show that the transition to the ordered phase is first order.",
        "We study the phase diagram of a frustrated magnet. We find a spin liquid phase at intermediate coupling."),
("S24", "removed", "We propose an estimator for causal effects under interference. We prove that the estimator is unbiased. In an application to a vaccination campaign, the estimated spillover effect is twice the direct effect.",
        "We propose an estimator for causal effects under interference. We prove that the estimator is unbiased."),
("S25", "removed", "We describe a new species of cave beetle. Genetic data place it in a lineage that diverged eight million years ago. The species is the first eyeless member of its family found north of the Alps.",
        "We describe a new species of cave beetle. Genetic data place it in a lineage that diverged eight million years ago."),
("S26", "removed", "We design a consensus protocol for permissioned ledgers. The protocol tolerates one third of faulty nodes. It commits transactions in two message rounds, which we prove is optimal.",
        "We design a consensus protocol for permissioned ledgers. The protocol tolerates one third of faulty nodes."),
]


def test_stress_corpus_sizes():
    assert len(BENIGN) >= 40 and len(SUBSTANTIVE) >= 25


def test_stress_false_alarm_rate_abstract_only():
    """Measured on 9903959: 4/44 = 0.09 (B34, B35, B36, B37: descriptive 'with <method>' phrases)."""
    fa = [i for i, o, n in BENIGN if high_codes(o, n)]
    assert len(fa) / len(BENIGN) <= 0.20, fa


def test_stress_recall_abstract_only():
    """Measured on 9903959: 21/26 = 0.81 (misses S02, S03, S08, S16, S22)."""
    miss = [i for i, _, o, n in SUBSTANTIVE if not high_codes(o, n)]
    assert 1 - len(miss) / len(SUBSTANTIVE) >= 0.80, miss


# ==========================================================================
# SANITY (pass)
# ==========================================================================
def test_identical_abstracts_give_no_flags():
    for text in ("", "We show X.", BENIGN[0][1], "We prove that $\\mathcal{M}_g$ is connected for $g \\geq 2$."):
        r = report(text, text)   # FULLTEXT_UNAVAILABLE (info) is expected for the abs-only test records
        assert [f for f in r["first_to_latest"]["flags"] if f["severity"] != "info"] == []
        assert r["headline_drift"] is False and r["drift_score"] == 0


def test_same_input_twice_gives_identical_report():
    for _, _, o, n in SUBSTANTIVE[:8]:
        assert json.dumps(report(o, n), sort_keys=True) == json.dumps(report(o, n), sort_keys=True)


def test_reports_validate_against_schema():
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((Path(__file__).parent.parent / "schema" / "report.schema.json").read_text())
    for _, _, o, n in SUBSTANTIVE:
        jsonschema.validate(report(o, n, route="html", body_old=o, body_new=n), schema)


def test_non_claim_sentence_is_medium_and_claim_sentence_high():
    old, new = "The bound holds for all graphs.", "The bound holds for all planar graphs."
    assert high_codes(old, new) == []
    assert high_codes("We show that the bound holds for all graphs.",
                      "We show that the bound holds for all planar graphs.") == ["ABSTRACT_SCOPE_NARROWED"]


# ==========================================================================
# DEFECTS (each test fails on 9903959)
# ==========================================================================
# ---- recall
def test_long_restricting_clause_on_claim_sentence_is_high():
    """HIGH (recall). SPEC v0.2: new flags are 'HIGH in a claim sentence', also for restructured pairs. The
    builder's loose-pair cap makes a narrowing MEDIUM exactly when the added restriction is long (S02)."""
    old = CTX + "We show that the method converges to a global minimum."
    new = CTX + ("We show that the method converges to a global minimum provided that the step size is "
                 "sufficiently small and the initial point is close to the solution.")
    assert "ABSTRACT_SCOPE_NARROWED" in high_codes(old, new)


def test_number_after_latex_command_is_seen():
    """MEDIUM (recall). Numbers that follow a LaTeX command inside math (\\approx 0.5, \\geq 2, \\le 10,
    \\sim 40) are invisible to _numbers, so changing them never gives NUMBER_CHANGED."""
    assert "0.5" in diff._numbers("the ratio is $r \\approx 0.5$")
    assert "NUMBER_CHANGED" in high_codes(CTX + "We find that the ratio is $r \\approx 0.5$ at late times.",
                                          CTX + "We find that the ratio is $r \\approx 0.7$ at late times.")


def test_spec_strength_phrase_the_first_is_detected():
    """LOW (recall). SPEC lists "the first"; the code only knows is/are/present/report the first."""
    assert "ABSTRACT_CLAIM_WEAKENED" in high_codes(CTX + "We give the first proof of the gap conjecture.",
                                                   CTX + "We give a proof of the gap conjecture.")


# ---- false alarms from the v0.2 word rules
@pytest.mark.parametrize("old,new", [
    ("We simulate mergers of disc galaxies and find that bars form in 60% of the remnants.",
     "We simulate mergers of disc galaxies with a particle hydrodynamics code and find that bars form in 60% "
     "of the remnants."),
    ("We fit the light curves of 85 supernovae and obtain a Hubble diagram with a scatter of 0.14 mag.",
     "We fit the light curves of 85 supernovae with standard templates and obtain a Hubble diagram with a "
     "scatter of 0.14 mag."),
    ("We compute the mass spectrum of the lightest glueballs.",
     "We compute the mass spectrum of the lightest glueballs and compare it with earlier lattice calculations."),
])
def test_descriptive_with_phrase_is_not_high(old, new):
    """HIGH (false alarm). 'with <method/tool>' and 'compare with' describe; they do not restrict a claim."""
    assert high_codes(CTX + old, CTX + new) == []


@pytest.mark.parametrize("adj,noun_phrase", [("public", "datasets"), ("popular", "Adam optimiser"),
                                             ("widely used", "benchmark"), ("classical", "Sobolev inequality")])
def test_descriptive_adjective_is_not_high(adj, noun_phrase):
    """HIGH (false alarm). Any non-listed adjective inserted before a kept noun is a HIGH 'scope narrowed'."""
    old = CTX + f"We show that the method fails on the {noun_phrase}."
    new = CTX + f"We show that the method fails on the {adj} {noun_phrase}."
    assert high_codes(old, new) == []


def test_month_may_is_not_a_hedge():
    """MEDIUM (false alarm). Case is folded before the hedge lookup, so the month May is the hedge 'may'."""
    old = CTX + "We show that the outbreak peaked in spring, using case counts collected in 2021."
    new = CTX + "We show that the outbreak peaked in spring, using case counts collected in May 2021."
    assert high_codes(old, new) == []


@pytest.mark.parametrize("old,new", [
    ("We prove that the iterates converge to the minimiser.",
     "We prove that the iterates converge almost surely to the minimiser."),          # technical term
    ("We show that the algorithm runs in near-linear time.", "We show that the algorithm runs in nearly linear time."),
    ("We find that about 40% of the cells divide.", "We find that approximately 40% of the cells divide."),
])
def test_hedge_synonym_or_technical_term_is_not_weakening(old, new):
    """MEDIUM (false alarm). 'almost'/'nearly' were added after dev misses; they also fire on set phrases."""
    assert high_codes(CTX + old, CTX + new) == []


@pytest.mark.parametrize("old,new", [
    ("We find that the two layers repel each other at short range.",
     "We find that the two layers repel one another at short range."),
    ("We show that the solution is stable in general relativity.",
     "We show that the solution is stable in Einstein gravity."),
    ("We show that the bound does not depend on any tuning parameters.",
     "We show that the bound does not depend on tuning parameters."),
    ("We find that the effect is present in all cases.", "We find that the effect is present in both cases."),
])
def test_strength_word_in_idiom_or_term_is_not_weakening(old, new):
    """MEDIUM (false alarm). Strength words are matched as bare tokens, whatever phrase they sit in."""
    assert high_codes(CTX + old, CTX + new) == []


@pytest.mark.parametrize("old,new", [
    ("We show that simulations and observations agree on the slope.",
     "We show that simulations and observational data agree on the slope."),
    ("We prove that the rate is optimal.", "We prove the optimality of the rate."),
    ("We show that the model is exactly solvable.", "We show that the model admits an exact solution."),
])
def test_morphological_variant_is_not_a_loss(old, new):
    """MEDIUM (false alarm). The light stemmer does not join observation/observational, optimal/optimality,
    exactly/exact, so a paraphrase reads as a dropped alternative or a lost strength word."""
    assert high_codes(CTX + old, CTX + new) == []


def test_in_the_case_of_paraphrase_is_not_high():
    """LOW (false alarm). 'for X' -> 'in the case of X' says the same thing."""
    assert high_codes(CTX + "We prove that the bound holds for abelian groups.",
                      CTX + "We prove that the bound holds in the case of abelian groups.") == []


def test_where_definition_without_comma_is_not_high():
    """LOW (false alarm). A symbol definition is only recognised as non-restrictive after a comma."""
    assert high_codes(CTX + "We show that the rate is $O(1/n)$.",
                      CTX + "We show that the rate is $O(1/n)$ where $n$ is the sample size.") == []


# ---- false alarms from older rules that v0.2 kept
def test_double_hyphen_range_is_not_a_number_change():
    """MEDIUM (false alarm). '3-5%' -> '3--5%' (LaTeX en dash) is read as 5 -> -5: NUMBER_CHANGED high."""
    assert high_codes(CTX + "We find gains of 3-5% on both tasks.", CTX + "We find gains of 3--5% on both tasks.") == []


@pytest.mark.parametrize("old,new,body", [
    ("We show that the solver recieves inputs correctly.", "We show that the solver receives inputs correctly.",
     "Introduction. The solver receives inputs from a product. We show that it receives them correctly."),
    ("We study non linear oscillations of a gas bubble.", "We study nonlinear oscillations of a gas bubble.",
     "Introduction. We study nonlinear oscillations of a bubble. The nonlinear oscillations are damped."),
])
def test_typo_or_hyphenation_fix_is_not_a_high_term_drop(old, new, body):
    """MEDIUM (false alarm). Same HTML route, body unchanged and correctly spelt: the misspelt abstract word is
    'gone from abstract and body', so HEADLINE_TERM_DROPPED is HIGH for a pure typo fix."""
    assert high_codes(CTX + old, CTX + new, route="html", body_old=body, body_new=body) == []
