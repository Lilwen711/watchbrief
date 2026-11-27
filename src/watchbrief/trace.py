"""Append-only JSONL trace writer.

Every run writes one file, ``traces/<run-id>.jsonl``. One event per line:
what the agent saw, decided, called, and got back. Files are never
rewritten — the trace is the receipt for the run.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone


def new_run_id() -> str:
    """UTC timestamp run id, e.g. ``20261128-020512``."""
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")


class TraceWriter:
    def __init__(self, traces_dir: str, run_id: str) -> None:
        self.run_id = run_id
        self.path = os.path.join(traces_dir, f"{run_id}.jsonl")
        os.makedirs(traces_dir, exist_ok=True)
        self._count = 0

    def event(self, event: str, *, source: str | None = None,
              decision: str | None = None, tool: str | None = None,
              result: str | None = None, detail: dict | None = None) -> dict:
        record = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "run_id": self.run_id,
            "event": event,
            "source": source,
            "decision": decision,
            "tool": tool,
            "result": result,
            "detail": detail or {},
        }
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._count += 1
        return record

    @property
    def count(self) -> int:
        return self._count
