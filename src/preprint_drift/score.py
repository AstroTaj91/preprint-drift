"""v0.3 multi-resolution drift score (SPEC "Spec amendment v0.3").

The verdict reads the first -> latest change at five resolutions, all on cleaned text (clean.py):
  R1 character  1 - SequenceMatcher ratio of the cleaned abstracts (autojunk off)
  R2 word       share of content-word stems removed and/or added (multisets, stop words dropped)
  R3 sentence   older sentences with no match (and those whose content words are also gone from the newer
                abstract: "lost"), newer sentences with no match, claim sentences whose content changed
  R4 atoms      claim atoms (atoms.py) of every abstract sentence: atoms removed/added/changed, and whether an
                older number is gone. (The spec said "claim sentences"; on the development papers that missed
                number changes in result sentences without a claim cue, e.g. "we forecast 5.8%". The
                claim-sentence version is still computed as claim_atoms_* for comparison.)
  R5 title      title changed (cleaned ratio < 0.98), title content words dropped
and combines them with one fitted logistic regression (coefficients in model_v03.json, fitted by
dev/fit_v03.py). It uses only titles and abstracts, so --abstract-only gives the same score.

drift_score = logistic(intercept + sum_i coef_i * (T(x_i) - mean_i) / std_i), where T is log(1 + x) for counts.
Identical cleaned abstracts and titles always give drift_score 0. headline_drift = drift_score >= threshold.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

from .atoms import atom_diff, sentence_atoms
from .claims import STOP, is_claim
from .clean import clean, clean_sentences
from .diff import COVERAGE_MIN, content_coverage, content_stems, match_sentences
from .extract import stem

MODEL_PATH = Path(__file__).with_name("model_v03.json")
TITLE_CHANGED_BELOW = 0.98

# name -> (resolution, transform, plain-English description)
FEATURES = {
    "abstract_changed": ("R1", "none", "the cleaned abstract changed at all (not only the title)"),
    "char_change": ("R1", "none", "share of characters changed in the abstract"),
    "word_change": ("R2", "none", "share of content words added or removed"),
    "word_removed": ("R2", "none", "share of the older abstract's content words that are gone"),
    "word_added": ("R2", "none", "share of the newer abstract's content words that are new"),
    "sent_removed": ("R3", "log1p", "older abstract sentences with no match"),
    "sent_lost": ("R3", "log1p", "older abstract sentences with no match whose content is also gone"),
    "sent_added": ("R3", "log1p", "newer abstract sentences with no match"),
    "claim_changed": ("R3", "log1p", "claim sentences removed or changed in content"),
    "atoms_changed": ("R4", "log1p", "claim atoms added, removed or changed"),
    "atoms_removed": ("R4", "log1p", "claim atoms of the older abstract that are gone"),
    "atoms_added": ("R4", "log1p", "claim atoms that are new"),
    "number_lost": ("R4", "none", "a number of the older abstract is gone or changed"),
    "scope_changed": ("R4", "log1p", "scope phrases added or removed"),
    "claim_atoms_changed": ("R4", "log1p", "atoms of claim sentences added, removed or changed"),
    "claim_atoms_removed": ("R4", "log1p", "atoms of claim sentences that are gone"),
    "claim_number_lost": ("R4", "none", "a number of a claim sentence is gone or changed"),
    "title_changed": ("R5", "none", "the title changed"),
    "title_dropped": ("R5", "log1p", "title content words dropped"),
}


def _ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def _stems(text: str) -> Counter:
    return Counter(stem(w) for w in re.findall(r"[a-z]+", text) if len(w) > 1 and w not in STOP)


def _content_changed(a: str, b: str) -> bool:
    return Counter(content_stems(a)) != Counter(content_stems(b))


@lru_cache(maxsize=512)
def compute(old_title: str, old_abstract: str, new_title: str, new_abstract: str) -> dict:
    """All candidate features (raw values) plus the evidence behind them."""
    ca, cb = clean(old_abstract), clean(new_abstract)
    ta, tb = clean(old_title), clean(new_title)
    sa, sb = clean_sentences(old_abstract), clean_sentences(new_abstract)
    f: dict = {}
    ev: dict = {}

    # R1
    f["abstract_changed"] = float(ca != cb)
    f["char_change"] = 1.0 - _ratio(ca, cb)
    # R2
    wa, wb = _stems(ca), _stems(cb)
    rem, add = sum((wa - wb).values()), sum((wb - wa).values())
    na, nb = sum(wa.values()), sum(wb.values())
    f["word_change"] = (rem + add) / (na + nb) if na + nb else 0.0
    f["word_removed"] = rem / na if na else 0.0
    f["word_added"] = add / nb if nb else 0.0
    ev["words_removed"] = sorted((wa - wb).elements())[:20]
    # R3
    pairs = match_sentences(sa, sb)
    mi, mj = {i for i, _, _ in pairs}, {j for _, j, _ in pairs}
    removed = [s for i, s in enumerate(sa) if i not in mi]
    added = [s for j, s in enumerate(sb) if j not in mj]
    claim_a = [is_claim(s) for s in sa]
    claim_b = [is_claim(s) for s in sb]
    changed_claims = [sa[i] for i in range(len(sa)) if claim_a[i] and i not in mi]
    changed_claims += [sa[i] for i, j, _ in pairs if claim_a[i] and _content_changed(sa[i], sb[j])]
    lost = [x for x in removed if content_coverage(x, cb) < COVERAGE_MIN]   # v0.2's "removed, not restructured"
    f["sent_removed"], f["sent_added"], f["claim_changed"] = len(removed), len(added), len(changed_claims)
    f["sent_lost"] = len(lost)
    ev["sentences_removed"], ev["sentences_added"], ev["claims_changed"] = removed, added, changed_claims
    # R4: atoms of every abstract sentence ...
    d = atom_diff([a for x in sa for a in sentence_atoms(x)], [a for x in sb for a in sentence_atoms(x)], ca, cb)
    f["atoms_changed"], f["atoms_removed"], f["atoms_added"] = d["n_changes"], len(d["removed"]), len(d["added"])
    f["number_lost"] = float(d["number_lost"])
    f["scope_changed"] = sum(x[0] == "scope" for x in d["removed"] + d["added"])
    ev["atoms_removed"], ev["atoms_added"] = d["removed"], d["added"]
    # ... and of claim sentences only (a matched pair counts on both sides when either side is a claim sentence)
    keep_a = {i for i, c in enumerate(claim_a) if c} | {i for i, j, _ in pairs if claim_b[j]}
    keep_b = {j for j, c in enumerate(claim_b) if c} | {j for i, j, _ in pairs if claim_a[i]}
    dc = atom_diff([a for i in sorted(keep_a) for a in sentence_atoms(sa[i])],
                   [a for j in sorted(keep_b) for a in sentence_atoms(sb[j])], ca, cb)
    f["claim_atoms_changed"], f["claim_atoms_removed"] = dc["n_changes"], len(dc["removed"])
    f["claim_number_lost"] = float(dc["number_lost"])
    # R5
    f["title_changed"] = float(_ratio(ta, tb) < TITLE_CHANGED_BELOW)
    title_gone = sorted(set(_stems(ta)) - set(_stems(tb)))
    f["title_dropped"] = len(title_gone)
    ev["title_words_dropped"] = title_gone
    return {"features": f, "evidence": ev, "identical": ca == cb and ta == tb}


# --------------------------------------------------------------------------
# Model
# --------------------------------------------------------------------------
def transform(name: str, x: float) -> float:
    return math.log1p(x) if FEATURES[name][1] == "log1p" else float(x)


@lru_cache(maxsize=1)
def load_model(path: str = str(MODEL_PATH)) -> dict:
    return json.loads(Path(path).read_text())


def _sigmoid(z: float) -> float:
    return 1.0 / (1.0 + math.exp(-z)) if z >= 0 else math.exp(z) / (1.0 + math.exp(z))


def raw_score(feats: dict, model: dict) -> "tuple[float, list[tuple[str, float]]]":
    """(probability, per-feature contributions). A contribution is coef * (T(x) - T(0)) / std: how far this
    feature moved the score up (or down) compared with an unchanged paper."""
    z = model["intercept"]
    contrib = []
    for name, mean, std, coef in zip(model["features"], model["mean"], model["std"], model["coef"]):
        t = transform(name, feats[name])
        z += coef * (t - mean) / std
        contrib.append((name, coef * (t - transform(name, 0.0)) / std))
    return _sigmoid(z), contrib


def score(old_title: str, old_abstract: str, new_title: str, new_abstract: str, model: "dict | None" = None) -> dict:
    """The v0.3 verdict block of the report."""
    model = model or load_model()
    res = compute(old_title, old_abstract, new_title, new_abstract)
    feats, ev = res["features"], res["evidence"]
    if res["identical"]:
        prob, contrib = 0.0, [(n, 0.0) for n in model["features"]]
    else:
        prob, contrib = raw_score(feats, model)
    top = sorted((c for c in contrib if c[1] > 0), key=lambda c: (-c[1], c[0]))
    contributors = [{"feature": n, "resolution": FEATURES[n][0], "description": FEATURES[n][2],
                     "value": round(feats[n], 4), "contribution": round(c, 4), "evidence": _evidence(n, ev)}
                    for n, c in top]
    return {
        "drift_score": round(prob, 4),
        "headline_drift": (not res["identical"]) and prob >= model["threshold"],
        "threshold": model["threshold"],
        "features": {n: round(v, 4) for n, v in feats.items()},
        "top_contributors": contributors,
        "summary": summary(res, contributors),
    }


def _short(s: str, n: int = 12) -> str:
    w = s.split()
    return " ".join(w[:n]) + (" ..." if len(w) > n else "")


def _atom_text(items) -> "list[str]":
    return [f"{fam}: {text}" for fam, _, text in items]


def _evidence(name: str, ev: dict) -> "list[str]":
    if name in ("sent_removed", "sent_lost"):
        return [_short(s) for s in ev["sentences_removed"][:3]]
    if name in ("sent_added",):
        return [_short(s) for s in ev["sentences_added"][:3]]
    if name == "claim_changed":
        return [_short(s) for s in ev["claims_changed"][:3]]
    if name in ("atoms_changed", "claim_atoms_changed", "scope_changed", "number_lost", "claim_number_lost"):
        fam = {"scope_changed": "scope", "number_lost": "number", "claim_number_lost": "number"}.get(name)
        rem = [a for a in ev["atoms_removed"] if fam in (None, a[0])]
        add = [a for a in ev["atoms_added"] if fam in (None, a[0])]
        return (["removed " + t for t in _atom_text(rem[:5])] + ["added " + t for t in _atom_text(add[:5])])
    if name in ("atoms_removed", "claim_atoms_removed"):
        return ["removed " + t for t in _atom_text(ev["atoms_removed"][:5])]
    if name == "atoms_added":
        return ["added " + t for t in _atom_text(ev["atoms_added"][:5])]
    if name in ("word_removed", "word_change"):
        return ev["words_removed"][:10]
    if name in ("title_changed", "title_dropped"):
        return ev["title_words_dropped"][:10]
    return []


def summary(res: dict, contributors: "list[dict]") -> str:
    """One plain-English line built from the features that pushed the score up the most (no LLM)."""
    if res["identical"]:
        return "No change: the abstract and title are the same once markup is removed."
    f, ev = res["features"], res["evidence"]
    parts = []
    MIN_SHOWN = 0.1   # contributions below this (log-odds) are too small to mention
    for c in [c for c in contributors if c["feature"] != "abstract_changed" and c["contribution"] >= MIN_SHOWN][:3]:
        n = c["feature"]
        if n in ("atoms_changed", "atoms_removed", "atoms_added", "number_lost", "scope_changed",
                 "claim_atoms_changed", "claim_atoms_removed", "claim_number_lost"):
            nums_r = [t for fam, _, t in ev["atoms_removed"] if fam == "number"]
            nums_a = [t for fam, _, t in ev["atoms_added"] if fam == "number"]
            if nums_r and nums_a:
                parts.append(f"number '{nums_r[0]}' became '{nums_a[0]}'")
            elif nums_r:
                parts.append(f"number '{nums_r[0]}' removed")
            other_r = [f"{fam} '{t}'" for fam, _, t in ev["atoms_removed"] if fam != "number"]
            other_a = [f"{fam} '{t}'" for fam, _, t in ev["atoms_added"] if fam != "number"]
            if other_r:
                parts.append("lost " + ", ".join(other_r[:2]))
            if other_a:
                parts.append("gained " + ", ".join(other_a[:2]))
        elif n in ("sent_removed", "sent_lost"):
            parts.append(f"{int(f[n])} abstract sentence{'s' if f[n] != 1 else ''} removed")
        elif n == "sent_added":
            parts.append(f"{int(f[n])} abstract sentence{'s' if f[n] != 1 else ''} added")
        elif n == "claim_changed":
            parts.append(f"{int(f[n])} claim sentence{'s' if f[n] != 1 else ''} changed")
        elif n in ("word_removed", "word_change", "word_added", "char_change"):
            parts.append(f"{round(100 * f['word_removed'])}% of the abstract's content words removed, "
                         f"{round(100 * f['word_added'])}% added")
        elif n in ("title_changed", "title_dropped"):
            parts.append("title changed" + (f" (dropped: {', '.join(ev['title_words_dropped'][:3])})"
                                            if ev["title_words_dropped"] else ""))
    seen, out = set(), []
    for p in parts:
        if p not in seen:
            seen.add(p)
            out.append(p)
    if not out:
        return "What changed: small edits only (no claim atom, sentence or title change stood out)."
    return "What changed: " + "; ".join(out) + "."
