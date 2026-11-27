"""Local reference library: dedup against what the agent already holds.

Storage is one JSONL file, ``data/library.jsonl`` — one record per seen item,
keyed by canonical URL, with a content hash so an edited repost is also
recognised. Append-only; a run only ever adds records.
"""
from __future__ import annotations

import json
import os

from .fetch import Item, canonical_url


class Library:
    def __init__(self, path: str) -> None:
        self.path = path
        self._seen_urls: set[str] = set()
        self._seen_hashes: set[str] = set()
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        record = json.loads(line)
                    except json.JSONDecodeError:
                        continue  # broken line: skip, do not crash the run
                    self._seen_urls.add(record.get("url", ""))
                    self._seen_hashes.add(record.get("hash", ""))

    def is_new(self, item: Item) -> bool:
        url = canonical_url(item.url)
        return url not in self._seen_urls and item.content_hash() not in self._seen_hashes

    def add(self, items: list[Item]) -> int:
        """Append new items. Returns how many were added."""
        added = 0
        with open(self.path, "a", encoding="utf-8") as fh:
            for item in items:
                record = {
                    "url": canonical_url(item.url),
                    "hash": item.content_hash(),
                    "source": item.source,
                    "title": item.title,
                    "first_seen": item.published,
                }
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
                self._seen_urls.add(record["url"])
                self._seen_hashes.add(record["hash"])
                added += 1
        return added
