# preprint-drift MCP server

Lets AI agents (Claude Desktop, Claude Code, Cursor and any other MCP client) call
[preprint-drift](https://github.com/AstroTaj91/preprint-drift): give it an arXiv id, get back what changed in the
paper's headline between versions.

Created by **Taj Sarin, Tempus Innovation Corp.** ([ORCID 0009-0007-4277-7204](https://orcid.org/0009-0007-4277-7204)).
Built with AI assistance (Claude, Anthropic). MIT licence.

## Tools

| Tool | What it does |
|---|---|
| `check_preprint_drift` | Runs preprint-drift on one arXiv paper. Inputs: `arxiv_id`, optional `watch_terms`, `from_version`, `to_version`, `offline`. Returns `result` (`no_headline_drift`, `headline_drift`, `one_version_only` or `error`), a short `summary` of the high-severity flags, the full JSON `report`, and a `cite` block. |
| `cite_preprint_drift` | Returns the reference: software DOI, method-paper DOI, BibTeX, author and ORCID. |

The server runs the unchanged preprint-drift command line tool in a subprocess, with its 3-second delay between
arXiv requests and its local cache. It never edits anything; both tools are read-only.

## Every result carries its citation

Each result includes a `cite` block:

```json
"cite": {
  "how_to_cite": "Taj Sarin (Tempus Innovation Corp.). preprint-drift, version 0.3.0 [software]. https://doi.org/10.5281/zenodo.24911940",
  "method_paper": "Taj Sarin (2026). Preprint Drift: tracking how headline claims change between preprint versions. Zenodo. https://doi.org/10.5281/zenodo.24911957",
  "run_id": "pd-f51d20bf7c4d",
  "bibtex": "@software{sarin_preprint_drift, ...}"
}
```

`run_id` is a fingerprint of that report (paper, versions, tool version and flags), so a write-up can name the exact
run. The same inputs and tool version give the same id.

## Install

```bash
pip install "git+https://github.com/AstroTaj91/preprint-drift.git"
pip install "git+https://github.com/AstroTaj91/preprint-drift.git#subdirectory=mcp_server"
```

Then add it to your MCP client. Claude Desktop (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "preprint-drift": { "command": "preprint-drift-mcp" }
  }
}
```

Claude Code:

```bash
claude mcp add preprint-drift -- preprint-drift-mcp
```

Optional: set `PREPRINT_DRIFT_CACHE` to choose the cache folder.

**Behind a proxy?** MCP clients start servers with a reduced environment. If your network needs `HTTPS_PROXY`,
add it under `"env"` in the client config, or the arXiv requests will fail.

## Reading results

A flag means the text changed between versions. It is not evidence of error, misconduct or retraction. Quote the
flag's evidence, name the versions, and check `COMMENTS_CHANGED`, where authors often explain a change. Measured
accuracy is in the method paper (v0.1, pre-registered test on 80 papers: recall 15/21, false alarms 3/59).

## Tests

```bash
pip install -e ..[test] && pip install -e . pytest
pytest
```

15 tests, no network: arXiv pages come from the core test fixtures. They cover the citation block, argument
passing, every exit code, timeouts, a real subprocess run against a warmed offline cache, and a full MCP
round trip (list tools, call both) over an in-memory client. A live check of arXiv:2611.34924 through the stdio
transport returned `headline_drift` with the same high flags as the command line tool.
