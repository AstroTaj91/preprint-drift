"""Claim atoms (v0.3, resolution R4): the small words and numbers that carry a claim's strength and scope.

A one-word edit can change a claim while leaving the sentence 99% identical ("two examples" -> "an example",
"criteria are" -> "criterion is", "4.2" -> "4.3", "for every graph" -> "for every planar graph"). Character and
word ratios hardly move; the atoms do. Each atom is (family, key, text): `key` is what is compared between
versions (stemmed, so plural/singular and verb forms agree), `text` is shown to the reader.

Families and their lists (general English, written once, never tuned to one paper):
  number      digits (with "%" kept as part of the value) and number words; a following short unit word is
              shown, not compared. Not numbers: years 1900-2099 (citations and dates), digits glued to letters
              or written after _ or ^ (symbols such as N^2LO, 3D, H_2), and "one" used as a pronoun ("one can",
              "no one", "one obtains": a numeral "one" is never followed by a plural, so "one" + a word in -s
              is the pronoun and a verb).
  quantifier  strength and quantity words (all, every, each, any, both, most, unique, exactly, ...).
  hedge       words that soften a claim (may, might, likely, approximately, nearly, preliminary, ...).
  negation    not, no, without, never, cannot, fail(s) to, absence of, lack of, ...
  comparative comparatives and superlatives (better, faster, largest, first, state of the art, outperform,
              and any word directly before "than").
  modal       claim-verb strength: "strong" (prove, show, demonstrate, establish ...) or "weak" (suggest,
              indicate, propose, conjecture, argue ...). Only the strength is compared, so prove -> show is
              not a change but show -> suggest is.
  scope       "only" / "solely" / "exclusively" (the word itself is the atom), and restricting phrases: an
              opener (for, under, with, within, provided, assuming, if, unless,
              except, when, whenever, where, restricted/limited to, up to, at least, at most, above, below,
              aged, older/younger than) plus the next content words (at most 2, stopping at punctuation or the
              next opener); "in the ... limit/case/regime/..." phrases; and post-noun restrictions with
              that / which / whose (a noun followed by the clause, not a verb such as "show that"); "that"
              and "which" count as the same opener.
              Numbers inside a scope phrase are left to the number family so a changed value counts once.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from .claims import STOP
from .extract import stem

NUMBER_WORDS = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8",
    "nine": "9", "ten": "10", "eleven": "11", "twelve": "12", "thirteen": "13", "fourteen": "14",
    "fifteen": "15", "sixteen": "16", "seventeen": "17", "eighteen": "18", "nineteen": "19", "twenty": "20",
    "single": "1", "double": "2", "twice": "2", "half": "0.5", "dozen": "12", "dozens": "dozens",
    "hundred": "100", "hundreds": "hundreds", "thousand": "1000", "thousands": "thousands",
}
QUANTIFIERS = frozenset("""all every each any both most many several some few none whole entire always
unique uniquely universal universally general arbitrary exactly completely fully entirely optimal sharp tight
necessarily sufficient numerous majority minority""".split())
HEDGES = frozenset("""may might could possibly possible likely unlikely probably perhaps approximately roughly
nearly almost partially partly somewhat tentative tentatively preliminary potentially presumably apparently
plausibly""".split())
HEDGE_PHRASES = ("in some cases", "to some extent")
NEGATIONS = frozenset("not no without never cannot nor neither unable".split())
NEGATION_PHRASES = ("fail to", "fails to", "failed to", "absence of", "lack of")
COMPARATIVES = frozenset("""better worse best worst faster slower fastest slowest higher lower highest lowest
larger smaller largest smallest greater greatest less least fewer stronger weaker strongest weakest superior
inferior first outperform outperforms outperformed exceed exceeds exceeded surpass surpasses surpassed improve
improves improved record""".split())
COMPARATIVE_PHRASES = ("state of the art", "state-of-the-art")
STRONG = frozenset("""prove proves proved proven show shows showed shown demonstrate demonstrates demonstrated
establish establishes established confirm confirms confirmed determine determines determined""".split())
WEAK = frozenset("""suggest suggests suggested indicate indicates indicated hint hints hinted propose proposes
proposed conjecture conjectures conjectured argue argues argued expect expects expected speculate
speculates""".split())
SCOPE_OPENERS = ("restricted to", "limited to", "up to", "at least", "at most", "older than", "younger than",
                 "provided that", "only", "solely", "exclusively", "for", "under", "with", "within", "provided",
                 "assuming", "if", "unless", "except", "when", "whenever", "where", "above", "below", "aged")
SCOPE_NOUNS = r"limit|limits|case|cases|regime|regimes|presence|absence|vicinity|framework|context|approximation"
# words before that / which / whose that make it a complement clause ("we show that"), not a restriction
_COMPLEMENT = frozenset("""show shows showed shown prove proves proved proven find finds found demonstrate
demonstrates demonstrated establish establishes established confirm confirms confirmed conclude concludes
concluded suggest suggests suggested indicate indicates indicated argue argues argued note notes noted assume
assumes assumed observe observes observed known believe expect ensure ensures implies imply means mean so such
fact given see seen verify verifies verified reveal reveals revealed predict predicts predicted claim claims""".split())
MAX_SCOPE_WORDS = 2   # 3 often reached past a short noun phrase into the next verb

# verb forms of listed words compared as one word ("exceeds" = "exceeded" = "exceed")
_FAMILY = {w: base for base, forms in {
    "outperform": "outperforms outperformed", "exceed": "exceeds exceeded", "surpass": "surpasses surpassed",
    "improve": "improves improved", "uniquely": "unique", "universally": "universal", "tentatively": "tentative",
    "possibly": "possible", "potentially": "potential"}.items() for w in [base] + forms.split()}
_TOKEN = re.compile(r"(?<![\w.^_])-?\d+(?:\.\d+)?%?(?![\w^])|[a-z]+|[^\s\w]")
_DIGITS = re.compile(r"\d")
_PRONOUN_NEXT = frozenset("can may could might should would will must has have needs obtains finds gets sees".split())
_PRONOUN_BEFORE = frozenset("no any every each the this that which".split())
_BOUNDARY = frozenset(",;:.()[]?!")
_OPENER_FIRST = frozenset(o.split()[0] for o in SCOPE_OPENERS) | {"that", "which", "whose"}


@dataclass(frozen=True)
class Atom:
    family: str   # number | quantifier | hedge | negation | comparative | modal | scope
    key: str      # compared between versions
    text: str     # shown to the reader


def _canon(num: str) -> str:
    pct = num.endswith("%")
    num = num.rstrip("%")
    if "." in num:
        num = num.rstrip("0").rstrip(".")
    return (num or "0") + ("%" if pct else "")


def _content(t: str) -> bool:
    return t.isalpha() and len(t) > 1 and t not in STOP


def tokens(cleaned: str) -> "list[str]":
    return _TOKEN.findall(cleaned)


def _starts(toks: "list[str]", i: int, phrase: str) -> bool:
    p = phrase.replace("-", " - ").split()
    return toks[i:i + len(p)] == p


def sentence_atoms(cleaned: str) -> "list[Atom]":
    """All atoms of one cleaned sentence, in order of appearance."""
    toks = tokens(cleaned)
    out: "list[Atom]" = []
    openers = [o.split() for o in SCOPE_OPENERS]
    for i, t in enumerate(toks):
        nxt = toks[i + 1] if i + 1 < len(toks) else ""
        prev = toks[i - 1] if i > 0 else ""
        # numbers
        if _DIGITS.match(t) or (t.startswith("-") and len(t) > 1):
            if re.fullmatch(r"(19|20)\d\d", t):
                continue                                         # a year
            unit = nxt if (nxt.isalpha() and len(nxt) <= 4 and nxt not in STOP) else ""
            out.append(Atom("number", _canon(t), f"{t} {unit}".strip()))
            continue
        if t in NUMBER_WORDS:
            if t == "one" and (nxt in _PRONOUN_NEXT or prev in _PRONOUN_BEFORE or nxt == "another"
                               or re.fullmatch(r"[a-z]+[^su]s", nxt)):
                continue           # "one can show", "no one", "one obtains" (a numeral never precedes a plural)
            out.append(Atom("number", NUMBER_WORDS[t], f"{t} {nxt}".strip()))
            continue
        if t in QUANTIFIERS:
            out.append(Atom("quantifier", _FAMILY.get(t, t), t))
        if t in HEDGES:
            out.append(Atom("hedge", _FAMILY.get(t, t), t))
        if t in NEGATIONS and not (t == "no" and (nxt == "." or _DIGITS.match(nxt))):
            out.append(Atom("negation", "neg", t))       # "no. 27" / "no 5" is a number sign, not a negation
        if t in COMPARATIVES or (nxt == "than" and t.isalpha() and t not in ("rather", "other")):
            out.append(Atom("comparative", _FAMILY.get(t, t), f"{t} {nxt}".strip()))
        if t in STRONG:
            out.append(Atom("modal", "strong", t))
        elif t in WEAK:
            out.append(Atom("modal", "weak", t))
        for phrase, fam, key in ([(p, "hedge", p) for p in HEDGE_PHRASES]
                                 + [(p, "negation", "neg") for p in NEGATION_PHRASES]
                                 + [(p, "comparative", "state of the art") for p in COMPARATIVE_PHRASES]):
            if _starts(toks, i, phrase):
                out.append(Atom(fam, key, phrase))
        # scope phrases
        op = next((o for o in openers if toks[i:i + len(o)] == o), None)
        if op is None and t in ("that", "which", "whose") and _content(prev) and prev not in _COMPLEMENT:
            op = ["that"]                      # post-noun restriction; "which" and "that" are the same here
        if op == ["only"] and prev == "not":
            op = None                                            # "not only X but also Y" widens
        if op is not None and op[0] in ("only", "solely", "exclusively"):
            out.append(Atom("scope", "only: ", t))               # the restricting word itself is the atom
            op = None
        if op is not None:
            words = []
            for u in toks[i + len(op):i + len(op) + 8]:
                if u in _BOUNDARY or u in _OPENER_FIRST:
                    break
                if _content(u):
                    words.append(u)
                if len(words) == MAX_SCOPE_WORDS:
                    break
            if words:
                out.append(Atom("scope", " ".join(op) + ": " + " ".join(stem(w) for w in words),
                                " ".join(op + words)))
    for m in re.finditer(r"\bin the ((?:[a-z0-9-]+ ){0,4}?)(" + SCOPE_NOUNS + r")\b", cleaned):
        words = [w for w in re.findall(r"[a-z]+", m.group(1)) if _content(w)]
        if words:
            out.append(Atom("scope", "in the ... " + stem(m.group(2)) + ": " + " ".join(stem(w) for w in words),
                            m.group(0)))
    return out


def _stems(text: str) -> "set[str]":
    return {stem(w) for w in re.findall(r"[a-z]+", text) if _content(w)}


def atom_diff(old_atoms: "list[Atom]", new_atoms: "list[Atom]", old_text: str = "", new_text: str = "") -> dict:
    """Compare two multisets of atoms by (family, key).

    removed: atoms of the older text missing from the newer one; added: the reverse. Within a family, a removed
    and an added atom pair up as one change ("4.2" -> "4.3"), so n_changes = sum over families of
    max(removed, added), with three rules for re-expressed text:
      * numbers count only when an older number is gone: a number that is only added is added detail
        ("at the LHC energy" -> "at 2.76 TeV"), while a changed number is a removal;
      * modal strength is compared as presence (is there a strong / a weak claim verb at all), so "we show X.
        We show Y." -> "we show X and Y" is not a change;
      * a scope phrase that is gone (or new) does not count when all its content words are still in the other
        abstract (old_text / new_text, cleaned): the restriction was re-expressed ("with a new calorimeter" ->
        "using a new calorimeter"), not dropped or added.
    """
    def ms(atoms):
        c = Counter((a.family, a.key) for a in atoms)
        for k in [k for k in c if k[0] == "modal"]:
            c[k] = 1
        return c
    o, n = ms(old_atoms), ms(new_atoms)
    rem, add = o - n, n - o
    words_old, words_new = _stems(old_text), _stems(new_text)

    def rephrased(key, other_words):
        if not other_words:
            return False
        words = set(key.split(": ", 1)[1].split())
        return bool(words) and words <= other_words
    rem = Counter({k: c for k, c in rem.items() if not (k[0] == "scope" and rephrased(k[1], words_new))})
    add = Counter({k: c for k, c in add.items() if not (k[0] == "scope" and rephrased(k[1], words_old))})
    text = {}
    for a in old_atoms + new_atoms:
        text.setdefault((a.family, a.key), a.text)
    removed = [(f, k, text[(f, k)]) for (f, k), c in sorted(rem.items()) for _ in range(c)]
    added = [(f, k, text[(f, k)]) for (f, k), c in sorted(add.items()) for _ in range(c)]
    fams = {f for f, _, _ in removed + added}
    n_changes = sum(max(sum(f == g for g, _, _ in removed), 0 if f == "number" else sum(f == g for g, _, _ in added))
                    for f in fams)
    return {"removed": removed, "added": added, "n_changes": n_changes,
            "number_lost": any(f == "number" for f, _, _ in removed)}
