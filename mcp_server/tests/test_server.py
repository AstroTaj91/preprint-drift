"""Tests for the preprint-drift MCP server. No network: arXiv pages come from the core test fixtures."""

import json
import subprocess
import sys
from pathlib import Path

import anyio
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "src"))

from conftest import AX, EX, FakeWeb, fx  # noqa: E402  (core test helpers)
from preprint_drift.cli import main as core_main  # noqa: E402

from preprint_drift_mcp import server  # noqa: E402
from preprint_drift_mcp.citation import PAPER_DOI, SOFTWARE_DOI, citation, run_id_for  # noqa: E402


def web3():
    r = {f"{EX}/abs/2601.00001": (200, fx("abs_v3.html"))}
    for n in (1, 2, 3):
        r[f"{EX}/abs/2601.00001v{n}"] = (200, fx(f"abs_v{n}.html"))
        r[f"{AX}/html/2601.00001v{n}"] = (200, fx(f"html_v{n}.html"))
    return FakeWeb(r)


@pytest.fixture
def warm_cache(tmp_path, capsys):
    """Run the core tool once against the fake web so the cache holds the 3-version fixture paper.
    Returns (cache_dir, the report the core tool produced)."""
    cache = tmp_path / "cache"
    code = core_main(["2601.00001", "--json", "-", "--quiet", "--cache-dir", str(cache)],
                     http_get=web3(), sleep=lambda s: None)
    assert code in (0, 1)
    return cache, json.loads(capsys.readouterr().out)


# ---------------------------------------------------------------- citation block
def test_citation_names_author_dois_and_version():
    c = citation()
    assert c["author"] == "Taj Sarin" and c["affiliation"] == "Tempus Innovation Corp."
    assert c["software_doi"] == SOFTWARE_DOI and c["paper_doi"] == PAPER_DOI
    assert SOFTWARE_DOI in c["how_to_cite"] and PAPER_DOI in c["method_paper"]
    assert c["orcid"].endswith("0009-0007-4277-7204")
    from preprint_drift import __version__
    assert c["tool_version"] == __version__ and f"version = {{{__version__}}}" in c["bibtex"]
    assert "run_id" not in c


def test_run_id_is_stable_and_ignores_generation_time(warm_cache):
    _, report = warm_cache
    other = dict(report, generated_at="1999-01-01T00:00:00+00:00")
    assert run_id_for(report) == run_id_for(other)
    assert run_id_for(report).startswith("pd-") and len(run_id_for(report)) == 15
    changed = json.loads(json.dumps(report))
    changed["first_to_latest"]["flags"] = []
    assert run_id_for(changed) != run_id_for(report)


# ---------------------------------------------------------------- argument building
def test_cli_argv_passes_options_through():
    argv = server._cli_argv("2601.00001", ["  E=mc^2 ", "", "Li_2"], 1, 3, True, "/tmp/c")
    assert argv[:2] == [sys.executable, "-c"]
    assert argv[3:7] == ["2601.00001", "--json", "-", "--quiet"]
    assert argv.count("--watch") == 2 and "E=mc^2" in argv and "Li_2" in argv
    assert argv[argv.index("--from") + 1] == "1" and argv[argv.index("--to") + 1] == "3"
    assert "--offline" in argv and argv[argv.index("--cache-dir") + 1] == "/tmp/c"


def test_cache_dir_from_environment(monkeypatch):
    monkeypatch.setenv("PREPRINT_DRIFT_CACHE", "/tmp/envcache")
    argv = server._cli_argv("2601.00001", None, None, None, False)
    assert argv[argv.index("--cache-dir") + 1] == "/tmp/envcache"


# ---------------------------------------------------------------- result shaping (fake runner)
def test_bad_id_is_an_error_without_running_anything():
    calls = []
    out = server.run_check("not-an-id", runner=lambda a, t: calls.append(a))
    assert out["result"] == "error" and out["report"] is None and not calls
    assert out["cite"]["software_doi"] == SOFTWARE_DOI


@pytest.mark.parametrize("code,meaning", [(0, "no_headline_drift"), (1, "headline_drift"),
                                          (3, "one_version_only")])
def test_exit_codes_map_to_results(warm_cache, code, meaning):
    _, report = warm_cache
    out = server.run_check("2601.00001", runner=lambda a, t: (code, json.dumps(report), ""))
    assert out["result"] == meaning and out["exit_code"] == code
    assert out["report"] == report
    assert out["cite"]["run_id"] == run_id_for(report)
    assert out["summary"]["versions_compared"] == [v["version"] for v in report["versions"]]


def test_error_exit_returns_stderr():
    out = server.run_check("2601.00001", runner=lambda a, t: (2, "", "error: offline cache miss\n"))
    assert out == {"result": "error", "exit_code": 2, "error": "error: offline cache miss",
                   "report": None, "cite": citation()}


def test_unknown_exit_code_and_bad_json_are_errors():
    assert server.run_check("2601.00001", runner=lambda a, t: (9, "", ""))["result"] == "error"
    assert server.run_check("2601.00001", runner=lambda a, t: (0, "not json", ""))["result"] == "error"


def test_timeout_is_an_error():
    def slow(a, t):
        raise subprocess.TimeoutExpired(a, t)
    out = server.run_check("2601.00001", runner=slow, timeout=5)
    assert out["result"] == "error" and "timed out" in out["error"]


def test_summary_lists_only_high_flags(warm_cache):
    _, report = warm_cache
    out = server.run_check("2601.00001", runner=lambda a, t: (1, json.dumps(report), ""))
    want = [f["code"] for f in report["first_to_latest"]["flags"] if f["severity"] == "high"]
    assert [f["code"] for f in out["summary"]["high_flags"]] == want


# ---------------------------------------------------------------- real subprocess, offline cache
def test_real_cli_subprocess_offline_matches_core_report(warm_cache):
    cache, report = warm_cache
    out = server.run_check("2601.00001", offline=True, cache_dir=str(cache))
    assert out["result"] in ("headline_drift", "no_headline_drift"), out.get("error")
    assert out["report"]["first_to_latest"] == report["first_to_latest"]
    assert out["cite"]["run_id"] == run_id_for(report)


def test_real_cli_subprocess_offline_cache_miss_is_error(tmp_path):
    out = server.run_check("2601.09999", offline=True, cache_dir=str(tmp_path / "empty"))
    assert out["result"] == "error" and out["exit_code"] == 2 and out["error"]


# ---------------------------------------------------------------- over the MCP protocol (in memory)
def _get(obj, new, old):
    """MCP SDK 2.x uses snake_case attribute names; 1.x used camelCase."""
    return getattr(obj, new) if hasattr(obj, new) else getattr(obj, old)


def _structured(result):
    """Structured tool output; the SDK wraps a plain dict return as {"result": ...}."""
    body = _get(result, "structured_content", "structuredContent")
    if isinstance(body, dict) and set(body) == {"result"} and isinstance(body["result"], dict):
        return body["result"]
    return body


def test_mcp_protocol_lists_and_calls_tools(warm_cache, monkeypatch):
    cache, report = warm_cache
    monkeypatch.setenv("PREPRINT_DRIFT_CACHE", str(cache))
    from mcp.client.client import Client

    async def go():
        async with Client(server.mcp) as client:
            tools = {t.name: t for t in (await client.list_tools()).tools}
            assert set(tools) == {"check_preprint_drift", "cite_preprint_drift"}
            ann = tools["check_preprint_drift"].annotations
            assert _get(ann, "read_only_hint", "readOnlyHint") is True
            cite = await client.call_tool("cite_preprint_drift", {})
            check = await client.call_tool("check_preprint_drift",
                                           {"arxiv_id": "2601.00001", "offline": True})
            return cite, check

    cite, check = anyio.run(go)
    assert not _get(cite, "is_error", "isError")
    assert _structured(cite)["software_doi"] == SOFTWARE_DOI
    assert not _get(check, "is_error", "isError")
    body = _structured(check)
    assert body["report"]["first_to_latest"] == report["first_to_latest"]
    assert body["cite"]["run_id"] == run_id_for(report)
