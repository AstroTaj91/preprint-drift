"""Shared test helpers: a fake web server, a fake clock, and a tiny PDF maker. No network."""

from pathlib import Path

import pytest

from preprint_drift.cli import main

FIX = Path(__file__).parent / "fixtures"
EX, AX = "https://export.arxiv.org", "https://arxiv.org"


def fx(name: str) -> bytes:
    return (FIX / name).read_bytes()


class FakeWeb:
    """Callable with the Fetcher's http_get signature; serves a dict of url -> (status, body)."""

    def __init__(self, routes):
        self.routes, self.calls = dict(routes), []

    def __call__(self, url, headers, timeout):
        self.calls.append(url)
        self.last_headers = headers
        return self.routes.get(url, (404, b""))


class FakeClock:
    """Monotonic clock that only moves when something sleeps."""

    def __init__(self):
        self.t, self.sleeps = 100.0, []

    def now(self):
        return self.t

    def sleep(self, s):
        self.sleeps.append(s)
        self.t += s


def make_pdf(lines):
    """A valid one-page PDF whose text is `lines` (no parentheses allowed in the text)."""
    content = "BT /F1 12 Tf 72 720 Td 14 TL " + " ".join(f"({ln}) Tj T*" for ln in lines) + " ET"
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(content)} >>\nstream\n{content}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


def abs_page(aid, version, title, abstract, history):
    """Synthetic abs page; `history` is a list of (n, 'date string', 'size')."""
    rows = "".join(f"<strong>[v{n}]</strong> {d} ({s})<br/>\n" for n, d, s in history)
    return (f'<html><body><h1 class="title"><span class="descriptor">Title:</span>{title}</h1>'
            f'<blockquote class="abstract"><span class="descriptor">Abstract:</span> {abstract}</blockquote>'
            f'<td class="tablecell comments">c{version}</td>'
            f'<div class="submission-history"><h2>Submission history</h2>{rows}</div></body></html>').encode()


@pytest.fixture(autouse=True)
def _private_default_cache(tmp_path, monkeypatch):
    """Tests must never touch ~/.cache: the default cache dir (also used for the politeness stamp) is private."""
    from preprint_drift import fetch
    monkeypatch.setattr(fetch, "DEFAULT_CACHE", tmp_path / "default-cache")


@pytest.fixture
def web3():
    """Three-version synthetic paper 2601.00001 (HTML route for all versions)."""
    r = {f"{EX}/abs/2601.00001": (200, fx("abs_v3.html"))}
    for n in (1, 2, 3):
        r[f"{EX}/abs/2601.00001v{n}"] = (200, fx(f"abs_v{n}.html"))
        r[f"{AX}/html/2601.00001v{n}"] = (200, fx(f"html_v{n}.html"))
    return FakeWeb(r)


@pytest.fixture
def web_single():
    return FakeWeb({f"{EX}/abs/2601.00002": (200, fx("abs_single.html")),
                    f"{EX}/abs/2601.00002v1": (200, fx("abs_single.html")),
                    f"{AX}/html/2601.00002v1": (200, fx("html_single.html"))})


@pytest.fixture
def run_cli(tmp_path, capsys):
    """run_cli(args, web) -> (exit_code, stdout, stderr). Uses a private cache dir unless given."""
    def _run(args, web, cache=None):
        args = list(args)
        if "--cache-dir" not in args and "--no-cache" not in args:
            args += ["--cache-dir", str(cache or tmp_path / "cache")]
        code = main(args, http_get=web, sleep=lambda s: None)
        out = capsys.readouterr()
        return code, out.out, out.err
    return _run


@pytest.fixture
def records3(web3, tmp_path):
    """The three VersionRecords of the synthetic paper, built through the real fetch+extract path."""
    from preprint_drift.extract import build_record
    from preprint_drift.fetch import Fetcher
    from preprint_drift.ids import parse_id
    f = Fetcher(cache_dir=tmp_path / "c", http_get=web3, sleep=lambda s: None)
    aid = parse_id("2601.00001")
    return [build_record(f.get_version(aid, i)) for i in f.list_versions(aid)]
