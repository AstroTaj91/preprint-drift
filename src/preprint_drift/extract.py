"""Turn the raw pages of one arXiv version into a structured, JSON-friendly VersionRecord."""

from __future__ import annotations

import io
import re
import unicodedata
from functools import lru_cache
from dataclasses import asdict, dataclass, field

from bs4 import BeautifulSoup

from .fetch import RawVersion

_WS = re.compile(r"\s+")
_MATH = re.compile(r"\$[^$]*\$")  # inline math in abstracts / extracted text


def collapse(s: str) -> str:
    return _WS.sub(" ", s or "").strip()


# --------------------------------------------------------------------------
# Record
# --------------------------------------------------------------------------
@dataclass
class VersionRecord:
    version: int
    date: str
    size: str
    route: str                      # "html" | "pdf" | "abs-only"
    title: str = ""
    abstract: str = ""
    abstract_sentences: list = field(default_factory=list)
    comments: str = ""
    headings: list = field(default_factory=list)
    equations: list = field(default_factory=list)   # empty for the PDF route
    text: str = ""                  # full plain text; used for counting, never reported
    acknowledgments: str = ""
    ai_disclosure: list = field(default_factory=list)  # [{"phrase", "context"}]
    body_text: str = ""             # `text` without references and acknowledgments ("" = derive from text)

    def to_dict(self, include_text: bool = False) -> dict:
        d = asdict(self)
        if not include_text:
            d.pop("text")
            d.pop("body_text")
        return d

    def body(self) -> str:
        """Full text without the references/bibliography and acknowledgments sections."""
        return self.body_text or strip_back_matter(self.text)


_ACK_MARK = re.compile(r"(?:(?<=[.\s])|^)(?:[A-Z0-9]+\.?\s+)?(?:Acknowledg(?:e)?ments?|ACKNOWLEDG(?:E)?MENTS?)\b")
_REF_MARK = re.compile(r"(?:(?<=[.\s])|^)(?:[A-Z0-9]+\.?\s+)?(?:References|REFERENCES|Bibliography|BIBLIOGRAPHY)\b")


def strip_back_matter(text: str) -> str:
    """Flat-text heuristic: the body ends at the first 'Acknowledg(e)ments' or the last 'References' /
    'Bibliography' marker (capitalised, so ordinary prose does not trigger it)."""
    text = text or ""
    cut = len(text)
    refs = list(_REF_MARK.finditer(text))
    if refs:
        cut = refs[-1].start()
    acks = list(_ACK_MARK.finditer(text))
    if acks:
        cut = min(cut, acks[0].start())
    return text[:cut].strip()


# --------------------------------------------------------------------------
# Sentence splitting
# --------------------------------------------------------------------------
_ABBREVIATIONS = ["e.g.", "i.e.", "et al.", "Fig.", "Figs.", "Eq.", "Eqs.", "Ref.", "Refs.",
                  "Sec.", "Secs.", "vs.", "cf.", "approx.", "resp.", "Dr.", "Prof."]
_ABBR_RE = re.compile(
    r"(?<![A-Za-z])(?:" + "|".join(re.escape(a) for a in _ABBREVIATIONS) + ")", re.IGNORECASE
)
# A sentence ends at . ! ? followed by space and something that looks like a sentence start.
_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\x02\"'(\[])")


_MATH_ANY = re.compile(r"\$\$.+?\$\$|\$[^$]*\$", re.DOTALL)  # display $$..$$ first, then inline $..$


def split_sentences(text: str) -> "list[str]":
    """Split on sentence ends, but never inside abbreviations, decimals or $inline$ / $$display$$ math."""
    stash: "list[str]" = []

    def hide_math(m):
        stash.append(m.group(0))
        return f"\x02{len(stash) - 1}\x03"

    s = collapse(text).replace("\\$", "\x04")           # an escaped dollar sign is a currency sign
    s = _MATH_ANY.sub(hide_math, s)
    s = _ABBR_RE.sub(lambda m: m.group(0).replace(".", "\x01"), s)  # protect abbreviation dots
    parts = _SPLIT_RE.split(s)  # decimals like 3.5 have no space after the dot, so are safe

    def restore(p: str) -> str:
        p = p.replace("\x01", ".")
        p = re.sub(r"\x02(\d+)\x03", lambda m: stash[int(m.group(1))], p)
        return p.replace("\x04", "\\$").strip()

    return [r for r in (restore(p) for p in parts) if r]


# --------------------------------------------------------------------------
# Math helpers
# --------------------------------------------------------------------------
def normalise_equation(latex: str) -> str:
    """Canonical form for comparing display equations across versions."""
    s = re.sub(r"\\label\{[^}]*\}", "", latex or "")
    s = re.sub(r"\\displaystyle", "", s)
    s = re.sub(r"\\[,;!]", "", s)
    s = collapse(s)
    s = re.sub(r"\s*([=+\-*/^_{}()\[\],<>|&])\s*", r"\1", s)  # spaces beside symbols are noise
    return s.rstrip(" .,;")


_WRAPPERS = re.compile(
    r"\\(?:operatorname\*?|mathrm|mathit|mathbf|mathsf|mathtt|mathcal|text|textrm|textit|textbf)\s*\{([^{}]*)\}")
_FONT_SWITCH = re.compile(r"\{\\(?:rm|it|bf|sf|tt|cal)\s+([^{}]*)\}")   # {\rm X}
_LATEX_NOISE = re.compile(r"\\(?:left|right|displaystyle)(?![a-z])|\\[,;!:]|\\q?quad(?![a-z])")
_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
_SCRIPT_BRACES = re.compile(r"([_^])\{(\w+)\}")
_DASHES = "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"      # hyphens, en/em dashes, minus sign
_MATH_SPAN = re.compile(r"\$\$.+?\$\$|\$[^$]*\$", re.DOTALL)
_WORD_HYPHEN = re.compile(r"(?<=[a-z0-9])-(?=[a-z])|(?<=[a-z])-(?=\d)|(?<=\s)-(?=\s)")


_BR_US = {
    "grey": "gray", "greys": "grays", "greyscale": "grayscale", "defence": "defense", "licence": "license",
    "licences": "licenses", "offence": "offense", "programme": "program", "programmes": "programs",
    "catalogue": "catalog", "catalogues": "catalogs", "aluminium": "aluminum", "sulphur": "sulfur",
    "sulphate": "sulfate", "tyre": "tire", "tyres": "tires", "haemoglobin": "hemoglobin",
    "oestrogen": "estrogen", "manoeuvre": "maneuver", "manoeuvres": "maneuvers", "ageing": "aging",
    "artefact": "artifact", "artefacts": "artifacts", "analogue": "analog", "analogues": "analogs",
    "fulfil": "fulfill", "enrol": "enroll", "whilst": "while", "amongst": "among", "towards": "toward",
    "sceptical": "skeptical", "sceptic": "skeptic", "cosy": "cozy", "plough": "plow", "mould": "mold",
    "moulds": "molds", "tonne": "ton", "tonnes": "tons", "kerb": "curb", "storey": "story",
}
_RE_ER = re.compile(r"^(centr|metr|fibr|litr|calibr|lustr|theatr|spectr|sabr|goitr|meagr)e(s|d)?$")
_LL = re.compile(r"^(model|label|travel|cancel|fuel|signal|channel|level|marshal|totall?|pencil|counsel)l(ed|ing|er|ers)$")
_OUR_EXC = {"flour", "scour", "contour", "detour", "devour", "amour", "paramour", "troubadour"}
_OUR = re.compile(r"^([a-z]{2,})our(s|ed|ing|ful|less|able|ite|ites|ist|ists)?$")
_ISE_EXC = set("""rise arise precise noise exercise promise raise wise expertise advise surprise premise concise
comprise compromise enterprise revise supervise devise franchise disguise merchandise paradise treatise demise
cruise praise poise bruise despise improvise televise excise incise otherwise likewise clockwise anise chastise
apprise guise mortise porpoise tortoise turquoise valise reprise""".split())
_ISE = re.compile(r"^([a-z]{3,})is(e|ed|es|ing|ation|ations)$")
_YSE = re.compile(r"^([a-z]{2,})ys(e|ed|es|ing)$")


def _us_spelling(w: str) -> str:
    """British -> American for one lower-case word: a small map plus our/or, ise/ize, yse/yze, re/er, ll rules."""
    if w in _BR_US:
        return _BR_US[w]
    m = _RE_ER.match(w)
    if m:
        return m.group(1) + "er" + (m.group(2) or "")
    m = _LL.match(w)
    if m:
        return m.group(1) + m.group(2)
    m = _OUR.match(w)
    if m and (m.group(1) + "our") not in _OUR_EXC:
        return m.group(1) + "or" + (m.group(2) or "")
    m = _ISE.match(w)
    if m and (m.group(1) + "ise") not in _ISE_EXC:
        return m.group(1) + "iz" + m.group(2)
    m = _YSE.match(w)
    if m:
        return m.group(1) + "yz" + m.group(2)
    return w


_WORD = re.compile(r"[a-z]+")
_PERCENT = re.compile(r"\s*\b(?:per\s*cent|percent)\b|\s+%", re.IGNORECASE)


def latex_dashes(s: str) -> str:
    """LaTeX '---' and '--' in prose are an em dash and an en dash."""
    return (s or "").replace("---", "\u2014").replace("--", "\u2013")


@lru_cache(maxsize=256)
def norm_text(s: str) -> str:
    """The one normalisation used for every comparison (sentences, terms, watch terms, numbers).

    NFKC (fixes ligatures), lower case, LaTeX font wrappers unwrapped (`{\\rm X}`, `\\mathrm{X}`,
    `\\operatorname{X}`, `\\text{X}` -> X), thousands separators removed, hyphens and dashes between
    words turned into spaces (a minus sign in front of a number is kept), whitespace removed inside
    math, other whitespace collapsed.
    """
    s = unicodedata.normalize("NFKC", s or "").lower().replace("\\$", "\u00a4")
    for _ in range(3):                                   # nested wrappers
        s = _FONT_SWITCH.sub(r"\1", _WRAPPERS.sub(r"\1", s))
    s = _LATEX_NOISE.sub("", s)
    s = _THOUSANDS.sub("", s)
    s = _SCRIPT_BRACES.sub(r"\1\2", s)                   # _{2} -> _2

    def prose(seg: str) -> str:
        seg = latex_dashes(seg)                                               # "3--5%" is the range 3-5%
        seg = re.sub(r"(?<![\w.])[" + _DASHES + r"](?=\d)", "-", seg)          # en dash / minus before a number
        seg = re.sub("[" + _DASHES[:-1] + "]", " ", seg)                      # dashes -> space
        seg = _PERCENT.sub("%", seg)                                          # per cent / percent -> %
        seg = _WORD.sub(lambda m: _us_spelling(m.group(0)), seg)              # British -> American
        seg = _WORD_HYPHEN.sub(" ", seg)                                      # closed-form -> closed form
        return seg.replace("\u2212", "-")

    out, last = [], 0
    for m in _MATH_SPAN.finditer(s):
        out.append(prose(s[last:m.start()]))
        out.append(re.sub(r"\s+", "", m.group(0).replace("\u2212", "-").replace("\\pm", "\u00b1")))
        last = m.end()
    out.append(prose(s[last:]))
    return collapse("".join(out))


search_form = norm_text   # older name


def stem(w: str) -> str:
    """Light stemming: strip ing / ed / ly / es / s, a final e, and fold y -> i."""
    for suf in ("ing", "ed", "ly", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3 and not (suf == "s" and w.endswith("ss")):
            w = w[: -len(suf)]
            break
    if len(w) > 3 and w.endswith("e"):
        w = w[:-1]
    if len(w) > 3 and w.endswith("y"):
        w = w[:-1] + "i"
    return w


def count_term(text: str, term: str, whole_token: bool = False) -> int:
    """Case-insensitive literal count of `term` in `text`, both normalised with norm_text."""
    t = norm_text(term)
    if not t:
        return 0
    hay = norm_text(text)
    if whole_token:  # used for numbers, so "5" does not match inside "15"
        return len(re.findall(r"(?<![\w.])" + re.escape(t) + r"(?!\w|\.\d)", hay))
    return hay.count(t)


# --------------------------------------------------------------------------
# AI-assistance disclosures (reported, never judged)
# --------------------------------------------------------------------------
_AI_RE = re.compile(
    r"\b(?:"
    r"GPT-[3-6](?:\.\d+)?(?:\s+(?-i:[A-Z][\w-]*))?"          # GPT-4, GPT-6 Astra
    r"|ChatGPT|OpenAI\s+o[13]\b|\bo[13]-(?:mini|preview|pro)"
    r"|Claude|Anthropic|Gemini|Bard|Copilot|Llama|Mistral|DeepSeek|Grok|Qwen"
    r"|large\s+language\s+models?|LLMs?|AI\s+assistants?|AI\s+models?"
    r"|language\s+models?|generative\s+AI"
    r")\b",
    re.IGNORECASE,
)


def _context(text: str, start: int, end: int, pad: int = 60) -> str:
    """About 120 characters around a hit, trimmed so no word is cut in half."""
    lo, hi = max(0, start - pad), min(len(text), end + pad)
    left, hit, right = text[lo:start], text[start:end], text[end:hi]
    if lo > 0 and " " in left:
        left = left[left.index(" ") + 1:]
    if hi < len(text) and " " in right:
        right = right[:right.rindex(" ")]
    return left + hit + right


# Names that are also ordinary words or people ("Claude Shannon", the Gemini constellation, a llama)
# count only with a model or company context word.
_AMBIGUOUS = {"claude", "gemini", "llama"}
_NEXT_MODEL = re.compile(
    r"\s*(?:\d|v\d|opus|sonnet|haiku|instant|code\b|pro\b|flash|ultra|nano|advanced|ai\b|llm|model|chatbot)",
    re.IGNORECASE)
_NEAR_MODEL = re.compile(
    r"anthropic|openai|deepmind|google|meta ai|\bllms?\b|large language model|chatbot|generative ai|"
    r"ai assistant|ai model|\bprompt|language model|\bmodels?\b", re.IGNORECASE)
_PERSON = re.compile(
    r"\s+(?:e\.?\s+)?shannon\b|\s+(?:north|south|observatory|planet|gmos|telescope|constellation|twins?)\b",
    re.IGNORECASE)
_VERB_BEFORE = re.compile(
    r"(?:thank|thanks|thanked|assisted by|help from|help of|using|used|queried|prompted)\s+$", re.IGNORECASE)


def _ambiguous_ok(text: str, start: int, end: int) -> bool:
    """True when an ambiguous name (Claude, Gemini, Llama) is used as an AI model."""
    after = text[end:end + 40]
    if _PERSON.match(after):
        return False
    if _NEXT_MODEL.match(after) or _VERB_BEFORE.search(text[max(0, start - 20):start]):
        return True
    return bool(_NEAR_MODEL.search(text[max(0, start - 60):end + 60]))


def find_ai_disclosure(*texts: str, max_hits: int = 30) -> "list[dict]":
    """Every pattern hit with ~120 characters of surrounding context."""
    hits, seen = [], set()
    for text in texts:
        text = collapse(text)
        for m in _AI_RE.finditer(text):
            if m.group(0).lower() in _AMBIGUOUS and not _ambiguous_ok(text, m.start(), m.end()):
                continue
            ctx = _context(text, m.start(), m.end())
            key = (m.group(0).lower(), ctx)
            if key not in seen:
                seen.add(key)
                hits.append({"phrase": m.group(0), "context": ctx})
    return hits[:max_hits]


# --------------------------------------------------------------------------
# abs page
# --------------------------------------------------------------------------
def parse_abs(html: str) -> dict:
    """Title, abstract, comments and subjects from an arXiv abs page."""
    soup = BeautifulSoup(html, "html.parser")

    def block(selector: str, meta: str = "") -> str:
        el = soup.select_one(selector)
        if el is not None:
            for d in el.select(".descriptor"):
                d.decompose()
            return collapse(el.get_text())
        if meta:
            tag = soup.find("meta", attrs={"name": meta})
            if tag and tag.get("content"):
                return collapse(tag["content"])
        return ""

    return {
        "title": block("h1.title", "citation_title"),
        "abstract": block("blockquote.abstract", "citation_abstract"),
        "comments": block("td.comments"),
        "subjects": block("td.subjects"),
    }


# --------------------------------------------------------------------------
# Full text: LaTeXML HTML
# --------------------------------------------------------------------------
_HEADING_CLASSES = re.compile(
    r"ltx_title_(?:section|subsection|subsubsection|appendix|acknowledgements)\b")


def parse_html(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")

    # Display equations, from LaTeXML's `alttext` (collected before math is flattened).
    equations = []
    for m in soup.find_all("math"):
        in_eq = m.find_parent(class_=re.compile(r"ltx_equation|ltx_eqn")) is not None
        if m.get("display") == "block" or in_eq:
            eq = normalise_equation(m.get("alttext", ""))
            if eq:
                equations.append(eq)

    # Flatten every math element to $alttext$ so counts and AI patterns see it as text.
    for m in soup.find_all("math"):
        m.replace_with(f"${m.get('alttext', '')}$")
    for a in soup.select(".ltx_abstract"):  # abstract comes from the abs page; avoid double counting
        a.decompose()

    headings = [collapse(h.get_text(" ")) for h in soup.find_all(["h2", "h3", "h4", "h5", "h6"])
                if _HEADING_CLASSES.search(" ".join(h.get("class", [])))]

    ack = ""
    el = soup.select_one(".ltx_acknowledgements")
    if el is None:
        for h in soup.find_all(["h2", "h3", "h4", "h5", "h6"]):
            if re.match(r"\s*(?:[\dA-Z.]+\s+)?acknowledg", h.get_text(" "), re.IGNORECASE):
                el = h.find_parent("section") or h.parent
                break
    if el is not None:
        ack = collapse(el.get_text(" "))

    full = collapse(soup.get_text(" "))
    # body-only text: drop the acknowledgments and bibliography blocks (structurally, then by heading)
    if el is not None:
        el.decompose()
    for b in soup.select(".ltx_bibliography"):
        b.decompose()
    for h in soup.find_all(["h2", "h3", "h4", "h5", "h6"]):
        if re.match(r"\s*(?:[\dA-Z.]+\s+)?(?:references|bibliography)\s*$", h.get_text(" "), re.IGNORECASE):
            (h.find_parent("section") or h.parent).decompose()
    return {"headings": headings, "equations": equations, "text": full,
            "body_text": collapse(soup.get_text(" ")), "acknowledgments": ack}


# --------------------------------------------------------------------------
# Full text: PDF fallback (plain text only; equations are not recoverable)
# --------------------------------------------------------------------------
_PDF_HEADING = re.compile(r"^(?:\d+(?:\.\d+)*\.?|[A-Z]\.)\s+[A-Z][^.\n]{2,80}$")


def parse_pdf(data: bytes) -> dict:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    raw = "\n".join((page.extract_text() or "") for page in reader.pages)
    headings = [ln.strip() for ln in raw.splitlines() if _PDF_HEADING.match(ln.strip())]
    ack = ""
    m = re.search(r"^\s*acknowledg\w*\b", raw, re.IGNORECASE | re.MULTILINE)
    if m:
        ack = collapse(raw[m.start(): m.start() + 1500])
    return {"headings": headings, "equations": [], "text": collapse(raw), "acknowledgments": ack,
            "body_text": strip_back_matter(collapse(raw))}


# --------------------------------------------------------------------------
# Assemble
# --------------------------------------------------------------------------
def build_record(raw: RawVersion) -> VersionRecord:
    meta = parse_abs(raw.abs_html)
    parts = {"headings": [], "equations": [], "text": "", "acknowledgments": "", "body_text": ""}
    route = raw.route
    if route == "html" and raw.full is not None:
        parts = parse_html(raw.full)
    elif route == "pdf" and raw.full is not None:
        try:
            parts = parse_pdf(raw.full)
        except Exception:  # a corrupt PDF must not stop the run; degrade to abs-only
            route = "abs-only"
    return VersionRecord(
        version=raw.info.version,
        date=raw.info.date,
        size=raw.info.size,
        route=route,
        title=meta["title"],
        abstract=meta["abstract"],
        abstract_sentences=split_sentences(meta["abstract"]),
        comments=meta["comments"],
        headings=parts["headings"],
        equations=parts["equations"],
        text=parts["text"],
        acknowledgments=parts["acknowledgments"],
        body_text=parts["body_text"],
        ai_disclosure=find_ai_disclosure(meta["abstract"], meta["comments"], parts["text"]),
    )
