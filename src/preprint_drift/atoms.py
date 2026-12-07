"""Claim atoms (v0.3, resolution R4): the small words and numbers that carry a claim's strength and scope.

A one-word edit can change a claim while leaving the sentence 99% identical ("two examples" -> "an example",
"criteria are" -> "criterion is", "4.2" -> "4.3", "for every graph" -> "for every planar graph"). Character and
word ratios hardly move; the atoms do. Each atom is (family, key, text): `key` is what is compared between
versions (stemmed, so plural/singular and verb forms agree), `text` is shown to the reader.

Families and their lists (general English, written once, never tuned to one paper):
  number      digits, with an exponent (10^5), "%" or a glued unit of 1-3 letters (10x, 40K, 3D) kept as part
              of the value; number words (one..twenty, thirty..ninety, dozen, hundred, thousand, million,
              billion, single, double/doubles, twice, half/halved, triple, thrice); a following short unit word
              is shown, not compared. Not numbers: a 1900-2099 integer in a year context (inside brackets or after
              in/since/until/from/to/by/during/between/and/year(s)/a month), digits after a letter, _ or ^
              (symbols such as N^2LO, H_2), ordinals (2nd), and "one" used as a pronoun (before a listed verb:
              "one can", "one obtains"; after no/any/the: "no one").
  quantifier  strength and quantity words (all, every, each, any, both, most, unique, exactly, ...).
  hedge       words that soften a claim (may, might, likely, approximately, nearly, preliminary, ...).
  negation    not, no, without, never, cannot, fail(s) to, absence of, lack of, ... ("no." before a number
              is a number sign). Each records the word it negates, to see a negation moved inside a sentence.
  direction   increase/rise/grow/improve ("up") vs decrease/fall/decline/reduce ("down"): only the direction
              is compared.
  comparative comparatives and superlatives (better, faster, largest, state of the art, outperform, any
              -er word directly before "than", and "the first X" unless X is a step of a sequence or a "second"
              follows; the adverb "we first describe" is not a claim).
  modal       claim-verb strength: "strong" (prove, show, demonstrate, establish ...) or "weak" (suggest,
              indicate, conjecture, argue ...), only when it states the authors' claim: after we / our / this /
              results / findings / data ... within 3 words, or as a passive ("is shown"). Compared as presence,
              so prove -> show is not a change but show -> suggest is.
  scope       "only" / "solely" / "exclusively" (the word itself is the atom), and restricting phrases: an
              opener (for, under, with, within, provided, assuming, if, unless,
              except, when, whenever, where, restricted/limited to, up to, at least, at most, above, below,
              aged, older/younger than) plus the next content words (at most 2, stopping at punctuation or the
              next opener; not "for example", and for/with/within/under/where/when right after a comma are
              non-restrictive asides); "in the ... limit/case/regime/..." phrases; and post-noun restrictions with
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
    "single": "1", "double": "2", "doubles": "2", "doubled": "2", "doubling": "2", "twice": "2", "half": "0.5",
    "halves": "0.5", "halved": "0.5", "triple": "3", "triples": "3", "tripled": "3", "thrice": "3", "dozen": "12", "dozens": "dozens",
    "hundred": "100", "hundreds": "hundreds", "thousand": "1000", "thousands": "thousands",
    "thirty": "30", "forty": "40", "fifty": "50", "sixty": "60", "seventy": "70", "eighty": "80", "ninety": "90",
    "million": "1e6", "millions": "millions", "billion": "1e9", "billions": "billions",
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
inferior first outperform outperforms outperformed exceed exceeds exceeded surpass surpasses surpassed
record""".split())
# direction of a change: compared as "up" / "down", so increase -> rise is not a change, increase -> decrease is
DIRECTION = {w: "up" for w in """increase increases increased increasing rise rises rose risen rising grow grows
grew grown growing enhance enhances enhanced raise raises raised improve improves improved improving gain gains
gained""".split()}
DIRECTION.update({w: "down" for w in """decrease decreases decreased decreasing decline declines declined declining
fall falls fell fallen falling drop drops dropped dropping reduce reduces reduced reducing reduction shrink shrinks
shrank suppress suppresses suppressed worsen worsens worsened""".split()})
COMPARATIVE_PHRASES = ("state of the art", "state-of-the-art")
STRONG = frozenset("""prove proves proved proven show shows showed shown demonstrate demonstrates demonstrated
establish establishes established confirm confirms confirmed determine determines determined""".split())
WEAK = frozenset("""suggest suggests suggested indicate indicates indicated hint hints hinted propose proposes
conjecture conjectures conjectured argue argues argued expect expects expected speculate
speculates suggesting indicating""".split())   # "propose" proposes a method, it does not hedge a claim
# a claim verb states the authors' claim only after its subject ("we show", "our results suggest") or as a
# passive ("is shown"); "mutants show a reduction" and "the data show" describe, they do not claim
_CLAIMERS = frozenset("we our us i this these paper work results findings analysis study data measurements".split())
_PASSIVE = frozenset("is are was were be been being".split())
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
# a number: digits, an optional exponent (10^5), an optional % or a glued unit of 1-3 letters (10x, 40k, 5gev);
# never part of a symbol (a digit after a letter, _ or ^: h_2, n^2lo, su3)
_TOKEN = re.compile(r"(?<![\w.^_])-?\d+(?:\.\d+)?(?:\^-?\d+)?(?:%|[a-z]{1,3}\b)?(?![\w^])|[a-z]+|[^\s\w]")
_NUM = re.compile(r"(-?\d+(?:\.\d+)?(?:\^-?\d+)?)(%|[a-z]*)")
_ORDINAL = frozenset("st nd rd th".split())
# a 4-digit 1900-2099 is a year (not a count) inside brackets or after one of these words
_YEAR_BEFORE = frozenset("""in since until till from to by during before after between and circa year years
spring summer autumn fall winter january february march april may june july august september october november
december""".split())
_DIGITS = re.compile(r"\d")
# "one" followed by one of these is the pronoun ("one can show", "one obtains"), not the numeral
_PRONOUN_NEXT = frozenset("""can cannot may could might should would will must has have needs obtains finds gets
sees shows expects observes constructs considers defines proves notes recovers derives arrives concludes checks
verifies computes deduces infers gains learns needs wants""".split())
# "first" is a priority claim only as "the first X", and not when X is a step of a sequence
_SEQUENCE = frozenset("""author authors step steps part parts section sections chapter stage stages half round
rounds phase phases term terms order kind type place few two three four line paragraph example examples case cases
year years day days""".split())
# after a comma these openers start a non-restrictive aside ("..., with small residuals"); conditions stay
_ASIDE_AFTER_COMMA = frozenset("for with within under where when".split())
_PRONOUN_BEFORE = frozenset("no any every each the this that which".split())
_BOUNDARY = frozenset(",;:.()[]?!")
_OPENER_FIRST = frozenset(o.split()[0] for o in SCOPE_OPENERS) | {"that", "which", "whose"}


@dataclass(frozen=True)
class Atom:
    family: str   # number | quantifier | hedge | negation | comparative | direction | modal | scope
    key: str      # compared between versions
    text: str     # shown to the reader
    target: str = ""   # negations only: the word negated (used to see a negation moved inside one sentence)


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


def _claim_verb(toks: "list[str]", i: int) -> bool:
    before = toks[max(0, i - 3):i]
    return bool(_CLAIMERS & set(before)) or (i > 0 and toks[i - 1] in _PASSIVE)


def _negated(toks: "list[str]", j: int) -> str:
    """Stem of the first content word within two tokens after a negation ("" at a clause end)."""
    for u in toks[j:j + 3]:
        if u in _BOUNDARY:
            break
        if _content(u):
            return stem(u)
    return ""


def sentence_atoms(cleaned: str) -> "list[Atom]":
    """All atoms of one cleaned sentence, in order of appearance."""
    toks = tokens(cleaned)
    out: "list[Atom]" = []
    openers = [o.split() for o in SCOPE_OPENERS]
    for i, t in enumerate(toks):
        nxt = toks[i + 1] if i + 1 < len(toks) else ""
        prev = toks[i - 1] if i > 0 else ""
        # numbers
        if _DIGITS.match(t) or (t.startswith("-") and len(t) > 1 and _DIGITS.match(t[1:])):
            value, unit = _NUM.fullmatch(t).groups()
            if unit in _ORDINAL:
                continue                                         # 2nd, 3rd: an ordinal, not a quantity
            if re.fullmatch(r"(19|20)\d\d", t) and (prev in _YEAR_BEFORE or prev in "([" or nxt in ")]"):
                continue                                         # a year, not a count ("in 2019", "(2021)")
            shown = unit or (nxt if (nxt.isalpha() and len(nxt) <= 4 and nxt not in STOP) else "")
            out.append(Atom("number", _canon(value + ("%" if unit == "%" else "")) + (unit if unit != "%" else ""),
                            f"{value}{unit if unit else ''} {'' if unit else shown}".strip()))
            continue
        if t in NUMBER_WORDS:
            if t == "one" and (nxt in _PRONOUN_NEXT or prev in _PRONOUN_BEFORE or nxt == "another"):
                continue                                         # "one can show", "no one", "the one"
            out.append(Atom("number", NUMBER_WORDS[t], f"{t} {nxt}".strip()))
            continue
        if t in DIRECTION:
            out.append(Atom("direction", DIRECTION[t], t))
        if t in QUANTIFIERS:
            out.append(Atom("quantifier", _FAMILY.get(t, t), t))
        if t in HEDGES:
            out.append(Atom("hedge", _FAMILY.get(t, t), t))
        if t in NEGATIONS and not (t == "no" and (nxt == "." or _DIGITS.match(nxt))):
            out.append(Atom("negation", "neg", t, _negated(toks, i + 1)))    # "no. 27" is a number sign
        if t == "first" and not (prev == "the" and nxt not in _SEQUENCE and "second" not in toks):
            pass                     # "we first describe" (adverb), "the first X ... the second" (an ordinal)
        elif t in COMPARATIVES or (nxt == "than" and len(t) > 4 and t.endswith("er") and t not in ("rather", "other")):
            out.append(Atom("comparative", _FAMILY.get(t, t), f"{t} {nxt}".strip()))
        if (t in STRONG or t in WEAK) and _claim_verb(toks, i):
            out.append(Atom("modal", "strong" if t in STRONG else "weak", t))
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
        if op == ["for"] and nxt in ("example", "instance"):
            op = None                                            # "for example" introduces an example
        if op is not None and len(op) == 1 and op[0] in _ASIDE_AFTER_COMMA and prev == ",":
            op = None                                            # a non-restrictive aside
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
        """all of the phrase's words (or a word of the same family: same first 6 letters) are in the other text"""
        words = key.split(": ", 1)[1].split()
        return bool(words) and all(w in other_words or (len(w) >= 6 and any(o[:6] == w[:6] for o in other_words))
                                   for w in words)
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
