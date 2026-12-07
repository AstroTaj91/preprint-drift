"""The v0.3 cleaner, shared by every resolution (character, word, sentence, claim atom, title).

Why: all seven v0.2 false alarms on its validation sample came from markup read as content: a LaTeX macro
renamed, `\\emph{X}` -> `X`, `(J_H)` -> `($J_H$)`, a URL that arXiv rewrites as "this http URL", a journal
reference replacing an arXiv id. The cleaner removes or unifies all of that before anything is compared, so a
change that survives cleaning is a change in words, numbers or symbols.

Steps, in order (all general rules, no per-paper entries):
 1. Unicode NFKC; accents removed (Schrödinger = Schr\\"odinger = Schrodinger); typographic quotes and dashes
    unified; LaTeX dashes (`--`, `---`) become a hyphen.
 2. Removed outright: URLs and arXiv's "this http(s) URL" placeholder, DOIs, arXiv identifiers, e-mail
    addresses, HTML tags, LaTeX comments, citation/reference commands with their argument (\\cite, \\ref, ...).
 3. Thousands separators removed (1,200 -> 1200). LaTeX unwrapped: `\\frac{a}{b}` -> `a/b`; any `\\command{X}` -> `X` (\\emph, \\textit, \\mathrm, \\mathbb ...);
    `{\\it X}` -> `X`; Greek letters -> their names; relation symbols -> a short ASCII form (`\\le` -> `<=`);
    every other command is a macro fragment and is dropped; `$`, braces, `~` and spacing commands go.
 4. Lower case; "per cent"/"percent" -> "%"; British spellings -> American (the same rule v0.2 used); whitespace collapsed, including
    around brackets and operators, so "( J_H )" and "(J_H)" agree.
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

from .extract import _us_spelling, split_sentences

GREEK = """alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi omicron pi
varpi rho varrho sigma varsigma tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon
Phi Psi Omega""".split()
RELATIONS = {
    "le": "<=", "leq": "<=", "leqslant": "<=", "ge": ">=", "geq": ">=", "geqslant": ">=", "lesssim": "<~",
    "gtrsim": ">~", "ll": "<<", "gg": ">>", "sim": "~", "simeq": "~", "approx": "~", "neq": "!=", "ne": "!=",
    "pm": "+-", "mp": "-+", "times": "x", "to": "->", "rightarrow": "->", "infty": "infinity", "propto": "~",
    "equiv": "=", "cdot": " ", "ldots": "...", "cdots": "...", "dots": "...",
}
# commands whose argument is a pointer, not content
_POINTERS = r"cite[tp]?|citep|citet|ref|eqref|label|url|footnote|thanks"

_URL = re.compile(r"\bthis\s+https?\s+url\b|\bhttps?://\S+|\bwww\.\S+|\\url\{[^{}]*\}", re.IGNORECASE)
_DOI = re.compile(r"\b(?:doi:\s*|https?://(?:dx\.)?doi\.org/)?10\.\d{4,9}/[^\s,;]+", re.IGNORECASE)
_ARXIV = re.compile(r"\barxiv:\s*(?:\d{4}\.\d{4,5}|[a-z\-]+(?:\.[a-z]{2})?/\d{7})(?:v\d+)?"
                    r"|\b\d{4}\.\d{4,5}v\d+\b", re.IGNORECASE)
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_TAG = re.compile(r"</?[a-zA-Z][^<>]{0,200}>")
_COMMENT = re.compile(r"(?<![\\\d])%[A-Za-z][^\n]*?(?=\s[A-Z]|$)")
# a LaTeX comment left in by the authors ("%We further show ..."): % glued to a word, never after a digit
_POINTER = re.compile(r"\\(?:" + _POINTERS + r")\*?(?:\[[^\]]*\])?\{[^{}]*\}")
_ACCENT = re.compile(r"\\[`'^\"~=.]\{?([A-Za-z])\}?|\\[uvHc]\{([A-Za-z])\}")   # \"o, \'{e}, \v{c}
_FRAC = re.compile(r"\\[dt]?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}")
_WRAP = re.compile(r"\\[A-Za-z]+\*?\s*\{([^{}]*)\}")           # \emph{X}, \mathrm{X}, \mathbb{X}
_SWITCH = re.compile(r"\{\\(?:it|bf|rm|sf|tt|em|sl|sc|cal)\s+([^{}]*)\}")
_CMD = re.compile(r"\\([A-Za-z]+)")
_SPACING = re.compile(r"\\[,;:! ]|\\\\")
_QUOTES = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'", "\u2032": "'",
                         "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u00ab": '"', "\u00bb": '"', "`": "'"})
_DASHES = re.compile("[\u2010\u2011\u2012\u2013\u2014\u2015\u2212]|-{2,3}")
_AROUND = re.compile(r"\s*([=<>/^_+])\s*|(?<=[(\[])\s+|\s+(?=[)\]])")
_ESCAPED = re.compile(r"\\([%&_#])")
_WORD = re.compile(r"[a-z]+")


def _strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def _command(m: "re.Match[str]") -> str:
    name = m.group(1)
    if name in GREEK:
        return " " + name.lower() + " "
    if name in RELATIONS:
        return " " + RELATIONS[name] + " "
    return " "                                   # a macro fragment (\claperfdpure, \teff): dropped


@lru_cache(maxsize=4096)
def clean(text: str) -> str:
    """Cleaned, lower-case text used by every v0.3 resolution."""
    s = unicodedata.normalize("NFKC", text or "").translate(_QUOTES)
    s = _COMMENT.sub(" ", s)                     # before \% is un-escaped
    s = _ACCENT.sub(lambda m: m.group(1) or m.group(2), s)
    s = _ESCAPED.sub(r"\1", s).replace("\\$", " ")
    s = re.sub(r"(?<!\\)~", " ", s)               # LaTeX non-breaking space
    s = _strip_accents(s)
    s = _DASHES.sub("-", s)
    for rx in (_URL, _DOI, _ARXIV, _EMAIL, _TAG, _POINTER):
        s = rx.sub(" ", s)
    s = _SPACING.sub(" ", s)
    s = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", s)    # thousands separators: 1,200 = 1200
    for _ in range(4):                           # nested wrappers, innermost first
        s2 = _SWITCH.sub(r"\1", _WRAP.sub(r"\1", _FRAC.sub(r"\1/\2", s)))
        if s2 == s:
            break
        s = s2
    s = _CMD.sub(_command, s)
    s = s.replace("$", "").replace("{", "").replace("}", "")
    s = s.lower()
    s = re.sub(r"\s*\b(?:per\s*cent|percent)\b", "%", s)   # "5 percent" = "5%"
    s = _WORD.sub(lambda m: _us_spelling(m.group(0)), s)
    s = _AROUND.sub(lambda m: m.group(1) or "", s)
    s = re.sub(r"\s+([.,;:!?])", r"\1", s)      # no space before punctuation
    return re.sub(r"\s+", " ", s).strip()


def clean_sentences(abstract: str) -> "list[str]":
    """Split the raw abstract (v0.2 splitter: protects math, abbreviations and decimals), then clean each part."""
    return [c for c in (clean(s) for s in split_sentences(abstract)) if c]
