"""Word-level checks on matched abstract sentence pairs (v0.2).

v0.1 compared whole sentences, so a narrowing inside a sentence that otherwise stayed the same ("in a regular
ring" -> "in a complete local regular ring") was only a low "reworded" flag. These checks align the two
sentences word by word (difflib on lightly stemmed tokens) and look for three general kinds of change:

* ABSTRACT_SCOPE_NARROWED       the newer sentence adds restricting content;
* ABSTRACT_ALTERNATIVE_DROPPED  one item of a coordinated list ("X or Y") is gone from the whole abstract;
* ABSTRACT_CLAIM_WEAKENED       a strength word is gone, or a hedge is added.

Each is HIGH when the older sentence is a claim sentence (it contains a claim cue) and MEDIUM otherwise;
always MEDIUM for a "loose" pair (a restructured sentence paired with its best match, similarity < 0.6).

Guards that keep paraphrases quiet (all general rules):
* an inserted where/when/with phrase counts only if it brings a new non-generic word, is complete inside the
  insertion (it does not just re-attach an old noun), and does not follow a comma (non-restrictive);
* inserted modifiers need a word that is not generic, evaluative ("full", "explicit") or a quantifier;
  a replacement counts as an insertion only when it replaced articles/determiners;
* "and"/"or" next to a verb joins clauses, not alternatives; numbers ("1/2") are never list items;
* swapping one strength word for another ("all" -> "every") is not a weakening;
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
CLAIM_CUE = re.compile(r"\b(?:" + "|".join([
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
    # added by the lead after reviewing development misses (7 Dec 2026): result verbs of constructive and
    # computational work, general to any field ("characterise" is normalised to "characterize" first)
    r"construct|constructs|constructed|constructing",
    r"compute|computes|computed|computing",
    r"classify|classifies|classified|classifying",
    r"characterize|characterizes|characterized|characterizing",
    r"characterise|characterises|characterised|characterising",
    r"determine|determines|determined|determining",
    r"theorem|theorems|result|results",
    r"for the first time|we present the first",
]) + r")\b")

# (a) restricting phrases. "provided" alone is also an ordinary verb ("data are provided"), so only
# "provided that" counts.
RESTRICTING = ["only", "solely", "provided that", "assuming", "under the assumption", "unless", "except",
               "restricted to", "limited to", "in the case of", "whenever", "if and only if"]
# words that open a new restricting clause or phrase when they arrive with new content
CLAUSE_OPENERS = {"where", "when", "with"}

# Evaluative adjectives praise or describe a result; inserted before a noun they do not restrict its scope
# ("the full spectrum", "an explicit formula"). A modifier insertion needs at least one word outside this list.
EVALUATIVE = frozenset("""
full complete exact explicit rigorous detailed systematic comprehensive thorough careful precise accurate
efficient simple natural clear direct extensive sharp tight rich robust strong significant important novel
unified elegant alternative further additional improved refined extended concrete
""".split())

# Strength words whose loss weakens a claim. "the first" only counts in its claim uses
# ("for the first time", "is/are/present the first"), not in "the first author" or "the first step".
STRENGTH = ["every", "all", "any", "each", "always", "never", "general", "arbitrary", "canonical", "unique",
            "uniquely", "universal", "necessarily", "exactly", "completely", "fully", "entirely", "optimal",
            "for the first time", "is the first", "are the first", "present the first", "report the first"]
# The spec's hedge list, plus "almost" and "nearly": added by the lead after reviewing development misses
# (7 Dec 2026); both are standard hedges in any field.
HEDGES = ["may", "might", "could", "possibly", "likely", "approximately", "partially", "in some cases",
          "to some extent", "almost", "nearly"]

# single strength words and hedges are quantifiers, not scope modifiers: ABSTRACT_CLAIM_WEAKENED judges them
_QUANTIFIERS = frozenset(w for w in STRENGTH + HEDGES if " " not in w)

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


def tokens(sentence: str) -> "list[str]":
    """Normalised tokens: whole inline-math spans, words, numbers and the punctuation that bounds phrases."""
    return _TOK.findall(norm_text(sentence))


def _key(t: str) -> str:
    return stem(t) if t.isalpha() else t


def _content(t: str) -> bool:
    return t not in _PUNCT and t not in STOP and (len(t) > 1 or not t.isalpha())


def _count(phrase: str, toks: "list[str]") -> int:
    p = phrase.split()
    return sum(toks[i:i + len(p)] == p for i in range(len(toks) - len(p) + 1))


def _restricting_count(phrase: str, toks: "list[str]") -> int:
    """Like _count, but "not only" (as in "not only X but also Y") widens rather than restricts."""
    n = _count(phrase, toks)
    return n - _count("not only", toks) if phrase == "only" else n


def is_claim(sentence: str) -> bool:
    """A claim sentence contains a claim cue (word-bounded, case-insensitive)."""
    return CLAIM_CUE.search(norm_text(sentence)) is not None


# A replacement counts as an insertion only when the replaced old words are articles, determiners or
# punctuation ("a regular ring" -> "the complete local regular ring"); replacing "is"/"have" is a verb change.
_DETERMINERS = frozenset("a an the this that these those such its their our his her".split())


def _inserted_spans(old: "list[str]", new: "list[str]"):
    """New-side spans that add text: pure insertions, and replacements of determiners or punctuation."""
    sm = SequenceMatcher(None, [_key(t) for t in old], [_key(t) for t in new], autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "insert" or (op == "replace" and all(t in _DETERMINERS or t in _PUNCT for t in old[i1:i2])):
            yield i2, j1, j2      # i2: the first kept old token after the insertion


def scope_narrowed(old_s: str, new_s: str, generic: frozenset) -> "list[str]":
    """Inserted restricting content, as short descriptions; empty if none."""
    old, new = tokens(old_s), tokens(new_s)
    old_keys = {_key(t) for t in old}
    found = []
    # (a) a restricting phrase that the newer sentence has more often than the older one
    for phrase in RESTRICTING:
        if _restricting_count(phrase, new) > _restricting_count(phrase, old):
            found.append(phrase)

    def fresh(ts):   # new, non-generic content words
        return [t for t in ts if t.isalpha() and _content(t) and _key(t) not in old_keys
                and t not in generic and stem(t) not in generic]

    for i2, j1, j2 in _inserted_spans(old, new):
        span = new[j1:j2]
        # (a) where / when / with opening a phrase that brings new content
        # The phrase must be complete inside the insertion: if the next kept word is a content word, the
        # phrase only re-attaches old content ("for X, with an explicit [rate of convergence]").
        closed = j2 >= len(new) or not _content(new[j2])
        # After a comma the phrase is non-restrictive (", where x is the radius" defines, it does not restrict).
        for k, t in enumerate(span):
            before = span[k - 1] if k > 0 else (new[j1 - 1] if j1 > 0 else "")
            if t in CLAUSE_OPENERS and closed and before != ",":
                words = fresh(span[k + 1:k + 8])
                if words:
                    found.append(" ".join(span[k:k + 1 + 6]).strip())
                    break
        # (b) modifier words inserted directly before a kept content word ("a regular ring" ->
        # "a complete local regular ring"): the 1-3 words right before it, all new, at least one of them
        # neither generic nor evaluative
        mods = []
        for t in reversed(span):
            if not (t.isalpha() and _content(t)):
                break
            mods.insert(0, t)
        if i2 < len(old) and _content(old[i2]) and old[i2].isalpha() and 1 <= len(mods) <= 3 \
                and all(_key(t) not in old_keys for t in mods) \
                and [t for t in fresh(mods) if t not in EVALUATIVE and t not in _QUANTIFIERS]:
            found.append(" ".join(mods) + " [before '" + old[i2] + "']")
    out = []
    for f in found:
        if f not in out:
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
    """List items of the older sentence whose word is gone from the newer sentence AND the newer abstract,
    while another item of the same list is still in the newer sentence. Consistently renamed words
    (see `renames`) are not dropped."""
    renamed = renamed or {}
    old, new = tokens(old_s), tokens(new_s)
    new_keys = {_key(t) for t in new}
    abs_keys = {_key(t) for t in tokens(new_abstract)}
    out = []
    for items in _list_items(old):
        kept = [w for w in items if _key(w) in new_keys]
        gone = [w for w in items if _key(w) not in abs_keys and _key(w) not in renamed
                and w not in generic and stem(w) not in generic]
        if kept and gone:
            out += [w for w in gone if w not in out]
    return out


def claim_weakened(old_s: str, new_s: str) -> "tuple[list[str], list[str]]":
    """(strength words lost, hedges added). A strength word only counts as lost when the sentence's total of
    strength words also fell, so swapping 'all' for 'every' is not a weakening."""
    old, new = tokens(old_s), tokens(new_s)
    so, sn = Counter({w: _count(w, old) for w in STRENGTH}), Counter({w: _count(w, new) for w in STRENGTH})
    lost = [w for w in STRENGTH if so[w] > sn[w]] if sum(so.values()) > sum(sn.values()) else []
    hedged = [w for w in HEDGES if _count(w, new) > _count(w, old)]
    return lost, hedged


def pair_flags(old_s: str, new_s: str, new_abstract: str, generic: frozenset,
               loose_pair: bool = False, renamed: "dict | None" = None) -> "list[tuple]":
    """(code, severity, summary, detail) for one matched sentence pair. `loose_pair` marks a restructured
    sentence paired with its best (similarity < 0.6) match: word alignment is unreliable there, so the
    flags are capped at MEDIUM."""
    if norm_text(old_s) == norm_text(new_s):
        return []
    claim = is_claim(old_s)
    sev = HIGH if (claim and not loose_pair) else MEDIUM
    where = "a claim sentence" if claim else "an abstract sentence"
    out = []
    narrowed = scope_narrowed(old_s, new_s, generic)
    if narrowed:
        out.append(("ABSTRACT_SCOPE_NARROWED", sev, f"restricting content added to {where}",
                    {"inserted": narrowed, "claim_sentence": claim, "loose_pair": loose_pair}))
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
    """Single-word replacements made the same way in at least two matched sentence pairs, and in every
    matched pair whose older sentence held the old word ("integration" -> "composition" throughout).
    The old word must be gone from the newer abstract and the new word absent from the older one.
    One replacement on its own is not evidence of a rename, so it is never treated as one."""
    seen: "dict[str, Counter]" = {}
    holders: Counter = Counter()
    for old_s, new_s in pairs:
        old, new = tokens(old_s), tokens(new_s)
        for k in {_key(t) for t in old if t.isalpha() and _content(t)}:
            holders[k] += 1
        sm = SequenceMatcher(None, [_key(t) for t in old], [_key(t) for t in new], autojunk=False)
        here = {(_key(old[i1]), _key(new[j1])) for op, i1, i2, j1, j2 in sm.get_opcodes()
                if op == "replace" and i2 - i1 == 1 and j2 - j1 == 1 and old[i1].isalpha() and new[j1].isalpha()}
        for o, n in here:       # counted once per sentence pair
            seen.setdefault(o, Counter())[n] += 1
    old_keys = {_key(t) for t in tokens(old_abstract)}
    new_keys = {_key(t) for t in tokens(new_abstract)}
    out = {}
    for o, news in seen.items():
        (n, c), = news.most_common(1)
        if len(news) == 1 and c >= 2 and c == holders[o] and o not in new_keys and n not in old_keys:
            out[o] = n
    return out
