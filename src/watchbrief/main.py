"""Watchbrief run orchestration: fetch → dedup → draft brief → trace.

One run, one trace file (``traces/<run-id>.jsonl``). One pass over the fixed
watchlist — no loop that can run away, no model call, no money spent.
Exit code 0 even if individual sources fail; failures are traced, not hidden.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timedelta, timezone

from . import __version__, brief as brief_mod, config

# Briefs are dated in the user's timezone (CST, UTC+8, no DST).
CST = timezone(timedelta(hours=8))
from .dedup import Library
from .fetch import FetchFailed, FetchRefused, fetch_source
from .trace import TraceWriter, new_run_id


def repo_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))


def run(*, mode: str, run_id: str, base_dir: str) -> dict:
    traces_dir = os.path.join(base_dir, "traces")
    data_dir = os.path.join(base_dir, "data")
    fixtures_dir = os.path.join(base_dir, "fixtures")
    trace = TraceWriter(traces_dir, run_id)
    today = datetime.now(CST).date()

    trace.event("run_start", decision="start run",
                detail={"mode": mode, "version": __version__,
                        "sources": [s.id for s in config.WATCHLIST]})
    library = Library(os.path.join(data_dir, "library.jsonl"))
    new_items, quarantined = [], 0
    stats: dict[str, dict] = {}

    for source in config.WATCHLIST:
        trace.event("fetch_attempt", source=source.id, tool="fetch_source",
                    decision="fetch allowlisted source",
                    detail={"url": source.url, "transport": mode})
        try:
            items, transport = fetch_source(source, mode=mode,
                                            fixtures_dir=fixtures_dir)
        except FetchRefused as exc:
            trace.event("fetch_rejected", source=source.id,
                        decision="refuse off-list URL, no request made",
                        result="refused", detail={"error": str(exc)})
            stats[source.id] = {"seen": 0, "new": 0, "error": "refused"}
            continue
        except FetchFailed as exc:
            trace.event("fetch_failed", source=source.id,
                        decision="record failure, continue with other sources",
                        result="failed", detail={"error": str(exc)})
            stats[source.id] = {"seen": 0, "new": 0, "error": str(exc)}
            continue
        trace.event("fetch_ok", source=source.id, tool="fetch_source",
                    result="ok", detail={"items_seen": len(items),
                                         "transport": transport})
        seen = new = quarantined_here = 0
        fresh: list = []
        for item in items:
            seen += 1
            trace.event("item_seen", source=source.id, tool="scan_hostile",
                        detail={"title": item.title, "url": item.url})
            if item.quarantined_pattern:
                quarantined += 1
                quarantined_here += 1
                trace.event("item_quarantined", source=source.id,
                            decision="quarantine hostile input, exclude from brief",
                            result="quarantined",
                            detail={"pattern": item.quarantined_pattern})
                continue
            if library.is_new(item):
                new += 1
                fresh.append(item)
                trace.event("item_new", source=source.id,
                            decision="new item, add to brief",
                            detail={"title": item.title, "url": item.url})
            else:
                trace.event("item_duplicate", source=source.id,
                            decision="already in library, skip",
                            detail={"title": item.title, "url": item.url})
        if fresh:
            library.add(fresh)
            new_items.extend(fresh)
        stats[source.id] = {"seen": seen, "new": new,
                            "quarantined": quarantined_here}

    brief_text = brief_mod.build_brief(new_items, run_date=today,
                                       quarantined_count=quarantined)
    brief_path = brief_mod.write_brief(brief_text,
                                       os.path.join(data_dir, "briefs"), today)
    trace.event("brief_drafted", decision="write dated Markdown brief",
                tool="brief.build_brief",
                result="ok", detail={"path": brief_path,
                                     "items": len(new_items),
                                     "quarantined": quarantined})
    summary = {"run_id": run_id, "mode": mode, "brief": brief_path,
               "new_items": len(new_items), "quarantined": quarantined,
               "trace": trace.path, "trace_events": trace.count + 1,
               "per_source": stats}
    trace.event("run_end", decision="finish run", result="ok",
                detail={"new_items": len(new_items),
                        "quarantined": quarantined,
                        "brief": brief_path})
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="watchbrief",
                                     description="Research brief agent (mock/live).")
    parser.add_argument("--mode", choices=["mock", "live"], default="mock",
                        help="mock: fixed fixtures, no network (default); "
                             "live: real whitelisted sources")
    parser.add_argument("--run-id", default=None,
                        help="trace file id (default: UTC timestamp)")
    parser.add_argument("--base-dir", default=None,
                        help="repo root (default: auto-detected)")
    args = parser.parse_args(argv)
    summary = run(mode=args.mode, run_id=args.run_id or new_run_id(),
                  base_dir=args.base_dir or repo_root())
    print(f"run {summary['run_id']} ({summary['mode']}): "
          f"{summary['new_items']} new, {summary['quarantined']} quarantined")
    print(f"brief: {summary['brief']}")
    print(f"trace: {summary['trace']} ({summary['trace_events']} events)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
