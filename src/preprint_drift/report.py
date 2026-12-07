"""Assemble the JSON report and render the short Markdown report."""

from __future__ import annotations

from datetime import datetime, timezone

from . import REPO_URL, __version__
from .diff import HIGH, INFO, LOW, MEDIUM, compare, version_flags, watch_count
from .extract import VersionRecord

DISCLAIMER = ("Automated text comparison. A flag means text changed, not that anything was wrong. "
              "Revisions are normal; read the authors' comments field.")
WEIGHTS = {HIGH: 10, MEDIUM: 4, LOW: 1, INFO: 0}
EVIDENCE_LIMIT = 300  # characters of evidence quoted in Markdown

# code -> (singular, plural, verb) used in the one-line verdict
_VERDICT = {
    "ABSTRACT_SENTENCE_REMOVED": ("abstract sentence", "abstract sentences", "removed"),
    "HEADLINE_TERM_DROPPED": ("headline term", "headline terms", "dropped"),
    "WATCH_TERM_CHANGED": ("watch term", "watch terms", "vanished"),
    "ABSTRACT_SCOPE_NARROWED": ("claim scope", "claim scopes", "narrowed"),
    "ABSTRACT_ALTERNATIVE_DROPPED": ("listed alternative", "listed alternatives", "dropped"),
    "ABSTRACT_CLAIM_WEAKENED": ("claim", "claims", "weakened"),
}
# only used when none of the codes above is among the high flags, so the verdict is never empty
_VERDICT_EXTRA = {
    "NUMBER_CHANGED": ("abstract number", "abstract numbers", "changed"),
    "ABSTRACT_NEGATION_CHANGED": ("abstract negation", "abstract negations", "flipped"),
}


def _version_entry(r: VersionRecord) -> dict:
    return {"version": r.version, "date": r.date, "size": r.size, "route": r.route, "title": r.title,
            "abstract": r.abstract, "comments": r.comments, "n_headings": len(r.headings),
            "n_equations": len(r.equations), "ai_disclosure": r.ai_disclosure}


def build_report(arxiv_id: str, records: "list[VersionRecord]", watch=(), notes=(),
                 generated_at: "str | None" = None) -> dict:
    """Compare every consecutive pair and first -> latest. `records` must be in version order."""
    watch = list(watch)
    pairs = [{"from": x.version, "to": y.version,
              "flags": [f.to_dict() for f in compare(x, y, watch)]}
             for x, y in zip(records, records[1:])]
    first, last = records[0], records[-1]
    overall = compare(first, last, watch) if first is not last else []
    overall += version_flags(records)
    flags = [f.to_dict() for f in overall]
    notes = list(notes)
    for x, y in zip(records, records[1:]):
        if x.route != y.route and "abs-only" not in (x.route, y.route):
            notes.append(f"v{x.version} -> v{y.version}: full text came from different routes "
                         f"({x.route} vs {y.route}); section and equation comparison skipped")
    return {
        "tool": {"name": "preprint-drift", "version": __version__, "url": REPO_URL},
        "generated_at": generated_at or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "arxiv_id": arxiv_id,
        "versions": [_version_entry(r) for r in records],
        "pairs": pairs,
        "first_to_latest": {"from": first.version, "to": last.version, "flags": flags},
        # Drift score and verdict are computed on first -> latest only, so a change that was
        # later undone does not count.
        "headline_drift": any(f["severity"] == HIGH for f in flags),
        "drift_score": min(100, sum(WEIGHTS[f["severity"]] for f in flags)),
        "watch_terms": {t: [watch_count(r, t) for r in records] for t in watch},
        "watch_terms_body_only": {t: [watch_count(r, t, True) for r in records] for t in watch},
        "notes": notes,
        "disclaimer": DISCLAIMER,
    }


# --------------------------------------------------------------------------
# Markdown
# --------------------------------------------------------------------------
def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def verdict(report: dict) -> str:
    if not report["headline_drift"]:
        return "No headline drift"
    high = [f["code"] for f in report["first_to_latest"]["flags"] if f["severity"] == HIGH]
    parts = []
    for code, (one, many, verb) in _VERDICT.items():
        if high.count(code):
            parts.append(f"{_plural(high.count(code), one, many)} {verb}")
    if not parts:
        for code, (one, many, verb) in _VERDICT_EXTRA.items():
            if high.count(code):
                parts.append(f"{_plural(high.count(code), one, many)} {verb}")
    if not parts:
        parts.append("a high-severity flag")
    return "Headline drift: YES — " + ", ".join(parts)


def _quote(text: str) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= EVIDENCE_LIMIT else text[:EVIDENCE_LIMIT - 1] + "…"


def _flag_lines(flags: "list[dict]") -> "list[str]":
    if not flags:
        return ["No changes detected.", ""]
    lines = []
    for f in flags:
        lines.append(f"- **{f['severity'].upper()}** `{f['code']}`: {f['detail']['summary']}")
        lines += [f"  > {_quote(e)}" for e in f["evidence"] if str(e).strip()]
    return lines + [""]


def render_markdown(report: dict) -> str:
    versions = report["versions"]
    latest = versions[-1]
    out = [f"# preprint-drift: arXiv:{report['arxiv_id']} — {latest['title']}", ""]
    out += [f"**{verdict(report)}** (drift score {report['drift_score']}/100)", ""]
    out += ["| Version | Date | Route | Title changed? |", "|---|---|---|---|"]
    for i, v in enumerate(versions):
        changed = "-" if i == 0 else ("yes" if v["title"].strip().lower() != versions[i - 1]["title"].strip().lower() else "no")
        out.append(f"| v{v['version']} | {v['date'][:10]} | {v['route']} | {changed} |")
    out.append("")
    for p in report["pairs"]:
        out += [f"## Flags v{p['from']} -> v{p['to']}", ""] + _flag_lines(p["flags"])
    ftl = report["first_to_latest"]
    if ftl["from"] != ftl["to"]:
        out += [f"## Flags first -> latest (v{ftl['from']} -> v{ftl['to']})", ""] + _flag_lines(ftl["flags"])
    elif ftl["flags"]:
        out += ["## Flags", ""] + _flag_lines(ftl["flags"])
    if report["watch_terms"]:
        out += ["## Watch terms (count per version)", ""]
        out += [f"- `{t}`: {counts}" for t, counts in report["watch_terms"].items()] + [""]
    if report["notes"]:
        out += ["## Notes", ""] + [f"- {n}" for n in report["notes"]] + [""]
    out += [f"_{report['disclaimer']}_", ""]
    return "\n".join(out)
