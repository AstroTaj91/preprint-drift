"""Command line interface.

Exit codes: 0 no headline drift, 1 headline drift found, 2 error, 3 only one version.
"""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .extract import build_record
from .fetch import FetchError, Fetcher
from .ids import parse_id
from .report import build_report, render_markdown

EXIT_OK, EXIT_DRIFT, EXIT_ERROR, EXIT_ONE_VERSION = 0, 1, 2, 3


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="preprint-drift",
        description="Report what changed in the headline of an arXiv paper between versions.")
    p.add_argument("arxiv_id", help="arXiv id (2611.34924, hep-th/9901001, with or without vN) or URL")
    p.add_argument("--watch", action="append", default=[], metavar="TERM",
                   help="term to count in every version (repeatable, or comma-separated)")
    p.add_argument("--json", metavar="PATH", help="write the JSON report here ('-' for stdout)")
    p.add_argument("--md", metavar="PATH", help="write the Markdown report here ('-' for stdout)")
    p.add_argument("--from", dest="from_v", type=int, metavar="N", help="first version to compare")
    p.add_argument("--to", dest="to_v", type=int, metavar="M", help="last version to compare")
    p.add_argument("--cache-dir", metavar="DIR", help="cache directory (default ~/.cache/preprint-drift)")
    p.add_argument("--no-cache", action="store_true", help="do not read or write the cache")
    p.add_argument("--offline", action="store_true", help="use only the cache; fail if something is missing")
    p.add_argument("--abstract-only", action="store_true",
                   help="fetch only the abstract pages (no full text); same verdict and score, fewer flags")
    p.add_argument("--quiet", action="store_true", help="no progress messages on stderr")
    p.add_argument("--version", action="version", version=f"preprint-drift {__version__}")
    return p


def _emit(content: str, dest: str) -> None:
    if dest == "-":
        sys.stdout.write(content if content.endswith("\n") else content + "\n")
    else:
        with open(dest, "w", encoding="utf-8") as fh:
            fh.write(content if content.endswith("\n") else content + "\n")


def main(argv=None, *, http_get=None, sleep=None, clock=None) -> int:
    """`http_get`, `sleep` and `clock` are injectable so tests never touch the network."""
    args = _parser().parse_args(argv)

    def say(msg: str) -> None:
        if not args.quiet:
            print(msg, file=sys.stderr)

    try:
        aid = parse_id(args.arxiv_id)
        if aid.version is not None:
            say(f"note: ignoring the v{aid.version} suffix; use --from/--to to pick versions")
        watch = [t.strip() for raw in args.watch for t in raw.split(",") if t.strip()]

        extra = {k: v for k, v in (("sleep", sleep), ("clock", clock)) if v is not None}
        fetcher = Fetcher(cache_dir=args.cache_dir, use_cache=not args.no_cache, offline=args.offline,
                          http_get=http_get, progress=say, **extra)
        infos = fetcher.list_versions(aid)
        lo = args.from_v if args.from_v is not None else infos[0].version
        hi = args.to_v if args.to_v is not None else infos[-1].version
        chosen = [i for i in infos if lo <= i.version <= hi]
        if not chosen or lo > hi:
            have = ", ".join(f"v{i.version}" for i in infos)
            raise FetchError(f"no versions in the range v{lo}..v{hi}; {aid.base} has {have}")

        records, notes = [], []
        for info in chosen:
            raw = fetcher.get_version(aid, info, abstract_only=args.abstract_only)
            rec = build_record(raw)
            if raw.route == "pdf" and rec.route == "abs-only":
                fetcher.events.append(f"v{info.version}: the PDF could not be parsed; abstract page only")
            notes.append(f"v{info.version}: " + ("abstract page only (--abstract-only)" if args.abstract_only
                                                  else f"full text via {rec.route}"))
            records.append(rec)
        notes += fetcher.events
        notes.append(f"cache hits: {fetcher.cache_hits}; network requests: {fetcher.requests}")
        report = build_report(aid.base, records, watch, notes, abstract_only=args.abstract_only)
    except (ValueError, FetchError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    except Exception as exc:   # an escaping exception would exit 1, which callers read as "drift found"
        print(f"error: unexpected {type(exc).__name__}: {exc}; this is a bug in preprint-drift, "
              "not a finding about the paper", file=sys.stderr)
        return EXIT_ERROR

    try:
        if args.json:
            _emit(json.dumps(report, indent=2, ensure_ascii=False), args.json)
        if args.md:
            _emit(render_markdown(report), args.md)
        if not args.json and not args.md:
            _emit(render_markdown(report), "-")
    except OSError as exc:   # an uncaught exception would exit 1, which callers read as "drift found"
        print(f"error: could not write the report: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if len(records) < 2:
        say("only one version selected; nothing to compare")
        return EXIT_ONE_VERSION
    return EXIT_DRIFT if report["headline_drift"] else EXIT_OK


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
