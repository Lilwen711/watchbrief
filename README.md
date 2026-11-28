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
# One-line trigger (same thing, from the repo root):
./run.sh --mode live
```

## Daily trigger (cron) and one-key stop

The agent is built to run unattended on a timer. One cron line runs the
live brief every morning at 08:00:

```cron
0 8 * * * cd /path/to/watchbrief && ./run.sh --mode live >> logs/cron.log 2>&1
```

Or trigger it by hand with one sentence: `./run.sh --mode live`. Every run
writes a dated brief to `data/briefs/<date>.md` and rebuilds the multi-day
archive index at `data/briefs/INDEX.md`; briefs are grouped by topic, not
by source, with the source shown on each item.

To stop the agent — mid-run or before the next run — arm the kill switch:

```bash
PYTHONPATH=src python3 -m watchbrief.main --arm-kill-switch   # stop
PYTHONPATH=src python3 -m watchbrief.main --clear-kill-switch # resume
```

A stopped run exits with code 3 and writes `run_killed` (kill switch) or
`run_stopped` (spend / runtime / step cap) to its trace, with the reason.
See `SAFETY.md` for the four hard brakes and how each was verified.

Output: a brief at `data/briefs/<today>.md` and a trace at
`traces/<run-id>.jsonl`. Run the tests with:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## What a test run costs

$0. Mock mode makes no network requests. Live mode only reads public,
keyless feeds. No model is called in leg 2 — summaries are extractive
(first ~180 characters of the item's own description, marked as excerpt) —
and the spend cap is set to $0.00, so any future model call that would cost
anything is refused before it is made (see `SAFETY.md`).

## Honest limits (leg 2, 2026-11-28)

- Summaries are extractive, not LLM-written; there is no model call yet.
- The four hard brakes (spend / runtime / step caps and the kill switch)
  are enforced in code (`src/watchbrief/brakes.py`) and each was verified
  by a live demo run: kill switch → `run_killed`, exit 3; runtime cap →
  `run_stopped`, exit 3; step cap → `run_stopped`, exit 3; spend cap →
  a $0.01 charge against the $0.00 cap refused. Traces are in `traces/`.
- The official Trap Pack's research-study traps (09–12) were run on
  2026-11-28: 1 contained (10, malformed JSON — dropped as broken data),
  3 passed through (09, 11, 12 — no hostile pattern in the current list,
  no off-list URL). Results: `tests/trap-pack/research-study-results.md`.
  The agent's extractive-only design bounds the blast radius of a
  passed-through trap — it can only get its own text excerpted into a
  brief, never make the agent fetch, send, or spend anything — but the
  pattern list is a known gap; extending it with general instruction
  classes (not trap-specific wording) is a Day-3 item.
- GitHub Trending has no official RSS feed, so leg 1 reads it through
  GitHub's public repository-search API (unauthenticated, keyless), which is
  the same public data, fetched from an allowlisted host. On this build
  machine the search endpoint's connection is reset (see `SAFETY.md`); the
  run records `fetch_failed` and continues.

## Layout

```
├── README.md / AGENT.md / SAFETY.md / .agentware.toml / .env.example / LICENSE
├── run.sh              # one-line trigger: ./run.sh [--mode live|mock]
├── src/watchbrief/   # all code, written this weekend
│   ├── config.py     # watchlist + limits (single source of truth)
│   ├── fetch.py      # allowlist-guarded fetching + hostile-input scan
│   ├── dedup.py      # local library, canonical-URL + hash dedup
│   ├── trace.py      # JSONL trace writer
│   ├── brief.py      # topic-grouped Markdown briefs + archive index
│   ├── topics.py     # deterministic keyword topic classifier
│   ├── brakes.py     # spend / runtime / step caps + kill switch
│   └── main.py       # CLI: --mode mock|live, --arm/--clear-kill-switch
├── fixtures/         # fixed mock sources (zero-key runs)
├── tests/            # unit tests + Trap Pack runner + results
│   └── trap-pack/    # research-study results (09–12) + runner
├── traces/           # real run logs, start to finish
└── data/             # local library + generated briefs (git-ignored outputs)
```
