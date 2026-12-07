"""Word-level checks on matched abstract sentence pairs (v0.2).

v0.1 compared whole sentences, so a narrowing inside a sentence that otherwise stayed the same ("for every
lattice" -> "for every cubic lattice") was only a low "reworded" flag. These checks align the two sentences
word by word (difflib on lightly stemmed tokens) and look for three general kinds of change:

* ABSTRACT_SCOPE_NARROWED       the newer sentence adds restricting content;
* ABSTRACT_ALTERNATIVE_DROPPED  one item of a coordinated list ("X or Y") is gone from the whole abstract;
* ABSTRACT_CLAIM_WEAKENED       a strength word is gone, or a hedge is added.

Severity: HIGH when the older sentence is a claim sentence (it contains a claim cue) and the evidence is
strong; MEDIUM otherwise. Evidence that is always MEDIUM: a "with ..." phrase (it may only name a method:
"we simulate X with a particle code"), a modifier inside a definite noun phrase ("the classical inequality"
describes a known object; "every planar graph" restricts a set), and a "loose" pair (a restructured sentence
paired with a best match under 0.6 similarity whose content is not contained in it).

Guards that keep paraphrases quiet (all general rules):
* an inserted where/when/with phrase counts only if it brings a new non-generic word, is complete inside the
  insertion (it does not re-attach an old noun), does not follow a comma (non-restrictive), and is not a
  symbol definition ("where $n$ is ...") or a comparison ("compared with");
* a restricting phrase counts only where it was inserted ("for X" -> "in the case of X" is a paraphrase);
* inserted modifiers need a word that is not generic, evaluative ("full", "explicit") or a quantifier;
  a replacement counts as an insertion only when it replaced articles/determiners;
* "and"/"or" next to a verb joins clauses, not alternatives; numbers ("1/2") are never list items;
* words of one family match (stemmed form is a prefix of the other, 6+ letters: observation/observational,
  optimal/optimality); swapping strength words ("all" -> "every", "all" -> "both") is not a weakening;
  idioms are not strength words ("each other", "general relativity", "any" after a negation); hedge
  synonyms offset each other ("about 40%" -> "approximately 40%") and "almost surely" is a technical term;
  "May" in mid-sentence is the month;
* consistently renamed words (`renames`) are neither dropped alternatives nor dropped terms.
Every list below is a general English rule list; none was written for one paper. Deterministic, no NLP models.
"""

from __future__ import annotations

import re
from collections import Counter
from difflib import SequenceMatcher

from .extract import norm_text, stem

HIGH, MEDIUM, LOW = "high", "medium", "low"

# --------------------------------------------------------------------------
# Word lists (one documented list each)
# --------------------------------------------------------------------------
# Claim cues: verbs and nouns that state a result. From the v0.2 spec list, written out as word forms so that
# nouns that share a stem are not caught ("derivative" is not "derive").
_BASE_CUES = [
    r"show|shows|showed|shown|showing",
    r"prove|proves|proved|proven|proving",
    r"demonstrate|demonstrates|demonstrated|demonstrating",
    r"establish|establishes|established|establishing",
    r"find|finds|found|finding",
    r"obtain|obtains|obtained|obtaining",
    r"derive|derives|derived|deriving",
    r"conclude|concludes|concluded|concluding",
    r"confirm|confirms|confirmed|confirming",
    r"predict|predicts|predicted|predicting",
    r"imply|implies|implied|implying",
    r"coincide|coincides|coincided|coinciding",
    r"equal|equals|equaled|equalled",
    r"satisfy|satisfies|satisfied|satisfying",
    r"achieve|achieves|achieved|achieving",
    r"outperform|outperforms|outperformed|outperforming",
    r"theorem|theorems|result|results",
    r"for the first time|we present the first",
]
# POST-REVIEW ENTRY: added by the lead after reviewing development misses (7 Dec 2026). Result verbs of
# constructive and computational work, general to any field ("characterise" is normalised to "characterize").
POST_REVIEW_CUES = [
    r"construct|constructs|constructed|constructing",
    r"compute|computes|computed|computing",
    r"classify|classifies|classified|classifying",
    r"characterize|characterizes|characterized|characterizing",
    r"determine|determines|determined|determining",
]

# (a) restricting phrases. "provided" alone is also an ordinary verb ("data are provided"), so only
# "provided that" counts.
RESTRICTING = ["only", "solely", "provided that", "assuming", "under the assumption", "unless", "except",
               "restricted to", "limited to", "in the case of", "whenever", "if and only if"]
# words that open a new restricting clause or phrase when they arrive with new content ("with" is MEDIUM only)
CLAUSE_OPENERS = {"where", "when", "with"}

# Evaluative adjectives praise or describe a result; inserted before a noun they do not restrict its scope
# ("the full spectrum", "an explicit formula"). A modifier insertion needs at least one word outside this list.
EVALUATIVE = frozenset("""
full complete exact explicit rigorous detailed systematic comprehensive thorough careful precise accurate
efficient simple natural clear direct extensive sharp tight rich robust strong significant important novel
unified elegant alternative further additional improved refined extended concrete
""".split())

# Strength words whose loss weakens a claim. "the first" counts unless it is an ordinal of a sequence
# ("the first author", "the first step"); see _FIRST_SEQUENCE.
STRENGTH = ["every", "all", "any", "each", "always", "never", "general", "arbitrary", "canonical", "unique",
            "uniquely", "universal", "necessarily", "exactly", "completely", "fully", "entirely", "optimal",
            "the first"]
_FIRST_SEQUENCE = frozenset("""author authors step steps part parts section sections chapter stage stages half
round rounds phase phases term terms order kind type place few two three four five line paragraph example
examples case cases year years day days""".split())
# Hedges, in two kinds. Approximation hedges are offset by their synonyms (about, around, roughly, near before
# a number or a word), so "about 40%" -> "approximately 40%" is not a new hedge.
_BASE_HEDGES = ["may", "might", "could", "possibly", "likely", "approximately", "partially", "in some cases",
                "to some extent"]
# POST-REVIEW ENTRY: added by the lead after reviewing development misses (7 Dec 2026); standard hedges.
POST_REVIEW_HEDGES = ["almost", "nearly"]
_APPROX = frozenset({"approximately", "almost", "nearly"})
_APPROX_SYNONYMS = frozenset({"about", "around", "roughly", "near", "approx"})
_HEDGE_TERMS = frozenset({("almost", "surely"), ("almost", "sure"), ("almost", "everywhere")})  # technical terms
_NEGATIONS = frozenset("not no without never nor cannot".split())

CLAIM_CUE: "re.Pattern[str]"
HEDGES: "list[str]"
_QUANTIFIERS: frozenset


def configure(post_review: bool = True) -> None:
    """Build the cue and hedge lists. post_review=False leaves out the POST-REVIEW entries (used by
    dev/score_dev.py to report the development table with and without them)."""
    global CLAIM_CUE, HEDGES, _QUANTIFIERS
    cues = _BASE_CUES + (POST_REVIEW_CUES if post_review else [])
    CLAIM_CUE = re.compile(r"\b(?:" + "|".join(cues) + r")\b")
    HEDGES = _BASE_HEDGES + (POST_REVIEW_HEDGES if post_review else [])
    # single strength words and hedges are quantifiers, not scope modifiers: ABSTRACT_CLAIM_WEAKENED judges them
    _QUANTIFIERS = frozenset(w for w in STRENGTH + HEDGES + ["both", "most", "many", "some", "several"]
                             if " " not in w)


configure()

# function words (diff.py's list without its number words, which can be list items here)
STOP = frozenset("""
a about above after again against all also am among an and any are as at be because been before being below
between both but by can cannot could did do does doing down during each either few for from further had has
have having he hence her here hers him his how however i if in into is it its itself may me might more most
must my neither no nor not of off on once one only or other our ours out over own per rather same shall she
should since so some still such than that the their them then there therefore these they this those thus
through to too toward towards under until up upon us very via was we were what when where whether which while
who whom why will with within without would yet you your
""".split())

_TOK = re.compile(r"\$[^$]*\$|[a-z]+|-?\d+(?:\.\d+)?|[,;:()/]")
_PUNCT = frozenset(",;:()/")
_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
_MONTH_MAY = re.compile(r"(?<=[^.!?\s] )May\b")      # capitalised "May" in mid-sentence is the month


def tokens(sentence: str) -> "list[str]":
    """Normalised tokens: whole inline-math spans, words, numbers and the punctuation that bounds phrases."""
    return _TOK.findall(norm_text(_MONTH_MAY.sub("month", sentence or "")))


def _key(t: str) -> str:
    return stem(t) if t.isalpha() else t


def _content(t: str) -> bool:
    return t not in _PUNCT and t not in STOP and (len(t) > 1 or not t.isalpha())


def _same(a: str, b: str) -> bool:
    """Same word family: equal stems, or (6+ letters) one stem is a prefix of the other."""
    ka, kb = _key(a), _key(b)
    if ka == kb:
        return True
    if not (a.isalpha() and b.isalpha()):
        return False
    short, long_ = sorted((ka, kb), key=len)
    return len(short) >= 6 and long_.startswith(short)


def _has(word: str, toks: "list[str]") -> bool:
    return any(_same(word, t) for t in toks)


def _count(phrase: str, toks: "list[str]") -> int:
    p = phrase.split()
    return sum(toks[i:i + len(p)] == p for i in range(len(toks) - len(p) + 1))


def _first_claims(toks: "list[str]") -> int:
    """'the first' used as a priority claim (not followed by a sequence noun such as 'author' or 'step')."""
    return sum(toks[i:i + 2] == ["the", "first"] and (i + 2 >= len(toks) or toks[i + 2] not in _FIRST_SEQUENCE)
               for i in range(len(toks) - 1))


def _strength_count(w: str, toks: "list[str]") -> int:
    """Occurrences of strength word w (or a word of its family), leaving out idioms and technical terms."""
    if w == "the first":
        return _first_claims(toks)
    n = 0
    for i, t in enumerate(toks):
        if not (t == w or (len(w) >= 6 and t.isalpha() and _same(w, t))):
            continue
        nxt = toks[i + 1] if i + 1 < len(toks) else ""
        if w == "each" and nxt == "other":
            continue                                       # "each other"
        if w == "general" and (nxt in ("relativity", "public", "purpose") or (i > 0 and toks[i - 1] == "in")):
            continue                                       # a name or an idiom, not a scope word
        if w == "any" and _NEGATIONS & set(toks[max(0, i - 4):i]):
            continue                                       # "does not depend on any": negative polarity
        n += 1
    return n


def _hedge_count(h: str, toks: "list[str]") -> int:
    n = _count(h, toks)
    if h in _APPROX:
        n -= sum(toks[i] == h and (h, toks[i + 1]) in _HEDGE_TERMS for i in range(len(toks) - 1))
    return n


def _approx_total(toks: "list[str]") -> int:
    syn = sum(bool(t in _APPROX_SYNONYMS and i + 1 < len(toks) and (_NUMBER.fullmatch(toks[i + 1]) or
                   (toks[i + 1].isalpha() and _content(toks[i + 1])))) for i, t in enumerate(toks))
    return syn + sum(_hedge_count(h, toks) for h in HEDGES if h in _APPROX)


def is_claim(sentence: str) -> bool:
    """A claim sentence contains a claim cue (word-bounded, case-insensitive) or a priority 'the first'."""
    return CLAIM_CUE.search(norm_text(sentence)) is not None or _first_claims(tokens(sentence)) > 0


# A replacement counts as an insertion only when the replaced old words are articles, determiners or
# punctuation ("a ring" -> "the compact ring"); replacing "is"/"have"/"for" is a verb or preposition change.
_DETERMINERS = frozenset("a an the this that these those such its their our his her".split())
# a modifier right after one of these describes an already identified thing ("the classical inequality").
# "that" is left out: in abstracts it is mostly a conjunction ("we show that compact manifolds ...").
_DEFINITE = frozenset("the this these those its their our his her".split())


def _align(old: "list[str]", new: "list[str]"):
    return SequenceMatcher(None, [_key(t) for t in old], [_key(t) for t in new], autojunk=False).get_opcodes()


def _inserted_spans(old: "list[str]", new: "list[str]"):
    """New-side spans that add text: pure insertions, and replacements of determiners or punctuation."""
    for op, i1, i2, j1, j2 in _align(old, new):
        if op == "insert" or (op == "replace" and all(t in _DETERMINERS or t in _PUNCT for t in old[i1:i2])):
            yield i2, j1, j2      # i2: the first kept old token after the insertion


def contained(old_s: str, new_s: str, share: float = 0.8) -> bool:
    """Is (nearly) all of the older sentence's content kept, in order, inside the newer one?"""
    old, new = tokens(old_s), tokens(new_s)
    content = [i for i, t in enumerate(old) if _content(t)]
    if not content:
        return False
    kept = set()
    for op, i1, i2, _, _ in _align(old, new):
        if op == "equal":
            kept.update(range(i1, i2))
    return sum(i in kept for i in content) / len(content) >= share


def scope_narrowed(old_s: str, new_s: str, generic: frozenset) -> "list[tuple[str, bool]]":
    """Inserted restricting content as (description, strong); strong evidence can make the flag HIGH."""
    old, new = tokens(old_s), tokens(new_s)
    spans = list(_inserted_spans(old, new))
    found = []

    def fresh(ts):   # new, non-generic content words
        return [t for t in ts if t.isalpha() and _content(t) and not _has(t, old)
                and t not in generic and stem(t) not in generic]

    # (a) a restricting phrase that the newer sentence has more often, inside an inserted span
    for phrase in RESTRICTING:
        p = phrase.split()

        def count(toks):
            n = _count(phrase, toks)
            return n - _count("not only", toks) if phrase == "only" else n   # "not only X but also Y" widens
        if count(new) > count(old) and any(new[k:k + len(p)] == p for _, j1, j2 in spans
                                           for k in range(j1, j2 - len(p) + 1)):
            found.append((phrase, True))

    for i2, j1, j2 in spans:
        span = new[j1:j2]
        # (a) where / when / with opening a phrase that brings new content. The phrase must be complete inside
        # the insertion: if the next kept word is a content word, it only re-attaches old content.
        closed = j2 >= len(new) or not _content(new[j2])
        for k, t in enumerate(span):
            before = span[k - 1] if k > 0 else (new[j1 - 1] if j1 > 0 else "")
            after = span[k + 1] if k + 1 < len(span) else ""
            if t not in CLAUSE_OPENERS or not closed or before == ",":
                continue                       # after a comma the phrase is non-restrictive
            if after.startswith("$") or (len(after) == 1 and after.isalpha() and after not in STOP):
                continue                       # "where $n$ is the sample size": a symbol definition
            if t == "with" and stem(before).startswith("compar"):
                continue                       # "compared with": a comparison
            if fresh(span[k + 1:k + 8]):
                found.append((" ".join(span[k:k + 7]), t != "with"))
                break
        # (b) modifier words inserted directly before a kept content word ("every lattice" ->
        # "every cubic lattice"): the 1-3 words right before it, all new, one of them neither generic,
        # evaluative nor a quantifier. Strong unless the noun phrase is definite ("the classical X").
        mods = []
        for t in reversed(span):
            if not (t.isalpha() and _content(t)):
                break
            mods.insert(0, t)
        if i2 < len(old) and _content(old[i2]) and old[i2].isalpha() and 1 <= len(mods) <= 3 \
                and not any(_has(t, old) for t in mods) \
                and [t for t in fresh(mods) if t not in EVALUATIVE and t not in _QUANTIFIERS]:
            at = j2 - len(mods)
            definite = at > 0 and new[at - 1] in _DEFINITE
            found.append((" ".join(mods) + " [before '" + old[i2] + "']", not definite))
    out = []
    for f in found:
        if f[0] not in [g[0] for g in out]:
            out.append(f)
    return out


# a word followed by one of these, or preceded by a subject/modal word, is being used as a verb
_VERB_AFTER = frozenset("the a an its their this these those that our such how whether which what".split())
_VERB_BEFORE = frozenset("we they to can may will would could should must also".split())


def _verb_like(toks: "list[str]", i: int) -> bool:
    return (i + 1 < len(toks) and toks[i + 1] in _VERB_AFTER) or (i > 0 and toks[i - 1] in _VERB_BEFORE)


def _list_items(toks: "list[str]"):
    """Coordinated lists: for each 'and' / 'or' / '/', the content word next to it on each side, plus the
    items before earlier commas of the same list ("X, Y and Z"). Yields lists of adjacent content words."""
    for k, t in enumerate(toks):
        if t not in ("and", "or", "/"):
            continue
        right = next((u for u in toks[k + 1:k + 4] if _content(u)), None)
        left = None
        p = k - 1
        while p >= 0 and toks[p] in STOP and toks[p] != ",":
            p -= 1
        if p >= 0 and _content(toks[p]):
            left = toks[p]
        if not (left and right) or _NUMBER.fullmatch(left) or _NUMBER.fullmatch(right):
            continue      # "1/2" is a fraction, and number changes belong to NUMBER_CHANGED
        # "and"/"or" joining two clauses ("we solve X and obtain the Y") is not a list of alternatives:
        # skip it when either neighbour is used as a verb
        if _verb_like(toks, p) or _verb_like(toks, toks.index(right, k + 1)):
            continue
        items = [left, right]
        # walk back over ", Y" items of the same list (each item at most 4 tokens long)
        q = p
        while True:
            start = q
            while start > 0 and toks[start - 1] not in _PUNCT and q - start < 3:
                start -= 1
            if start > 1 and toks[start - 1] == "," and _content(toks[start - 2]):
                items.insert(0, toks[start - 2])
                q = start - 2
            else:
                break
        yield items


def alternative_dropped(old_s: str, new_s: str, new_abstract: str, generic: frozenset,
                        renamed: "dict | None" = None) -> "list[str]":
    """List items of the older sentence whose word (or its word family) is gone from the newer sentence AND
    the newer abstract, while another item of the same list is still in the newer sentence. Consistently
    renamed words (see `renames`) are not dropped."""
    renamed = renamed or {}
    old, new = tokens(old_s), tokens(new_s)
    abs_toks = tokens(new_abstract)
    out = []
    for items in _list_items(old):
        kept = [w for w in items if _has(w, new)]
        gone = [w for w in items if not _has(w, abs_toks) and _key(w) not in renamed
                and w not in generic and stem(w) not in generic]
        if kept and gone:
            out += [w for w in gone if w not in out]
    return out


def claim_weakened(old_s: str, new_s: str) -> "tuple[list[str], list[str]]":
    """(strength words lost, hedges added). A strength word only counts as lost when the sentence's total of
    strength words (plus 'both') also fell, so 'all' -> 'every' or 'all' -> 'both' is not a weakening. An
    approximation hedge only counts when approximation words in total increased."""
    old, new = tokens(old_s), tokens(new_s)
    so = {w: _strength_count(w, old) for w in STRENGTH}
    sn = {w: _strength_count(w, new) for w in STRENGTH}
    total_old, total_new = sum(so.values()) + _count("both", old), sum(sn.values()) + _count("both", new)
    lost = [w for w in STRENGTH if so[w] > sn[w]] if total_old > total_new else []
    more_approx = _approx_total(new) > _approx_total(old)
    hedged = [h for h in HEDGES if _hedge_count(h, new) > _hedge_count(h, old) and (h not in _APPROX or more_approx)]
    return lost, hedged


def pair_flags(old_s: str, new_s: str, new_abstract: str, generic: frozenset,
               loose_pair: bool = False, renamed: "dict | None" = None) -> "list[tuple]":
    """(code, severity, summary, detail) for one matched sentence pair. `loose_pair` marks a restructured
    sentence paired with its best (similarity < 0.6) match; it caps the flags at MEDIUM unless the older
    sentence's content is contained in the newer one (then the alignment is reliable after all)."""
    if norm_text(old_s) == norm_text(new_s):
        return []
    loose_pair = loose_pair and not contained(old_s, new_s)
    claim = is_claim(old_s)
    sev = HIGH if (claim and not loose_pair) else MEDIUM
    where = "a claim sentence" if claim else "an abstract sentence"
    out = []
    narrowed = scope_narrowed(old_s, new_s, generic)
    if narrowed:
        strong = any(s for _, s in narrowed)
        out.append(("ABSTRACT_SCOPE_NARROWED", sev if strong else MEDIUM, f"restricting content added to {where}",
                    {"inserted": [d for d, _ in narrowed], "claim_sentence": claim, "loose_pair": loose_pair,
                     "strong_evidence": strong}))
    dropped = alternative_dropped(old_s, new_s, new_abstract, generic, renamed)
    if dropped:
        out.append(("ABSTRACT_ALTERNATIVE_DROPPED", sev,
                    f"an alternative of a list in {where} is gone from the newer abstract",
                    {"dropped": dropped, "claim_sentence": claim, "loose_pair": loose_pair}))
    lost, hedged = claim_weakened(old_s, new_s)
    if lost or hedged:
        out.append(("ABSTRACT_CLAIM_WEAKENED", sev, f"{where} lost a strength word or gained a hedge",
                    {"removed_words": lost, "hedges_added": hedged, "claim_sentence": claim,
                     "loose_pair": loose_pair}))
    return out


# --------------------------------------------------------------------------
# Consistent renaming
# --------------------------------------------------------------------------
def renames(pairs: "list[tuple[str, str]]", old_abstract: str, new_abstract: str) -> "dict[str, str]":
    """Map old-word stem -> new word. Single-word replacements made the same way in at least two matched sentence pairs, and in every
    matched pair whose older sentence held the old word ("buffer" -> "queue" throughout).
    The old word must be gone from the newer abstract and the new word absent from the older one.
    One replacement on its own is not evidence of a rename, so it is never treated as one."""
    seen: "dict[str, Counter]" = {}
    holders: Counter = Counter()
    surface: "dict[str, str]" = {}      # stem -> the new word as written
    for old_s, new_s in pairs:
        old, new = tokens(old_s), tokens(new_s)
        for k in {_key(t) for t in old if t.isalpha() and _content(t)}:
            holders[k] += 1
        here = {(_key(old[i1]), _key(new[j1])) for op, i1, i2, j1, j2 in _align(old, new)
                if op == "replace" and i2 - i1 == 1 and j2 - j1 == 1 and old[i1].isalpha() and new[j1].isalpha()}
        for t in new:
            surface.setdefault(_key(t), t)
        for o, n in here:       # counted once per sentence pair
            seen.setdefault(o, Counter())[n] += 1
    old_keys = {_key(t) for t in tokens(old_abstract)}
    new_keys = {_key(t) for t in tokens(new_abstract)}
    out = {}
    for o, news in seen.items():
        (n, c), = news.most_common(1)
        if len(news) == 1 and c >= 2 and c == holders[o] and o not in new_keys and n not in old_keys:
            out[o] = surface.get(n, n)
    return out
