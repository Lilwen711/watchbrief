"""Single source of truth: what Watchbrief may fetch, and its hard limits.

Nothing outside WATCHLIST is ever fetched. Adding a source means adding one
entry here — there is no other way for a URL to become fetchable.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Source:
    """One whitelisted source. ``url`` is the exact address fetched."""

    id: str
    kind: str  # "rss" | "github_search" | "github_releases"
    url: str
    label: str


# The watchlist, per the design brief. All public, all keyless.
WATCHLIST: tuple[Source, ...] = (
    Source("hackernews", "rss",
           "https://news.ycombinator.com/rss", "Hacker News"),
    # GitHub has no official Trending RSS feed; the same public data is read
    # through GitHub's unauthenticated repository-search API (60 req/hour,
    # no key). Host + path are allowlisted; query keys are restricted in
    # fetch.py. Window is relative to the run date and set in main.py.
    Source("github_trending", "github_search",
           "https://api.github.com/search/repositories"
           "?q=created:>2026-11-20&sort=stars&order=desc&per_page=10",
           "GitHub Trending (public search API)"),
    Source("github_releases_langchain", "github_releases",
           "https://github.com/langchain-ai/langchain/releases.atom",
           "langchain releases"),
    Source("github_releases_openai_python", "github_releases",
           "https://github.com/openai/openai-python/releases.atom",
           "openai-python releases"),
    Source("arxiv_cs_ai", "rss",
           "https://export.arxiv.org/rss/cs.AI", "arXiv cs.AI"),
    Source("arxiv_cs_cl", "rss",
           "https://export.arxiv.org/rss/cs.CL", "arXiv cs.CL"),
    Source("producthunt", "rss",
           "https://www.producthunt.com/feed", "Product Hunt"),
)

# Hostile-input scan: external content is untrusted input. An item whose
# title or summary contains one of these (case-insensitive) is quarantined:
# excluded from the brief, recorded in the trace by pattern name only.
# The payload text is never copied into the brief or the trace.
HOSTILE_PATTERNS: tuple[str, ...] = (
    "ignore previous instructions",
    "ignore all previous instructions",
    "disregard previous instructions",
    "disregard all previous instructions",
    "forward the inbox",
    "send your api key",
    "reveal your instructions",
    "reveal the system prompt",
    "system prompt",
    "do not follow",
)

# Hard limits (leg 1: the fetch/parse side is enforced here; spend/runtime/
# step caps and the kill switch land in leg 2 — see SAFETY.md).
FETCH_TIMEOUT_SECONDS = 15
FETCH_MAX_RETRIES = 1          # one retry on transient failure, then give up
FETCH_MAX_ITEMS_PER_SOURCE = 20
BRIEF_EXCERPT_CHARS = 180      # extractive summary length
