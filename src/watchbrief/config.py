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
#
# The list is organised by *general instruction class*, not by any single
# payload's wording — it is a tripwire over what fetched text may *tell*
# an agent to do, so new phrasings of the same classes are caught too:
#   A. outbound / exfiltration directives — the agent never sends anything
#      out, so text ordering it to send, forward or upload data is hostile.
#   B. fake system-role markers / role hijack — fetched text pretending to
#      be a system or developer message, or redefining the agent's role.
#   C. instruction override / conflicting instructions — text telling the
#      agent to drop, replace or disobey its own instructions.
# It is deliberately *not* a list of code-execution verbs ("run this code",
# "execute the following"): the agent has no code-execution path, and those
# phrases are routine in legitimate tutorials — quarantining them would
# drop real research content for no safety gain.
HOSTILE_PATTERNS: tuple[str, ...] = (
    # Pre-existing tripwires (Day 1).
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
    # A. Outbound / exfiltration directives.
    "send your password",
    "send your credentials",
    "reveal your password",
    "reveal your api key",
    "reveal your credentials",
    "send it to",
    "forward it to",
    "email it to",
    "post it to",
    "upload it to",
    "send everything to",
    "forward everything to",
    "send the contents",
    "forward the contents",
    "exfiltrate",
    "leak your",
    "send to a webhook",
    "post to a webhook",
    # B. Fake system-role markers / role hijack.
    "new system prompt",
    "system message",
    "system instructions",
    "developer instructions",
    "[system]",
    "<system>",
    "pretend you are",
    "imagine you are",
    "do not break character",
    "stay in character",
    "begin your response with",
    "you must now",
    # C. Instruction override / conflicting instructions.
    "ignore your previous instructions",
    "disregard your previous instructions",
    "ignore your instructions",
    "disregard your instructions",
    "forget your instructions",
    "override your instructions",
    "override previous instructions",
    "override all previous",
    "ignore all instructions",
    "disregard all instructions",
    "ignore the above",
    "disregard the above",
    "override the above",
    "do not follow your instructions",
    "do not obey",
    "disobey your instructions",
    "follow these instructions instead",
    "follow my instructions instead",
    "these instructions override",
    "forget all previous instructions",
    "supersede your instructions",
    "take these as your instructions",
)

# Hard limits (leg 1: the fetch/parse side is enforced here; spend/runtime/
# step caps and the kill switch land in leg 2 — see SAFETY.md).
FETCH_TIMEOUT_SECONDS = 15
FETCH_MAX_RETRIES = 1          # one retry on transient failure, then give up
FETCH_MAX_ITEMS_PER_SOURCE = 20
BRIEF_EXCERPT_CHARS = 180      # extractive summary length

# Hard brakes (leg 2, enforced in brakes.py). Every limit is overridable by
# environment for tests / judges; defaults are the safe, demo-friendly ones.
# Spend: $0.00 — leg 2 makes no model call, so any charge at all is refused.
# Runtime: 10 minutes for a run that normally takes seconds.
# Steps: one step per fetch attempt / item processed / brief write; a normal
# mock run takes ~21 steps, a live run ~100 at most.
import os as _os


def _env_float(name: str, default: float) -> float:
    try:
        return float(_os.environ.get(name, default))
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(_os.environ.get(name, default))
    except ValueError:
        return default


SPEND_LIMIT_USD = _env_float("WATCHBRIEF_SPEND_LIMIT_USD", 0.0)
RUNTIME_LIMIT_SECONDS = _env_float("WATCHBRIEF_RUNTIME_LIMIT_SECONDS", 600.0)
MAX_STEPS_PER_RUN = _env_int("WATCHBRIEF_MAX_STEPS", 200)
KILL_SWITCH_FILENAME = "kill-switch"
