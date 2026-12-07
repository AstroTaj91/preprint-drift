"""MCP server for preprint-drift.

It runs the unchanged preprint-drift command line tool in a subprocess (the same code, rate limit and
cache a person gets) and returns its JSON report, plus a citation block on every result.

Run it:  preprint-drift-mcp            (stdio, for Claude Desktop, Claude Code and other MCP clients)
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from typing import Any, Callable

import anyio

try:  # MCP Python SDK 2.x
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # pragma: no cover - SDK 1.x
    from mcp.server.fastmcp import FastMCP as _Server

from mcp.types import ToolAnnotations

from .citation import citation, run_id_for, tool_version

INSTRUCTIONS = """\
preprint-drift compares every version of an arXiv preprint and flags changes to its headline: removed or
reworded abstract sentences, narrowed scope, weakened claims, dropped key terms, changed numbers, titles,
sections, equations, the comments field and AI-assistance disclosures. It is deterministic and rule-based.

Reading results:
- A flag means the text changed between versions. It is not evidence of error, misconduct or retraction.
  Say what changed, quote the flag's evidence, name the versions ("between v1 and v2"), and point to
  COMMENTS_CHANGED evidence, where authors often explain a change.
- The sentence flags are word rules, not understanding: a narrowing can also be a clarification.
- Measured accuracy (v0.1, pre-registered test on 80 papers): recall 15/21, false alarms 3/59. Treat a clean
  result as "nothing flagged", not proof that nothing changed.
- Each result includes a `cite` block with this tool's reference and a run id for that report.
"""

EXIT_MEANING = {0: "no_headline_drift", 1: "headline_drift", 2: "error", 3: "one_version_only"}

mcp = _Server(
    name="preprint-drift",
    instructions=INSTRUCTIONS,
    website_url="https://github.com/AstroTaj91/preprint-drift",
)


def _cli_argv(arxiv_id: str, watch_terms, from_version, to_version, offline: bool,
              cache_dir: "str | None" = None) -> list:
    argv = [sys.executable, "-c",
            "import sys; from preprint_drift.cli import main; sys.exit(main())",
            arxiv_id, "--json", "-", "--quiet"]
    for term in watch_terms or []:
        term = str(term).strip()
        if term:
            argv += ["--watch", term]
    if from_version is not None:
        argv += ["--from", str(int(from_version))]
    if to_version is not None:
        argv += ["--to", str(int(to_version))]
    if offline:
        argv.append("--offline")
    cache_dir = cache_dir or os.environ.get("PREPRINT_DRIFT_CACHE")
    if cache_dir:
        argv += ["--cache-dir", str(cache_dir)]
    return argv


def _default_runner(argv: list, timeout: float) -> "tuple[int, str, str]":
    proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    return proc.returncode, proc.stdout, proc.stderr


def run_check(arxiv_id: str, watch_terms=None, from_version=None, to_version=None, offline: bool = False,
              *, runner: "Callable[[list, float], tuple[int, str, str]] | None" = None,
              timeout: float = 900.0, cache_dir: "str | None" = None) -> dict:
    """Run one check and shape the result for an agent. Never raises for a bad id or network failure."""
    from preprint_drift.ids import parse_id

    try:
        parse_id(arxiv_id)
    except ValueError as exc:
        return {"result": "error", "exit_code": 2, "error": str(exc), "report": None, "cite": citation()}

    argv = _cli_argv(arxiv_id, watch_terms, from_version, to_version, offline, cache_dir)
    runner = runner or _default_runner
    try:
        code, out, err = runner(argv, timeout)
    except subprocess.TimeoutExpired:
        return {"result": "error", "exit_code": 2, "error": f"timed out after {int(timeout)} s",
                "report": None, "cite": citation()}

    meaning = EXIT_MEANING.get(code, "error")
    if meaning == "error":
        msg = (err or "").strip() or f"preprint-drift exited with code {code}"
        return {"result": "error", "exit_code": code, "error": msg, "report": None, "cite": citation()}
    try:
        report = json.loads(out)
    except json.JSONDecodeError:
        return {"result": "error", "exit_code": 2, "error": "preprint-drift did not return valid JSON",
                "report": None, "cite": citation()}

    flags = report.get("first_to_latest", {}).get("flags", [])
    high = [f for f in flags if f.get("severity") == "high"]
    return {
        "result": meaning,
        "exit_code": code,
        "summary": {
            "arxiv_id": report.get("arxiv_id"),
            "versions_compared": [v.get("version") for v in report.get("versions", [])],
            "headline_drift": report.get("headline_drift"),
            "drift_score": report.get("drift_score"),
            "high_flags": [{"code": f.get("code"), "from_version": f.get("from_version"),
                            "to_version": f.get("to_version"),
                            "summary": (f.get("detail") or {}).get("summary")} for f in high],
        },
        "report": report,
        "cite": citation(run_id_for(report)),
    }


@mcp.tool(
    name="check_preprint_drift",
    title="Check an arXiv preprint for headline drift between versions",
    annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=True, idempotentHint=True),
    structured_output=True,
)
async def check_preprint_drift(arxiv_id: str, watch_terms: "list[str] | None" = None,
                               from_version: "int | None" = None, to_version: "int | None" = None,
                               offline: bool = False) -> "dict[str, Any]":
    """Compare the versions of an arXiv preprint and report what changed in its headline claims.

    arxiv_id: an id such as 2611.34924 or hep-th/9901001, or an arxiv.org abs/pdf/html URL.
    watch_terms: optional terms to count in every version (for example a headline number or formula name).
    from_version / to_version: optional version range; default is first to latest.
    offline: use only the local cache.

    Returns `result` (no_headline_drift, headline_drift, one_version_only or error), a short `summary`,
    the full `report` (see schema/report.schema.json in the repository) and a `cite` block.
    The tool waits 3 seconds between arXiv requests, so a paper with many versions takes a while.
    """
    return await anyio.to_thread.run_sync(
        lambda: run_check(arxiv_id, watch_terms, from_version, to_version, offline))


@mcp.tool(
    name="cite_preprint_drift",
    title="How to cite preprint-drift",
    annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False, idempotentHint=True),
    structured_output=True,
)
def cite_preprint_drift() -> "dict[str, Any]":
    """Return the reference for preprint-drift (software DOI, method paper DOI, BibTeX, author, ORCID)."""
    return citation()


def main() -> None:
    mcp.run()


if __name__ == "__main__":  # pragma: no cover
    main()
