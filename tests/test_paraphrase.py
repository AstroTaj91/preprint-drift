"""Synthetic paraphrase suite (written for this repo; no real abstracts).

20 pairs keep every claim but reword / reorder / merge sentences; 10 pairs truly remove one claim sentence.
The newer full text is the newer abstract plus generic filler, so the old wording is NOT in the body.
"""

from preprint_drift.diff import compare
from preprint_drift.extract import VersionRecord, split_sentences

FILLER = " Section 1 introduces the setting. Section 2 gives the method. Section 3 lists the tables."


def rec(v, abstract):
    return VersionRecord(version=v, date="2026-01-01", size="1 KB", route="html", title="T",
                         abstract=abstract, abstract_sentences=split_sentences(abstract),
                         text=abstract + FILLER)


def drift(old, new):
    return any(f.severity == "high" for f in compare(rec(1, old), rec(2, new)))


# (older, newer): same claims, different wording
PARAPHRASES = [
    ("We measure the toy boson mass with a new calorimeter. The mass is 125 units. Calibration dominates the error.",
     "Using a new calorimeter we measure the mass of the toy boson. We find a mass of 125 units. The error is dominated by calibration."),
    ("We constrain the toy axion coupling with pulsar timing. No signal is seen. The bound is 3 times tighter than before.",
     "Pulsar timing constrains the toy axion coupling. We see no signal. The resulting bound is 3 times tighter than before."),
    ("Toy haloes are simulated at high resolution. They are triaxial. Their concentration falls with mass.",
     "We simulate toy haloes at high resolution, and they are triaxial. Halo concentration falls with mass."),
    ("We derive a closed form toy partition function. It matches the low temperature series.",
     "A closed-form toy partition function is derived, and it matches the low-temperature series."),
    ("A graph network predicts toy contact maps. Precision reaches 90%. Training takes 2 days.",
     "We train a graph network for 2 days to predict toy contact maps, reaching 90% precision."),
    ("We model the toy solar wind kinetically. Proton heating is anisotropic. Electron heating is small.",
     "The toy solar wind is modelled kinetically, giving anisotropic proton heating and small electron heating."),
    ("We prove a sharp toy spectral gap bound. Regular graphs attain it. Mixing time applications follow.",
     "A sharp bound on the toy spectral gap is proved and is attained by regular graphs. Applications to mixing time follow."),
    ("A toy transit is detected in archival photometry. The radius is 1.4 Earth radii. The period is 3.2 days.",
     "We detect a toy transit in archival photometry, with a radius of 1.4 Earth radii and a period of 3.2 days."),
    ("We estimate toy surface code thresholds under biased noise. The threshold reaches 4%.",
     "Under biased noise we estimate thresholds for a toy surface code. The threshold reaches 4%."),
    ("We analyse 1,200 toy supernovae. Residuals show no trend with host mass.",
     "We analyse 1200 toy supernovae and find that residuals show no trend with host mass."),
    ("Toy turbulence spectra come from direct simulation. The inertial range has index -5/3.",
     "Direct simulation gives toy turbulence spectra, whose inertial range has index -5/3."),
    ("We fit the toy rotation curve at $z = 2$. The core radius is 3 kpc.",
     "The toy rotation curve at $z=2$ is fitted, and the core radius is 3 kpc."),
    ("We benchmark toy sorting algorithms. Merge sort wins on large arrays. Insertion sort wins below 50 elements.",
     "Toy sorting algorithms are benchmarked: merge sort wins on large arrays, insertion sort below 50 elements."),
    ("We compute the toy one loop amplitude. It is infrared finite. The soft limit matches the known theorem.",
     "The toy one-loop amplitude is computed and shown to be infrared finite, with a soft limit matching the known theorem."),
    ("The toy glacier retreated by 2 km. Melt correlates with summer temperature.",
     "Melt correlates with summer temperature, and the toy glacier retreated by 2 km."),
    ("We characterise toy qubit noise. Coherence exceeds 100 microseconds. Flux noise dominates dephasing.",
     "Toy qubit noise is characterised: coherence exceeds 100 microseconds and flux noise dominates dephasing."),
    ("We solve a toy opinion model exactly. Consensus fails when stubborn agents disagree.",
     "A toy opinion model is solved exactly. When stubborn agents disagree, consensus fails."),
    ("We estimate the toy reproduction number from case counts. It is 2.5 early on.",
     "From case counts we estimate the toy reproduction number, which is 2.5 early on."),
    ("We search toy pulsar data for periodic signals. None appear above 5 sigma.",
     "Toy pulsar data are searched for periodic signals, and none appear above 5 sigma."),
    ("We image the toy nebula in infrared. Dust lanes are resolved. Star formation is clustered.",
     "The toy nebula is imaged in the infrared, resolving dust lanes. Star formation is clustered."),
]

# (older, newer): one claim sentence is truly gone (the first sentence is kept in each)
REMOVALS = [
    ("We study toy boson decays. We find a closed form toy width. The result matches lattice data.",
     "We study toy boson decays. The result matches lattice data."),
    ("We model toy glaciers. Melt rates double under warming. Retreat is measured at 2 km.",
     "We model toy glaciers. Retreat is measured at 2 km."),
    ("A toy survey covers 500 galaxies. Dark matter fractions are constant. Spin alignment is absent.",
     "A toy survey covers 500 galaxies. Spin alignment is absent."),
    ("We train a toy network on molecules. Accuracy reaches 97%. Quantum corrections are negligible.",
     "We train a toy network on molecules. Accuracy reaches 97%."),
    ("Toy plasma jets are simulated. Magnetic reconnection heats electrons. Turbulence is suppressed.",
     "Toy plasma jets are simulated. Turbulence is suppressed."),
    ("We analyse toy tree ring records. Volcanic cooling appears in 1816. Growth recovers within decades.",
     "We analyse toy tree ring records. Growth recovers within decades."),
    ("We prove a toy theorem on lattices. Counterexamples exist in dimension seven. Applications to coding follow.",
     "We prove a toy theorem on lattices. Applications to coding follow."),
    ("We sequence toy yeast strains. Mitochondrial deletions cause respiratory failure. Growth rates differ.",
     "We sequence toy yeast strains. Growth rates differ."),
    ("A toy telescope array observes pulsars. Timing residuals reveal a gravitational wave background. Noise is red.",
     "A toy telescope array observes pulsars. Noise is red."),
    ("We simulate toy supernova remnants. Cosmic ray acceleration reaches petaelectronvolt energies. Shocks are oblique.",
     "We simulate toy supernova remnants. Shocks are oblique."),
]


def test_paraphrases_rarely_flag_headline_drift():
    false_alarms = [i for i, (o, n) in enumerate(PARAPHRASES) if drift(o, n)]
    assert len(PARAPHRASES) == 20
    assert 20 - len(false_alarms) >= 18, f"headline_drift on paraphrase pairs {false_alarms}"


def test_true_removals_are_flagged():
    missed = [i for i, (o, n) in enumerate(REMOVALS) if not drift(o, n)]
    assert len(REMOVALS) == 10
    assert 10 - len(missed) >= 9, f"removals not flagged: {missed}"
