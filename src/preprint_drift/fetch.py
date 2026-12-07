"""Polite arXiv fetcher with an on-disk cache.

Rules followed (arXiv's guidance for automated access):
  * a User-Agent that names the tool and its repo,
  * at least MIN_INTERVAL seconds between network requests,
  * retries with backoff on 429/5xx (at most MAX_RETRIES),
  * the export.arxiv.org host is tried first for abs pages (for the version list both hosts are
    asked and the longer list wins, because the export mirror can lag).

Versions are immutable, so cached version files never expire; a failed or empty full-text fetch is stored only as a retry marker. The version list
(`listing.html`) can change, so it is re-fetched each run unless `offline=True`.
"""

from __future__ import annotations

import email.utils
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from bs4 import BeautifulSoup

from . import REPO_URL, __version__
from .ids import ArxivId


def pdf_is_complete(data: bytes) -> bool:
    """True when the PDF ends with %%EOF and pypdf can open it (a cut-off download is neither)."""
    if b"%%EOF" not in data[-2048:]:
        return False
    try:
        import io

        from pypdf import PdfReader
        return len(PdfReader(io.BytesIO(data)).pages) >= 0
    except Exception:
        return False

USER_AGENT = f"preprint-drift/{__version__} (+{REPO_URL})"
MIN_INTERVAL = 3.0   # seconds between network requests
TIMEOUT = 60         # seconds per request
MAX_RETRIES = 3
EXPORT = "https://export.arxiv.org"
MAIN = "https://arxiv.org"
DEFAULT_CACHE = Path.home() / ".cache" / "preprint-drift"

# An injectable transport: (url, headers, timeout) -> (status_code, body_bytes).
HttpGet = Callable[[str, dict, float], "tuple[int, bytes]"]


class FetchError(Exception):
    """Anything that stops us getting the data (network, missing cache, bad id)."""


@dataclass
class VersionInfo:
    version: int
    date: str   # ISO 8601 (UTC) when parseable, else the raw string
    size: str   # e.g. "98 KB"


@dataclass
class RawVersion:
    info: VersionInfo
    abs_html: str
    route: str                      # "html" | "pdf" | "abs-only"
    full: "str | bytes | None"      # HTML text, PDF bytes, or None


def _requests_get(url: str, headers: dict, timeout: float) -> "tuple[int, bytes]":
    import requests  # imported lazily so tests never need the network stack

    r = requests.get(url, headers=headers, timeout=timeout)
    return r.status_code, r.content


def parse_history(html: str) -> "list[VersionInfo]":
    """Parse the 'Submission history' block of an arXiv abs page."""
    div = BeautifulSoup(html, "html.parser").select_one("div.submission-history")
    if div is None:
        return []
    text = div.get_text(" ", strip=True)
    out = []
    for m in re.finditer(r"\[v(\d+)\]\s*(.+?)\s*\(([^)]*)\)", text):
        out.append(VersionInfo(int(m.group(1)), _iso(m.group(2)), m.group(3).strip()))
    return sorted(out, key=lambda v: v.version)


def _iso(raw: str) -> str:
    try:
        return email.utils.parsedate_to_datetime(raw).isoformat()
    except (TypeError, ValueError):
        return raw


class Fetcher:
    def __init__(
        self,
        cache_dir: "Path | str | None" = None,
        use_cache: bool = True,
        offline: bool = False,
        http_get: "HttpGet | None" = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.time,
        progress: "Callable[[str], None] | None" = None,
    ):
        self.root = Path(cache_dir) if cache_dir else DEFAULT_CACHE
        self.use_cache = use_cache
        self.offline = offline
        self._http_get = http_get or _requests_get
        self._sleep = sleep
        self._clock = clock
        self._progress = progress
        self._last: "float | None" = None
        self._stamp_loaded = False
        self.requests = 0      # network requests made
        self.cache_hits = 0    # files served from cache
        self.events: "list[str]" = []  # fallbacks worth telling the user about

    # ---- low level -------------------------------------------------------
    def _say(self, msg: str) -> None:
        if self._progress:
            self._progress(msg)

    def _stamp_path(self) -> Path:
        """Where the time of the last request is kept, so the gap also holds between runs.

        One fixed place (the default cache directory), whatever --cache-dir or --no-cache say, so two
        runs with different cache directories still keep the gap.
        """
        return DEFAULT_CACHE / ".last_request"

    def _pace(self) -> None:
        """Sleep until MIN_INTERVAL has passed since the last request (this run or an earlier one)."""
        if self._last is None and not self._stamp_loaded:
            self._stamp_loaded = True
            try:
                self._last = float(self._stamp_path().read_text().strip())
            except (OSError, ValueError):
                pass
        if self._last is not None:
            # A stamp from the future (clock change, other clock) just means "wait the full gap".
            wait = min(MIN_INTERVAL, MIN_INTERVAL - (self._clock() - self._last))
            if wait > 0:
                self._sleep(wait)

    def _mark(self) -> None:
        self._last = self._clock()
        try:
            path = self._stamp_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(repr(self._last))
        except OSError:
            pass   # a read-only cache must not stop a run

    def _request(self, url: str) -> "tuple[int, bytes]":
        """GET with pacing and retry. Returns (status, body) for any non-429/5xx status."""
        reason = ""
        for attempt in range(MAX_RETRIES + 1):
            self._pace()
            try:
                status, body = self._http_get(url, {"User-Agent": USER_AGENT}, TIMEOUT)
            except OSError as exc:  # requests exceptions derive from OSError
                status, body, reason = -1, b"", str(exc)
            self._mark()
            self.requests += 1
            if status != -1 and status != 429 and status < 500:
                return status, body
            reason = reason or f"HTTP {status}"
            if attempt < MAX_RETRIES:
                self._sleep(5 * 2 ** attempt)  # backoff: 5 s, 10 s, 20 s
        raise FetchError(f"giving up on {url} after {MAX_RETRIES + 1} attempts ({reason})")

    def _get_text(self, urls: "list[str]") -> "tuple[str, str]":
        """First 200 response among urls -> (text, url). Raises FetchError otherwise."""
        statuses = []
        for url in urls:
            status, body = self._request(url)
            if status == 200:
                return body.decode("utf-8", errors="replace"), url
            statuses.append(f"{status} {url}")
        raise FetchError("not available from arXiv (" + "; ".join(statuses) + ")")

    # ---- cache -----------------------------------------------------------
    def _dir(self, aid: ArxivId, version: "int | None" = None) -> Path:
        d = self.root / aid.safe
        return d / f"v{version}" if version else d

    def _read(self, path: Path) -> "bytes | None":
        if self.use_cache and path.exists():
            self.cache_hits += 1
            return path.read_bytes()
        return None

    def _clear_marker(self, d: Path) -> None:
        if self.use_cache:
            try:
                (d / "full.none").unlink()
            except OSError:
                pass

    def _write(self, path: Path, data: bytes) -> None:
        if self.use_cache:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

    # ---- public ----------------------------------------------------------
    def list_versions(self, aid: ArxivId) -> "list[VersionInfo]":
        listing = self._dir(aid) / "listing.html"
        if self.offline:
            if not self.use_cache:
                raise FetchError("--offline needs the cache; do not combine it with --no-cache")
            data = self._read(listing)
            if data is None:
                raise FetchError(
                    f"offline: the version list for {aid.base} is not in the cache "
                    f"({self.root}); run once without --offline first"
                )
            html = data.decode("utf-8", errors="replace")
            self.events.append("offline: the version list comes from the cache and may be stale "
                               "(newer versions may exist on arXiv)")
        else:
            self._say(f"fetching version list for {aid.base}")
            # DELIBERATE DEVIATION from "export first, stop there": ask both hosts and keep the page
            # with the most versions. The export mirror can lag behind arxiv.org (seen live on
            # 7 Dec 2026: export listed only v1 of a 3-version paper). Costs one extra request per run.
            html, best, lengths, silent = "", 0, {}, []
            for host in (EXPORT, MAIN):
                try:
                    status, body = self._request(f"{host}/abs/{aid.base}")
                except FetchError:   # one host being down is fine if the other answers
                    silent.append(host)
                    continue
                page = body.decode("utf-8", errors="replace")
                n = len(parse_history(page)) if status == 200 else 0
                lengths[host] = n
                if status != 200:
                    silent.append(host)
                if n > best:
                    html, best = page, n
            if not html:
                raise FetchError(f"could not read a submission history for {aid.base} "
                                 "(unknown id, or arXiv changed its page layout)")
            names = {EXPORT: "export.arxiv.org mirror", MAIN: "arxiv.org"}
            for host in silent:
                self.events.append(f"the {names[host]} did not answer with a version list; used the other host")
            if MAIN in silent:
                self.events.append("only the export.arxiv.org mirror's version list was available; "
                                   "the mirror can lag, so newer versions may be missing")
            elif EXPORT not in silent and lengths.get(EXPORT, 0) < lengths.get(MAIN, 0):
                self.events.append(f"the export.arxiv.org mirror listed {lengths[EXPORT]} version(s) but "
                                   f"arxiv.org listed {lengths[MAIN]}; used the arxiv.org list")
            self._write(listing, html.encode("utf-8"))
        versions = parse_history(html)
        if not versions:
            raise FetchError(f"no versions found in the cached listing for {aid.base}")
        return versions

    def get_version(self, aid: ArxivId, info: VersionInfo, abstract_only: bool = False) -> RawVersion:
        """abstract_only: fetch (or read from cache) only the abs page; the full text is never requested."""
        n, d = info.version, self._dir(aid, info.version)
        vid = f"{aid.base}v{n}"

        # 1. metadata page
        data = self._read(d / "abs.html")
        if data is None:
            if self.offline:
                raise FetchError(f"offline: {vid} metadata is not in the cache ({d})")
            self._say(f"fetching {vid} metadata")
            text, _ = self._get_text([f"{EXPORT}/abs/{vid}", f"{MAIN}/abs/{vid}"])
            data = text.encode("utf-8")
            self._write(d / "abs.html", data)
        abs_html = data.decode("utf-8", errors="replace")
        if abstract_only:
            return RawVersion(info, abs_html, "abs-only", None)

        # 2. full text: cache first, then HTML, then PDF, else abs-only
        for name, route in (("full.html", "html"), ("full.pdf", "pdf")):
            data = self._read(d / name)
            if data is not None:
                return RawVersion(info, abs_html, route, data.decode("utf-8", "replace") if route == "html" else data)
        if self.offline:
            # full.none is only a "nothing usable last time" marker: online runs retry, offline runs trust it
            if self._read(d / "full.none") is not None:
                return RawVersion(info, abs_html, "abs-only", None)
            raise FetchError(f"offline: {vid} full text is not in the cache ({d})")

        self._say(f"fetching {vid} full text (HTML)")
        h_status, h_body = self._request(f"{MAIN}/html/{vid}")
        html = h_body.decode("utf-8", errors="replace")
        if h_status == 200 and re.search(r"ltx_document|ltx_page_main|<article", html):
            self._write(d / "full.html", h_body)
            self._clear_marker(d)
            return RawVersion(info, abs_html, "html", html)

        self.events.append(f"v{n}: HTML unavailable (HTTP {h_status}), tried the PDF")
        self._say(f"fetching {vid} full text (PDF)")
        p_status, p_body = self._request(f"{MAIN}/pdf/{vid}")
        if p_status == 200 and p_body.startswith(b"%PDF") and not pdf_is_complete(p_body):
            self.events.append(f"v{n}: the PDF download looks truncated (no %%EOF or unreadable); not cached")
            p_status = "truncated"
        if p_status == 200 and p_body.startswith(b"%PDF"):
            self._write(d / "full.pdf", p_body)
            self._clear_marker(d)
            return RawVersion(info, abs_html, "pdf", p_body)

        if p_status != "truncated":
            self.events.append(f"v{n}: PDF unavailable (HTTP {p_status}), using the abstract page only")
        # Never final: a non-PDF 200, an empty body or a 404 may be transient. The marker is retried on
        # the next online run and only trusted by --offline.
        self._write(d / "full.none", b"retry on next online run")
        return RawVersion(info, abs_html, "abs-only", None)
