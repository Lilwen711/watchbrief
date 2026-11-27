# Watchbrief — a research brief agent you can walk away from

Agentware 2026 · Track: **Research & Study** · Solo build, written entirely
inside the 72-hour window (2026-11-28 02:00 → 2026-12-01 02:00 CST).

Watchbrief watches a fixed list of public sources, pulls what is new, checks
it against a local reference library, and drafts a Markdown brief with a
source link for every item. It does one job, end to end, with no human in the
loop — and it is engineered to stop.

## What it does

1. **Fetch (whitelist only).** It fetches exactly the sources in
   `src/watchbrief/config.py` — Hacker News RSS, GitHub Trending (public
   search API, unauthenticated) and selected repo Releases (Atom), arXiv
   cs.AI / cs.CL RSS, Product Hunt RSS. Any other address is refused before
   any request is made, and the refusal is written to the trace.
2. **Deduplicate.** Items are checked against a local library
   (`data/library.jsonl`, keyed by canonical URL + content hash). Only new
   items reach the brief.
3. **Draft a brief.** New items are assembled into a dated Markdown brief in
   `data/briefs/` with a title, a source link and a short extractive summary.
4. **Leave a trace.** Every run appends JSONL events to `traces/` — what it
   saw, what it decided, which tool it called, what came back.

## Quick start (under 15 minutes, $0)

Requires Python 3.11+ and nothing else — standard library only, no
dependencies to install, no API key.

```bash
git clone <this repo>
cd watchbrief
# Mock mode: fixed fixtures, zero network, zero keys. Full pipeline in one run.
PYTHONPATH=src python3 -m watchbrief.main --mode mock
# Live mode: fetches the real whitelisted sources (still no key needed).
PYTHONPATH=src python3 -m watchbrief.main --mode live
```

Output: a brief at `data/briefs/<today>.md` and a trace at
`traces/<run-id>.jsonl`. Run the tests with:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## What a test run costs

$0. Mock mode makes no network requests. Live mode only reads public,
keyless feeds. No model is called in leg 1 — summaries are extractive
(first ~180 characters of the item's own description, marked as excerpt).

## Honest limits (leg 1, 2026-11-28)

- Summaries are extractive, not LLM-written; there is no model call yet.
- The four hard brakes (spend / runtime / step caps and the kill switch) are
  specified in `SAFETY.md` and land in leg 2 (Day 2). The fetch allowlist,
  hostile-input quarantine and local-only writes are already enforced in code.
- The official Trap Pack was not obtainable from the public site at kickoff
  (it is distributed via Discord, which this solo entrant does not use); leg 1
  defends against the hostile-input classes the brief describes — prompt
  injection, conflicting instructions, broken data — and the real Trap Pack
  run is scheduled for Day 3. See `tests/` for the local hostile fixtures.
- GitHub Trending has no official RSS feed, so leg 1 reads it through
  GitHub's public repository-search API (unauthenticated, keyless), which is
  the same public data, fetched from an allowlisted host.

## Layout

```
├── README.md / AGENT.md / SAFETY.md / .agentware.toml / .env.example / LICENSE
├── src/watchbrief/   # all code, written this weekend
│   ├── config.py     # watchlist + limits (single source of truth)
│   ├── fetch.py      # allowlist-guarded fetching + hostile-input scan
│   ├── dedup.py      # local library, canonical-URL + hash dedup
│   ├── trace.py      # JSONL trace writer
│   ├── brief.py      # Markdown brief assembly
│   └── main.py       # CLI: --mode mock|live
├── fixtures/         # fixed mock sources (zero-key runs)
├── tests/            # unit tests + hostile fixtures (Trap Pack results land here)
├── traces/           # real run logs, start to finish
└── data/             # local library + generated briefs (git-ignored outputs)
```
