"""Compare two version records and list what changed in the headline of the paper.

Everything here is deterministic text comparison. A flag means "this text changed",
never "something is wrong".
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher

from . import claims
from .extract import _THOUSANDS, VersionRecord, count_term, latex_dashes, norm_text, stem

HIGH, MEDIUM, LOW, INFO = "high", "medium", "low", "info"

REMOVED_BELOW = 0.6     # best match under this = "no counterpart"
REWORDED_BELOW = 0.95   # best match 0.6-0.95 = "reworded"
MAX_TERMS = 12          # cap on HEADLINE_TERM_DROPPED flags per comparison


@dataclass
class Flag:
    code: str
    severity: str
    from_version: int
    to_version: int
    detail: dict                       # always has "summary"; other keys are structured data
    evidence: list = field(default_factory=list)  # short strings: quoted text from the papers

    def to_dict(self) -> dict:
        return asdict(self)


# --------------------------------------------------------------------------
# Words that never count as headline terms. STOP = function words; ACADEMIC =
# words that appear in almost every abstract and carry no topic.
# --------------------------------------------------------------------------
_STOP = """
a about above after again against all also am among an and any are as at be because been before being
below between both but by can cannot could did do does doing down during each either few for from further
had has have having he hence her here hers him his how however i if in into is it its itself may me might
more most must my neither no nor not of off on once one only or other our ours out over own per rather
same shall she should since so some still such than that the their them then there therefore these they
this those thus through to too toward towards under until up upon us very via was we were what when where
whether which while who whom why will with within without would yet you your two three four five six
often even several many much various
"""
_ACADEMIC = """
paper papers show shows shown showed result results propose proposed proposes method methods model models
new novel study studies studied present presents presented approach approaches analysis analyze analyse
analyzed analysed discuss discussed discusses find finds found finding findings using use used uses based
work works article abstract introduce introduced introduces demonstrate demonstrates demonstrated obtain
obtained obtains derive derived derives provide provides provided consider considered considers investigate
investigated investigates report reports reported develop developed develops case cases general generally
important key main well known recent recently previous previously existing current first second third last
high low large small number numbers set sets order terms term effect effects performance problem problems
solution solutions technique techniques framework system systems application applications evidence data
different similar simple standard particular specific possible available additional significant
significantly improve improved improves improvement compared compare comparison respectively certain given
along including include includes overall potential role way ways range level levels type types class
percent state-of-the-art explore explores explored examine examines examined establish establishes
established describe describes described apply applies applied extend extends extended allow allows
allowed enable enables enabled lead leads led suggest suggests suggested indicate indicates indicated
confirm confirms confirmed support supports supported contain contains contained identify identifies
identified measure measured measures observe observed observes require requires required achieve achieves
achieved yield yields yielded
focus focuses focused aim aims aimed goal goals idea ideas theory theoretical experimental
experiment experiments simulation simulations numerical analytic analytical empirical practical
fundamental basic useful interesting challenging challenge challenges question questions answer answers
issue issues topic topics area areas field fields part parts view views point points
fact facts example examples instance instances sample samples family families property properties
feature features value values quantity quantities function functions parameter parameters
make makes made making take takes took taking give gives gave giving get gets
need needs needed see seen seems seem appear appears appeared become becomes became
better best good bad larger smaller higher lower longer shorter early late
now today day days year years time times long short
"""
GENERIC = frozenset((_STOP + _ACADEMIC).split())
STOP = frozenset(_STOP.split())

# v0.2: single words that are general academic verbs or adjectives in any field. They stay key terms (so a
# multi-word phrase such as "minimum latency" is unchanged), but a single one of them alone never makes a HIGH
# HEADLINE_TERM_DROPPED. The spec named construct, employ(ing), applicable, evaluate, distinct and minimum (seen
# as development false alarms); the rest are the same kind of word, added so the rule is not tied to those six.
_GENERIC_SINGLE = """
construct constructs constructed employ employs employed utilize utilizes utilized utilise exploit exploits
exploited perform performs performed compute computes computed determine determines determined assess
assesses assessed evaluate evaluates evaluated estimate estimates estimated quantify quantifies quantified
characterize characterizes characterized address addresses addressed tackle provide enable
distinct minimum maximum minimal maximal applicable relevant efficient robust accurate precise typical common
broad wide rich strong weak simple complex multiple various numerous crucial essential relevant suitable
appropriate generic arbitrary explicit implicit direct indirect natural
"""
GENERIC_SINGLE = frozenset(_GENERIC_SINGLE.split())
# endings of gerunds, participles, adjectives and adverbs; a single word with one of them is not noun-like
_NON_NOUN_ENDINGS = ("ing", "ed", "able", "ible", "ive", "ous", "ful", "less",
                     "ally", "ively", "ously", "ently", "antly", "edly")
# a word whose every occurrence follows one of these is being used as a verb ("we construct", "to employ")
_VERB_CONTEXT = frozenset("we they i to can may will would could should must also which that not".split())


def noun_like(word: str, old_abstract: str) -> bool:
    """Can a single dropped word be a HIGH headline term? Not if it is a general verb/adjective, has a
    gerund/participle/adjective/adverb ending, or is only ever used as a verb in the older abstract."""
    if word in GENERIC_SINGLE or stem(word) in GENERIC_SINGLE:
        return False
    if any(word.endswith(e) and len(word) - len(e) >= 3 for e in _NON_NOUN_ENDINGS):
        return False
    toks = claims.tokens(old_abstract)
    at = [i for i, t in enumerate(toks) if t == word]
    return not (at and all(i > 0 and toks[i - 1] in _VERB_CONTEXT for i in at))


_MATH = re.compile(r"\$[^$]*\$")
# Asymptotic notation (O(1), O(n log n), \Theta(n), \Omega(...), o(1)) is math, not a number. Matched on the
# raw text, because case matters: Theta(n) is an order, theta(t) is usually an angle.
_ASYM = re.compile(r"(?:\\mathcal\{O\}|\\tilde\{O\}|(?<![A-Za-z\\])[Oo]|\\Theta|\\Omega|Θ|Ω)\s*"
                   r"\((?:[^()]|\([^()]*\))*\)")


def drop_asymptotic(text: str) -> str:
    return _ASYM.sub(" ", text or "")


def constant_order(text: str) -> bool:
    """Does the raw text say 'constant order', as O(1) / Theta(1) or as the word 'constant'?
    The two are treated as the same statement."""
    if re.search(r"\bconstant\b", text or "", re.IGNORECASE):
        return True
    return any(re.search(r"\(\s*1\s*\)$", m.group(0)) for m in _ASYM.finditer(text or ""))


_NUM_UNIT = re.compile(r"(?<![\w.\\])(-?\d+(?:\.\d+)?)(?:\s*(%|[A-Za-z]+))?")
COVERAGE_MIN = 0.5      # content coverage below this (and no similar sentence) = content lost
SLACK = 2               # a phrase may be reordered / interrupted by up to this many extra words


def _norm(s: str) -> str:
    return norm_text(s)


def _words(text: str) -> "list[str]":
    """Stemmed content-word list (stop words dropped) of the normalised text with math removed."""
    plain = _MATH.sub(" ", norm_text(text))
    return [stem(w) for w in re.findall(r"[a-z]+", plain) if w not in STOP]


_MATH_NUM = re.compile(r"(?<![\w.\\])-?\d+(?:\.\d+)?")
_SUBSCRIPT = re.compile(r"_(?:\{[^{}]*\}|\\?[a-z0-9])")
_LATEX_CMD = re.compile(r"\\[a-z]+")    # \approx, \geq, \sim: a number right after one is still a number


def canon_num(num: str) -> str:
    """1.40 -> 1.4, 41.0 -> 41, -0.50 -> -0.5 (trailing zeros carry no information)."""
    if "." in num:
        num = num.rstrip("0").rstrip(".")
    return "0" if num in ("-0", "") else num


def _numbers(sentence: str) -> "list[str]":
    """Canonical numbers of a sentence: in the prose and inside inline math (subscripts excluded)."""
    n = norm_text(drop_asymptotic(sentence))
    out = [canon_num(m.group(1)) for m in _NUM_UNIT.finditer(_MATH.sub(" ", n))]
    for m in _MATH.finditer(n):
        math = _LATEX_CMD.sub(" ", _SUBSCRIPT.sub("", m.group(0)))   # "r\approx0.5" -> "r 0.5"
        out += [canon_num(x.group(0)) for x in _MATH_NUM.finditer(math)]
    return out


def content_stems(sentence: str) -> "list[str]":
    """Content words of a sentence: stemmed words (stop words dropped), numbers and math tokens."""
    n = norm_text(sentence)
    out = [m.group(0) for m in _MATH.finditer(n)]
    plain = _MATH.sub(" ", n)
    out += [stem(w) for w in re.findall(r"[a-z]{2,}", plain) if w not in STOP]
    out += _numbers(sentence)
    return out


def content_coverage(sentence: str, new_abstract: str) -> float:
    """Share of the sentence's content words that appear anywhere in the newer abstract."""
    mine = content_stems(sentence)
    if not mine:
        return 1.0
    have = set(content_stems(new_abstract))
    return sum(w in have for w in mine) / len(mine)


def _near(tokens: "list[str]", stems: "list[str]") -> bool:
    """All `stems` inside one window of len(stems)+SLACK tokens (covers word-order changes)."""
    need, span = Counter(stems), len(stems) + SLACK
    for p, tok in enumerate(tokens):
        if tok != stems[0]:
            continue
        for start in range(max(0, p - span + 1), p + 1):
            if not need - Counter(tokens[start:start + span]):
                return True
    return False


def _best(sentence: str, candidates: "list[str]") -> "tuple[float, str | None]":
    a, best = _norm(sentence), (0.0, None)
    for c in candidates:
        r = SequenceMatcher(None, a, _norm(c), autojunk=False).ratio()
        if r > best[0]:
            best = (r, c)
    return best


# --------------------------------------------------------------------------
# Key terms of an abstract
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Term:
    text: str   # what we show and count (normalised)
    kind: str   # "math" | "number" | "phrase"
    key: str    # what we look for in the newer abstract (the bare number for numbers)


def key_terms(abstract: str) -> "list[Term]":
    """(a) inline-math tokens, (c) numbers with their unit, (b) 1-3-word content phrases."""
    terms, seen = [], set()
    n = norm_text(abstract)

    def add(text, kind, key=None):
        if (kind, text) not in seen:
            seen.add((kind, text))
            terms.append(Term(text, kind, key or text))

    for m in re.finditer(r"\$([^$]+)\$", abstract):            # (a) shown as written, matched normalised
        tok = m.group(1).strip()
        key = norm_text(f"${tok}$").strip("$")
        if len(key) >= 2:                                      # skip bare symbols like $x$
            add(tok, "math", key)

    # numbers keep the author's case in the label; asymptotic notation such as O(1) is not a number
    shown = _MATH.sub(" | ", _ASYM.sub(" | ", latex_dashes(_THOUSANDS.sub("", abstract))))
    for m in _NUM_UNIT.finditer(shown):                        # (c)
        num, unit = m.group(1), m.group(2)
        label = num if (not unit or unit.lower() in STOP) else f"{num} {unit}"
        add(label, "number", canon_num(num))
    plain = _MATH.sub(" | ", n)

    for segment in re.split(r"[^a-z ]+", plain):               # (b) punctuation/digits break runs
        run = []
        for word in segment.split() + [""]:                    # "" flushes the last run
            w = word
            if len(w) >= 2 and w not in GENERIC and stem(w) not in GENERIC:
                run.append(w)
                continue
            for k in (1, 2, 3):
                for i in range(len(run) - k + 1):
                    add(" ".join(run[i:i + k]), "phrase")
            run = []
    return terms


def term_present(t: Term, text: str, tokens: "list[str] | None" = None, abstract: bool = False) -> bool:
    """Is the term in `text` (normalised; phrases may be reordered or interrupted by a word or two)?"""
    if (t.kind == "math" or t.text == "constant") and constant_order(t.text) and constant_order(text):
        return True        # O(1) and "constant" say the same thing
    if t.kind == "math":   # not a prefix of a longer number: \sigma_8=0.8 is not found in \sigma_8=0.86
        start = r"(?<![\w.])" if t.key[:1].isalnum() else ""
        return re.search(start + re.escape(t.key) + r"(?!\d|\.\d)", norm_text(text)) is not None
    if t.kind == "number":   # in an abstract: the bare number; in a full text: number with its unit
        return t.key in _numbers(text) if abstract else count_term(text, t.text, True) > 0
    if t.text in norm_text(text):
        return True
    toks = tokens if tokens is not None else _words(text)
    stems = [stem(w) for w in t.text.split()]
    if _near(toks, stems):
        return True
    if abstract and _respelled(t.text.split(), toks):
        return True
    # In an abstract a 2-3 word phrase also counts as kept when at least half of its words survive
    # ("turbulence spectra come" -> "turbulence spectra"): the topic is still there, a verb changed.
    return abstract and len(stems) > 1 and sum(w in set(toks) for w in stems) / len(stems) >= 0.5


def _one_edit(a: str, b: str) -> bool:
    """One substitution, insertion, deletion or swap of neighbouring letters (a spelling fix)."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        return len(diff) == 1 or (len(diff) == 2 and diff[1] == diff[0] + 1
                                  and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]])
    short, long_ = sorted((a, b), key=len)
    return any(long_[:i] + long_[i + 1:] == short for i in range(len(long_)))


def _respelled(words: "list[str]", toks: "list[str]") -> bool:
    """Is the phrase still in the (stemmed) abstract tokens after a spelling or hyphenation fix? Words written
    apart may be joined ("non linear" -> "nonlinear"), and a word of 6+ letters may differ by one edit
    ("recieves" -> "receives"); a fix of that size is not a change of content."""
    have = set(toks)
    for i in range(len(words) - 1):              # joined spelling of two neighbouring words
        joined = words[:i] + [words[i] + words[i + 1]] + words[i + 2:]
        if _near(toks, [stem(w) for w in joined]):
            return True
    fixed = []
    for w in words:
        sw = stem(w)
        if sw in have:
            fixed.append(sw)
            continue
        alt = [u for u in have if len(w) >= 6 and _one_edit(sw, u)] if len(w) >= 6 else []
        if not alt:
            return False
        fixed.append(sorted(alt)[0])
    return _near(toks, fixed)


def _dropped_terms(old_abs: str, new_abs: str) -> "list[Term]":
    new_words = _words(new_abs)
    dropped = [t for t in key_terms(old_abs) if not term_present(t, new_abs, new_words, abstract=True)]
    # Report only the longest dropped phrases: "finite" is covered by "finite closed form".
    phrases = [t for t in dropped if t.kind == "phrase"]
    toks = {t: [stem(w) for w in t.text.split()] for t in phrases}

    def inside(small, big):
        n = len(small)
        return any(big[i:i + n] == small for i in range(len(big) - n + 1))

    keep = [t for t in phrases
            if not any(u is not t and inside(toks[t], toks[u]) for u in phrases)]
    ordered = ([t for t in dropped if t.kind == "math"] + [t for t in dropped if t.kind == "number"]
               + sorted(keep, key=lambda t: (-len(toks[t]), t.text)))
    return ordered[:MAX_TERMS]


# --------------------------------------------------------------------------
# Watch terms
# --------------------------------------------------------------------------
def watch_count(rec: VersionRecord, term: str, body_only: bool = False) -> int:
    """Occurrences of `term` in the abstract plus the full text (abstract is kept out of `text`).
    body_only leaves out the references/bibliography and acknowledgments."""
    return count_term(rec.body() if body_only else rec.text, term) + count_term(rec.abstract, term)


# --------------------------------------------------------------------------
# Heading / section helpers
# --------------------------------------------------------------------------
_NUMBERING = re.compile(r"^(?:appendix\s+)?(?:\d+(?:\.\d+)*|[ivxlc]+|[a-z])[.:)]?\s+", re.IGNORECASE)


def _norm_heading(h: str) -> str:
    return _NUMBERING.sub("", _norm(h))


# --------------------------------------------------------------------------
# Negation
# --------------------------------------------------------------------------
_NEG = re.compile(r"\b(?:not|no(?!\.?\s*\d)|cannot|never|without|absence of|lack of|fails? to|failed to|failing to)\b|n't")


def negations(sentence: str) -> int:
    """Number of negation cues (not, no, cannot, fail to, does not, did not, absence of, without) in a sentence."""
    return len(_NEG.findall(_MATH.sub(" ", norm_text(sentence).replace("n't", " not"))))


def _negated_clauses(sentence: str) -> "list[list[str]]":
    """For each negation cue: the content words (stemmed) of the clause it governs, i.e. up to 6 words after
    the cue, stopping at punctuation. An elliptical cue ("one of which does not.") gives an empty list."""
    n = _MATH.sub(" ", norm_text(sentence).replace("n't", " not"))
    out = []
    for m in _NEG.finditer(n):
        rest = re.split(r"[.,;:()]", n[m.end():], maxsplit=1)[0]
        out.append([stem(w) for w in re.findall(r"[a-z]{2,}", rest)[:6] if w not in STOP])
    return out


def polarity_flip(old_s: str, new_s: str) -> bool:
    """A real polarity flip: the side with the extra negation negates a clause whose content words (at least
    half of them) are still present in the other sentence ("we find X" <-> "we do not find X"). A negated
    clause that was deleted or added outright is not a flip."""
    more, other = (old_s, new_s) if negations(old_s) > negations(new_s) else (new_s, old_s)
    have = set(content_stems(other))
    return any(c and sum(w in have for w in c) / len(c) >= 0.5 for c in _negated_clauses(more))


def match_sentences(old_s: "list[str]", new_s: "list[str]") -> "list[tuple[int, int, float]]":
    """One-to-one pairing of older and newer sentences: every pair with similarity >= REMOVED_BELOW is a
    candidate, scored by the mean of SequenceMatcher ratio and content-word overlap (Jaccard of stems);
    pairs are taken greedily, best score first, and a newer sentence is never used twice."""
    cands = []
    for i, s in enumerate(old_s):
        a, ws = _norm(s), set(content_stems(s))
        for j, t in enumerate(new_s):
            ratio = SequenceMatcher(None, a, _norm(t), autojunk=False).ratio()
            if ratio >= REMOVED_BELOW:
                wt = set(content_stems(t))
                jac = len(ws & wt) / len(ws | wt) if (ws | wt) else 1.0
                cands.append(((ratio + jac) / 2, ratio, i, j))
    cands.sort(key=lambda c: (-c[0], -c[1], c[2], c[3]))
    used_i, used_j, pairs = set(), set(), []
    for _, ratio, i, j in cands:
        if i not in used_i and j not in used_j:
            used_i.add(i)
            used_j.add(j)
            pairs.append((i, j, ratio))
    return sorted(pairs)


# --------------------------------------------------------------------------
# Compare
# --------------------------------------------------------------------------
def compare(old: VersionRecord, new: VersionRecord, watch=()) -> "list[Flag]":
    a, b = old.version, new.version
    flags: "list[Flag]" = []

    def flag(code, sev, summary, evidence=(), **extra):
        flags.append(Flag(code, sev, a, b, {"summary": summary, **extra}, list(evidence)))

    # title
    if _norm(old.title) != _norm(new.title):
        flag("TITLE_CHANGED", MEDIUM, "title changed", [old.title, new.title])

    # abstract sentences. REMOVED (high) means content loss: no similar sentence AND under half of the
    # sentence's content words survive anywhere in the newer abstract. Otherwise it was restructured.
    old_s, new_s = old.abstract_sentences, new.abstract_sentences
    pairs = match_sentences(old_s, new_s)
    paired_old = {i for i, _, _ in pairs}
    paired_new = {j for _, j, _ in pairs}
    word_level: "list[tuple[str, str, bool]]" = []   # sentence pairs that get the v0.2 word-level checks
    for i, s in enumerate(old_s):
        if i in paired_old:
            continue
        ratio, best_new = _best(s, new_s)
        cov = content_coverage(s, new.abstract)
        if cov < COVERAGE_MIN:
            flag("ABSTRACT_SENTENCE_REMOVED", HIGH,
                 "abstract sentence has no counterpart in the newer abstract and its content is gone",
                 [s], best_match_ratio=round(ratio, 2), content_coverage=round(cov, 2))
        else:
            flag("ABSTRACT_SENTENCE_RESTRUCTURED", LOW,
                 "abstract sentence has no close counterpart, but its content words are still in the "
                 "newer abstract (merged, split or restructured)",
                 [s], best_match_ratio=round(ratio, 2), content_coverage=round(cov, 2))
            if best_new is not None:
                word_level.append((s, best_new, True))
    for i, j, ratio in pairs:
        s, best = old_s[i], new_s[j]
        if _norm(s) != _norm(best) and ratio < REWORDED_BELOW:
            flag("ABSTRACT_SENTENCE_REWORDED", LOW, "abstract sentence reworded", [s, best],
                 match_ratio=round(ratio, 2))
        n_old, n_new = _numbers(s), _numbers(best)
        if set(n_old) - set(n_new):   # a headline number changed: high, wherever else the old value appears
            flag("NUMBER_CHANGED", HIGH, f"number changed in abstract: {n_old} -> {n_new}", [s, best],
                 old_numbers=n_old, new_numbers=n_new)
        if negations(s) % 2 != negations(best) % 2:
            if polarity_flip(s, best):
                flag("ABSTRACT_NEGATION_CHANGED", HIGH,
                     "negation added or removed between matched abstract sentences (polarity flip)", [s, best],
                     old_negations=negations(s), new_negations=negations(best), polarity_flip=True)
            else:   # the negated clause itself was deleted or added; the other flags judge that content
                flag("ABSTRACT_NEGATION_CHANGED", LOW,
                     "a negated clause was added or removed (not a polarity flip)", [s, best],
                     old_negations=negations(s), new_negations=negations(best), polarity_flip=False)
        word_level.append((s, best, False))
    for j, t in enumerate(new_s):
        if j not in paired_new:
            ratio, _ = _best(t, old_s)
            flag("ABSTRACT_SENTENCE_ADDED", LOW, "abstract sentence is new", [t],
                 best_match_ratio=round(ratio, 2))

    # consistent renames ("buffer" -> "queue" in every matched sentence): low, not a dropped term
    paired_text = [(old_s[i], new_s[j]) for i, j, _ in pairs]
    renamed = claims.renames(paired_text, old.abstract, new.abstract)

    # v0.2 word-level checks on matched pairs (reworded, near-identical, and restructured with a best match)
    for s, t, loose in word_level:
        for code, sev, summary, detail in claims.pair_flags(s, t, new.abstract, GENERIC, loose, renamed):
            flag(code, sev, summary, [s, t], **detail)

    # A route change (html vs pdf vs abstract only) changes how math and text are extracted, so full-text
    # evidence is only trusted for high severity when both versions used the same route.
    same_route = old.route == new.route and new.route != "abs-only"
    route_note = (f"full-text routes differ ({old.route} vs {new.route}); text extraction is not "
                  "comparable, so severity is capped at medium")

    # headline terms: high only if absent from the newer abstract AND the newer full text, same route
    full_known = new.route != "abs-only"
    new_body = new.body() if full_known else ""
    new_tokens = _words(new_body) if full_known else []
    all_tokens = _words(new.text) if full_known else []
    new_keys = {stem(w) for w in re.findall(r"[a-z]+", _MATH.sub(" ", norm_text(new.abstract)))}
    for t in _dropped_terms(old.abstract, new.abstract):
        words = t.text.split() if t.kind == "phrase" else []
        swaps = {w: renamed[stem(w)] for w in words if stem(w) in renamed}
        if swaps and all(w in swaps or stem(w) in new_keys for w in words):
            flag("TERM_RENAMED", LOW, f"abstract term '{t.text}' was renamed consistently",
                 [t.text], term=t.text, renamed=swaps)
            continue
        whole = t.kind == "number"
        c_old, c_new = count_term(old.text, t.text, whole), count_term(new.text, t.text, whole)
        c_new_body = count_term(new_body, t.text, whole) if full_known else 0
        in_text = full_known and term_present(t, new.text, all_tokens)
        in_body = full_known and term_present(t, new_body, new_tokens)   # references/acknowledgments do not count
        sev = HIGH if (same_route and not in_body) else MEDIUM
        extra = {} if old.route == new.route else {"note": route_note}
        if sev == HIGH and len(words) == 1 and not noun_like(words[0], old.abstract):
            sev = MEDIUM
            extra["note"] = "single general word (verb, adjective or gerund); never high on its own"
        flag("HEADLINE_TERM_DROPPED", sev, f"abstract term '{t.text}' is absent from the newer abstract",
             [t.text], term=t.text, kind=t.kind,
             in_newer_full_text=in_text if full_known else None,
             in_newer_body_text=in_body if full_known else None,
             count_old_full_text=c_old, count_new_full_text=c_new,
             count_new_body_text=c_new_body, **extra)

    # watch terms: counted with and without references/acknowledgments; severity uses the body-only count.
    # abs-only on either side means the counts are abstract-only, so severity is capped at medium.
    for term in watch:
        c_old, c_new = watch_count(old, term), watch_count(new, term)
        b_old, b_new = watch_count(old, term, True), watch_count(new, term, True)
        if (c_old, b_old) != (c_new, b_new):
            to_zero = b_old > 0 and b_new == 0
            sev = (HIGH if same_route else MEDIUM) if to_zero else LOW
            extra = {"note": route_note if old.route != new.route else
                     "full text was unreadable on both versions; counts cover the abstract only"} \
                if (to_zero and not same_route) else {}
            flag("WATCH_TERM_CHANGED", sev, f"watch term '{term}': {c_old} -> {c_new} (body only: {b_old} -> {b_new})",
                 [], term=term, counts={str(a): c_old, str(b): c_new},
                 counts_body_only={str(a): b_old, str(b): b_new}, **extra)

    # sections and equations are only comparable when both sides came from the same HTML route
    if old.route == new.route == "html":
        new_h = {_norm_heading(h) for h in new.headings}
        old_h = {_norm_heading(h) for h in old.headings}
        for h in old.headings:
            if _norm_heading(h) not in new_h:
                flag("SECTION_REMOVED", MEDIUM, "section heading removed", [h])
        for h in new.headings:
            if _norm_heading(h) not in old_h:
                flag("SECTION_ADDED", LOW, "section heading added", [h])

        gone = list((Counter(old.equations) - Counter(new.equations)).elements())
        if gone:
            big = len(gone) >= 3 or len(gone) >= 0.10 * len(old.equations)
            flag("EQUATIONS_REMOVED", MEDIUM if big else LOW,
                 f"{len(gone)} of {len(old.equations)} display equations no longer appear",
                 gone[:10], removed=len(gone), older_total=len(old.equations))

    # comments field
    if _norm(old.comments) != _norm(new.comments):
        flag("COMMENTS_CHANGED", INFO, "comments field changed",
             [new.comments] if new.comments else [], old_comments=old.comments)

    # AI disclosure
    old_ai = {h["phrase"].lower(): h["context"] for h in old.ai_disclosure}
    new_ai = {h["phrase"].lower(): h["context"] for h in new.ai_disclosure}
    if set(old_ai) != set(new_ai):
        ev = [f"added: {new_ai[p]}" for p in sorted(set(new_ai) - set(old_ai))]
        ev += [f"removed: {old_ai[p]}" for p in sorted(set(old_ai) - set(new_ai))]
        flag("AI_DISCLOSURE_CHANGED", MEDIUM, "AI-assistance phrases differ between versions", ev,
             added=sorted(set(new_ai) - set(old_ai)), removed=sorted(set(old_ai) - set(new_ai)))
    return flags


def version_flags(records: "list[VersionRecord]", abstract_only: bool = False) -> "list[Flag]":
    """Flags about single versions: missing full text (not in --abstract-only mode, where it is a choice), and
    AI disclosure (once per report)."""
    out = []
    for r in records:
        if r.route == "abs-only" and not abstract_only:
            out.append(Flag("FULLTEXT_UNAVAILABLE", INFO, r.version, r.version,
                            {"summary": f"v{r.version}: no full text could be read; abstract page only"}))
    with_ai = [r for r in records if r.ai_disclosure]
    if with_ai:
        first = with_ai[0]
        phrases = sorted({h["phrase"].lower() for r in with_ai for h in r.ai_disclosure})
        out.append(Flag("AI_DISCLOSURE_PRESENT", INFO, first.version, first.version,
                        {"summary": "AI-related phrases found (reported, not judged)", "phrases": phrases,
                         "versions": [r.version for r in with_ai]},
                        [h["context"] for h in first.ai_disclosure[:5]]))
    return out
