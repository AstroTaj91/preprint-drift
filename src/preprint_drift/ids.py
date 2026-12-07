"""Parse and normalise arXiv identifiers (new style, old style, URLs, optional vN)."""

from __future__ import annotations

import re
from dataclasses import dataclass

_NEW = r"\d{4}\.\d{4,5}"                       # 2611.34924
_OLD = r"[a-z\-]+(?:\.[A-Z]{2})?/\d{7}"        # hep-th/9901001, math.GT/0309136
_ID = re.compile(rf"^(?P<base>{_NEW}|{_OLD})(?:v(?P<ver>\d+))?$")
# abs / pdf / html URLs on arxiv.org or export.arxiv.org, optional .pdf, query or fragment.
_URL = re.compile(
    r"^(?:https?://)?(?:www\.|export\.)?arxiv\.org/(?:abs|pdf|html)/(?P<rest>.+?)"
    r"(?:\.pdf)?/?(?:[?#].*)?$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ArxivId:
    base: str                  # e.g. "2611.34924" or "hep-th/9901001"
    version: int | None = None  # the vN the user typed, if any

    @property
    def safe(self) -> str:
        """Base id usable as a directory name."""
        return self.base.replace("/", "_")

    def __str__(self) -> str:
        return self.base if self.version is None else f"{self.base}v{self.version}"


def parse_id(text: str) -> ArxivId:
    """Return an ArxivId or raise ValueError with a readable message."""
    s = (text or "").strip()
    m = _URL.match(s)
    if m:
        s = m.group("rest")
    s = re.sub(r"^arxiv:", "", s, flags=re.IGNORECASE)
    m = _ID.match(s)
    if not m:
        raise ValueError(f"not a recognisable arXiv id or URL: {text!r}")
    ver = m.group("ver")
    return ArxivId(m.group("base"), int(ver) if ver else None)
