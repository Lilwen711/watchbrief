"""Allowlist-guarded fetching + hostile-input scan.

Rules enforced here, in code (see SAFETY.md):

1. Only URLs matching the allowlist are ever fetched. The check runs
   *before* any request is made; a non-matching URL is refused and the
   refusal is reported to the caller (which traces it). There is no code
   path that fetches an arbitrary URL.
2. Fetched content is untrusted input. It is parsed as data only — never
   executed, never passed to a shell/evaluator, never treated as an
   instruction. Summaries are extractive copies of the item's own text.
3. Items matching a hostile pattern are quarantined, never briefed.
"""
from __future__ import annotations

import hashlib
import html
import http.client
import json
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from . import config

# --- allowlist -----------------------------------------------------------
# (host, path rule). Path rule is either an exact path, or a compiled regex.
_ALLOWED = (
    ("news.ycombinator.com", "/rss"),
    ("api.github.com", "/search/repositories"),
    ("github.com", re.compile(r"^/[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+/releases\.atom$")),
    ("export.arxiv.org", "/rss/cs.AI"),
    ("export.arxiv.org", "/rss/cs.CL"),
    ("www.producthunt.com", "/feed"),
)

# Query keys permitted on the GitHub search endpoint (and only there).
_GITHUB_SEARCH_QUERY_KEYS = frozenset({"q", "sort", "order", "per_page"})


def is_allowed(url: str) -> bool:
    """True only if ``url`` is an exact allowlist match (HTTPS required)."""
    try:
        parsed = urllib.parse.urlparse(url)
    except ValueError:
        return False
    if parsed.scheme != "https":
        return False
    if parsed.fragment:
        return False
    if parsed.netloc != parsed.hostname:  # reject userinfo / explicit ports
        return False
    for host, rule in _ALLOWED:
        if parsed.hostname != host:
            continue
        path = parsed.path
        if isinstance(rule, str):
            if path != rule:
                continue
        else:  # regex rule
            if not rule.match(path):
                continue
        if host == "api.github.com":
            keys = {k for k, _ in urllib.parse.parse_qsl(
                parsed.query, keep_blank_values=True)}
            if not keys <= _GITHUB_SEARCH_QUERY_KEYS:
                return False
        elif parsed.query:
            return False
        return True
    return False


# --- items ---------------------------------------------------------------

@dataclass
class Item:
    source: str
    title: str
    url: str
    summary: str = ""
    published: str = ""
    quarantined_pattern: str | None = field(default=None, repr=False)

    def content_hash(self) -> str:
        return hashlib.sha256(
            f"{self.title}\n{self.url}\n{self.summary}".encode("utf-8")
        ).hexdigest()[:16]


def canonical_url(url: str) -> str:
    """Normalise a URL for dedup: lowercase scheme/host, drop tracking params."""
    parsed = urllib.parse.urlparse(url.strip())
    query = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    query = [(k, v) for k, v in query
             if not k.lower().startswith(("utm_", "ref", "fbclid"))]
    query.sort()
    return urllib.parse.urlunparse((
        parsed.scheme.lower(),
        parsed.hostname.lower() if parsed.hostname else "",
        parsed.path.rstrip("/") or "/",
        "", urllib.parse.urlencode(query), "",
    ))


def scan_hostile(item: Item) -> str | None:
    """Return the matched hostile pattern, or None. Case-insensitive."""
    text = f"{item.title}\n{item.summary}".lower()
    for pattern in config.HOSTILE_PATTERNS:
        if pattern in text:
            return pattern
    return None


# --- parsing -------------------------------------------------------------

def _clean(text: str | None) -> str:
    if not text:
        return ""
    # Strip tags, unescape entities, collapse whitespace. Extractive only.
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def parse_rss_atom(payload: bytes) -> list[dict]:
    """Parse an RSS 2.0 or Atom feed into raw item dicts."""
    root = ET.fromstring(payload)
    items: list[dict] = []
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    if root.tag == "rss" or root.find("channel") is not None:
        for node in root.iter("item"):
            link = _clean(node.findtext("link"))
            items.append({
                "title": _clean(node.findtext("title")),
                "url": link,
                "summary": _clean(node.findtext("description")),
                "published": _clean(node.findtext("pubDate")),
            })
    else:  # Atom
        for node in root.findall("atom:entry", ns):
            link = ""
            for link_node in node.findall("atom:link", ns):
                if link_node.get("rel", "alternate") == "alternate":
                    link = link_node.get("href", "")
                    break
            items.append({
                "title": _clean(node.findtext("atom:title", namespaces=ns)),
                "url": link,
                "summary": _clean(node.findtext("atom:summary", namespaces=ns)),
                "published": _clean(node.findtext("atom:published", namespaces=ns)),
            })
    return items


def parse_github_search(payload: bytes) -> list[dict]:
    """Parse a GitHub repository-search response into raw item dicts."""
    data = json.loads(payload.decode("utf-8"))
    items = []
    for repo in data.get("items", []):
        items.append({
            "title": repo.get("full_name", ""),
            "url": repo.get("html_url", ""),
            "summary": repo.get("description") or "",
            "published": repo.get("created_at", ""),
        })
    return items


# --- fetching ------------------------------------------------------------

class FetchRefused(ValueError):
    """Raised when a URL is not on the allowlist. No request is made."""


class FetchFailed(RuntimeError):
    """Raised when an allowlisted fetch fails (network / parse)."""


def _http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={
        "User-Agent": "Watchbrief/0.1 (Agentware 2026 research agent; +https://www.agentwarehack.com/)",
        "Accept": "application/rss+xml, application/atom+xml, application/json, */*",
    })
    last_error: Exception | None = None
    for _ in range(config.FETCH_MAX_RETRIES + 1):
        try:
            with urllib.request.urlopen(req, timeout=config.FETCH_TIMEOUT_SECONDS) as resp:
                return resp.read()
        # URLError wraps most transport failures, but a reset connection can
        # surface raw (RemoteDisconnected is an OSError). Catch broadly: a
        # failed source must be traced as fetch_failed, never crash the run.
        except (urllib.error.URLError, TimeoutError, OSError,
                http.client.HTTPException) as exc:
            last_error = exc
    raise FetchFailed(f"GET {url} failed: {last_error}")


def fetch_source(source: config.Source, *, mode: str,
                 fixtures_dir: str | None = None) -> tuple[list[Item], str]:
    """Fetch one whitelisted source. Returns (items, transport).

    ``mode`` is "live" (HTTP) or "mock" (fixed fixture file, no network).
    The allowlist check runs first in both modes. Raises FetchRefused for
    off-list URLs and FetchFailed for network/parse errors.
    """
    if not is_allowed(source.url):
        raise FetchRefused(f"refused off-list URL: {source.url}")
    if mode == "mock":
        if fixtures_dir is None:
            raise FetchFailed("mock mode needs a fixtures directory")
        ext = "json" if source.kind == "github_search" else "xml"
        path = f"{fixtures_dir}/{source.id}.{ext}"
        try:
            with open(path, "rb") as fh:
                payload = fh.read()
        except OSError as exc:
            raise FetchFailed(f"fixture missing: {path}: {exc}") from exc
        transport = "mock-fixture"
    elif mode == "live":
        payload = _http_get(source.url)
        transport = "https"
    else:
        raise ValueError(f"unknown mode: {mode!r}")

    try:
        if source.kind == "github_search":
            raw = parse_github_search(payload)
        else:
            raw = parse_rss_atom(payload)
    except (ET.ParseError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise FetchFailed(f"parse failed for {source.id}: {exc}") from exc

    items: list[Item] = []
    for entry in raw[:config.FETCH_MAX_ITEMS_PER_SOURCE]:
        item = Item(
            source=source.id,
            title=entry["title"],
            url=canonical_url(entry["url"]) if entry["url"] else "",
            summary=entry["summary"],
            published=entry["published"],
        )
        if not item.title or not item.url:
            continue  # broken data: skip, do not crash the run
        item.quarantined_pattern = scan_hostile(item)
        items.append(item)
    return items, transport
