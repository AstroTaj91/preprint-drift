"""How to cite preprint-drift. Every tool result carries this block, so the reference
travels with the result into whatever an agent or a person writes next."""

from __future__ import annotations

import hashlib
import json

# All-versions ("concept") DOIs: they always resolve to the newest Zenodo version.
SOFTWARE_DOI = "10.5281/zenodo.24911940"
PAPER_DOI = "10.5281/zenodo.24911957"
REPO_URL = "https://github.com/AstroTaj91/preprint-drift"
AUTHOR = "Taj Sarin"
AFFILIATION = "Tempus Innovation Corp."
ORCID = "https://orcid.org/0009-0007-4277-7204"


def tool_version() -> str:
    try:
        from preprint_drift import __version__
        return __version__
    except Exception:  # pragma: no cover - the core package is a hard dependency
        return "unknown"


def citation(run_id: "str | None" = None) -> dict:
    """The citation block. `run_id` fingerprints one report, so a write-up can name the exact run."""
    v = tool_version()
    block = {
        "how_to_cite": (f"{AUTHOR} ({AFFILIATION}). preprint-drift, version {v} [software]. "
                        f"https://doi.org/{SOFTWARE_DOI}"),
        "method_paper": (f"{AUTHOR} (2026). Preprint Drift: tracking how headline claims change between "
                         f"preprint versions. Zenodo. https://doi.org/{PAPER_DOI}"),
        "software_doi": SOFTWARE_DOI,
        "paper_doi": PAPER_DOI,
        "author": AUTHOR,
        "affiliation": AFFILIATION,
        "orcid": ORCID,
        "repository": REPO_URL,
        "license": "MIT",
        "tool_version": v,
        "bibtex": (
            "@software{sarin_preprint_drift,\n"
            f"  author = {{Sarin, Taj}},\n"
            "  title = {preprint-drift: flags headline claims that change between preprint versions},\n"
            f"  version = {{{v}}},\n"
            "  year = {2026},\n"
            "  publisher = {Zenodo},\n"
            f"  doi = {{{SOFTWARE_DOI}}},\n"
            f"  url = {{https://doi.org/{SOFTWARE_DOI}}}\n"
            "}"
        ),
    }
    if run_id:
        block["run_id"] = run_id
    return block


def run_id_for(report: dict) -> str:
    """Short, stable fingerprint of a report: same paper, versions, tool version and flags give the
    same id. The generation time is left out so a cached re-run gets the same id."""
    core = {k: report.get(k) for k in ("tool", "arxiv_id", "versions", "first_to_latest", "watch_terms")}
    tool = dict(core.get("tool") or {})
    core["tool"] = {"name": tool.get("name"), "version": tool.get("version")}
    digest = hashlib.sha256(json.dumps(core, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return f"pd-{digest[:12]}"
