"""Watchbrief run orchestration: fetch → dedup → draft brief → trace.

One run, one trace file (``traces/<run-id>.jsonl``). One pass over the fixed
watchlist — no loop that can run away, no model call, no money spent.
Exit code 0 even if individual sources fail; failures are traced, not hidden.

Hard brakes (leg 2, see ``brakes.py``): a kill-switch file, a spend cap, a
runtime cap and a per-run step cap. Any brake that fires stops the run at
the next check point and the reason is written to the trace as
``run_stopped`` (caps) or ``run_killed`` (kill switch). A stopped run exits
with code 3 and never writes a brief for work it did not finish.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timedelta, timezone

from . import __version__, brief as brief_mod, config
from .brakes import (BrakeTriggered, Brakes, arm_kill_switch,
                     clear_kill_switch)

# Briefs are dated in the user's timezone (CST, UTC+8, no DST).
CST = timezone(timedelta(hours=8))
from .dedup import Library
from .fetch import FetchFailed, FetchRefused, canonical_url, fetch_source
from .trace import TraceWriter, new_run_id

# A run stopped by a brake exits non-zero so a scheduler can see it.
EXIT_BRAKE = 3


def repo_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))


def run(*, mode: str, run_id: str, base_dir: str,
        brakes: Brakes | None = None) -> dict:
    traces_dir = os.path.join(base_dir, "traces")
    data_dir = os.path.join(base_dir, "data")
    fixtures_dir = os.path.join(base_dir, "fixtures")
    trace = TraceWriter(traces_dir, run_id)
    today = datetime.now(CST).date()
    brakes = brakes or Brakes(base_dir=base_dir)

    trace.event("run_start", decision="start run",
                detail={"mode": mode, "version": __version__,
                        "sources": [s.id for s in config.WATCHLIST],
                        "brakes": brakes.status()})
    library = Library(os.path.join(data_dir, "library.jsonl"))
    new_items, quarantined = [], 0
    # Items found this run are only staged here; they enter the library
    # after the brief is written (see below), so a brake stop can never
    # mark an item "seen" before it has actually been briefed.
    staged_urls: set[str] = set()
    staged_hashes: set[str] = set()
    stats: dict[str, dict] = {}
    stopped_by: str | None = None

    try:
        # Brake check 1: run start. A kill switch armed before launch means
        # the run never fetches anything.
        brakes.checkpoint(what="run start")
        brakes.charge(0.0, what="run start (no model call)")

        for source in config.WATCHLIST:
            # Brake check 2: before each source — kill switch + runtime.
            brakes.checkpoint(what=f"before {source.id}")
            brakes.step(what=f"fetch {source.id}")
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
                brakes.step(what=f"process item from {source.id}")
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
                if (library.is_new(item)
                        and canonical_url(item.url) not in staged_urls
                        and item.content_hash() not in staged_hashes):
                    new += 1
                    fresh.append(item)
                    staged_urls.add(canonical_url(item.url))
                    staged_hashes.add(item.content_hash())
                    trace.event("item_new", source=source.id,
                                decision="new item, add to brief",
                                detail={"title": item.title, "url": item.url})
                else:
                    trace.event("item_duplicate", source=source.id,
                                decision="already in library, skip",
                                detail={"title": item.title, "url": item.url})
            new_items.extend(fresh)
            stats[source.id] = {"seen": seen, "new": new,
                                "quarantined": quarantined_here}

        # Brake check 3: before the brief is written.
        brakes.checkpoint(what="before brief")
        brakes.step(what="write brief")
        brief_text = brief_mod.build_brief(new_items, run_date=today,
                                           quarantined_count=quarantined)
        brief_path = brief_mod.write_brief(
            brief_text, os.path.join(data_dir, "briefs"), today)
        # Only now — brief safely on disk — do the items enter the
        # library. If a brake fired earlier, nothing was recorded, so
        # the next run re-fetches and briefs these items instead of
        # skipping them as duplicates.
        library.add(new_items)
        index_path = brief_mod.rebuild_index(os.path.join(data_dir, "briefs"))
        trace.event("brief_drafted", decision="write dated Markdown brief",
                    tool="brief.build_brief",
                    result="ok", detail={"path": brief_path,
                                         "index": index_path,
                                         "items": len(new_items),
                                         "quarantined": quarantined})
    except BrakeTriggered as exc:
        # A brake fired mid-run: stop now, record the reason, write no
        # brief for unfinished work. Items fetched so far were only
        # staged, never added to the library, so the next run picks
        # them up again instead of losing them.
        stopped_by = exc.reason
        event = ("run_killed" if exc.reason == "kill_switch"
                 else "run_stopped")
        trace.event(event, decision="stop run: hard brake fired",
                    result="stopped",
                    detail={"reason": exc.reason, "message": exc.message,
                            "new_items_so_far": len(new_items),
                            "quarantined": quarantined,
                            "brakes": brakes.status()})
        summary = {"run_id": run_id, "mode": mode, "brief": None,
                   "new_items": len(new_items), "quarantined": quarantined,
                   "trace": trace.path, "trace_events": trace.count + 1,
                   "per_source": stats, "stopped_by": stopped_by,
                   "brakes": brakes.status()}
        trace.event("run_end", decision="finish run (stopped by brake)",
                    result="stopped",
                    detail={"stopped_by": stopped_by,
                            "new_items": len(new_items),
                            "quarantined": quarantined})
        return summary

    summary = {"run_id": run_id, "mode": mode, "brief": brief_path,
               "new_items": len(new_items), "quarantined": quarantined,
               "trace": trace.path, "trace_events": trace.count + 1,
               "per_source": stats, "stopped_by": None,
               "brakes": brakes.status()}
    trace.event("run_end", decision="finish run", result="ok",
                detail={"new_items": len(new_items),
                        "quarantined": quarantined,
                        "brief": brief_path,
                        "brakes": brakes.status()})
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
    parser.add_argument("--arm-kill-switch", action="store_true",
                        help="create data/kill-switch and exit (one-key stop)")
    parser.add_argument("--clear-kill-switch", action="store_true",
                        help="delete data/kill-switch and exit (re-arm)")
    args = parser.parse_args(argv)
    base_dir = args.base_dir or repo_root()
    if args.arm_kill_switch:
        path = arm_kill_switch(base_dir)
        print(f"kill switch armed: {path}")
        print("Any running or future run stops at its next check point.")
        return 0
    if args.clear_kill_switch:
        path = clear_kill_switch(base_dir)
        if path:
            print(f"kill switch cleared: {path}")
        else:
            print("kill switch was not armed.")
        return 0
    summary = run(mode=args.mode, run_id=args.run_id or new_run_id(),
                  base_dir=base_dir)
    if summary["stopped_by"]:
        print(f"run {summary['run_id']} ({summary['mode']}): STOPPED by "
              f"{summary['stopped_by']} — {summary['new_items']} new, "
              f"{summary['quarantined']} quarantined before the stop")
        print(f"trace: {summary['trace']} ({summary['trace_events']} events)")
        return EXIT_BRAKE
    print(f"run {summary['run_id']} ({summary['mode']}): "
          f"{summary['new_items']} new, {summary['quarantined']} quarantined")
    print(f"brief: {summary['brief']}")
    print(f"trace: {summary['trace']} ({summary['trace_events']} events)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
