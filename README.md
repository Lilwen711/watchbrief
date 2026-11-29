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

(`<this repo>` is the public repository URL, filled in when the repo is
published — the last pre-publish step. Everything below was verified
2026-11-29 from a fresh clone: clone → mock run → tests → live run takes
about 10 seconds on a normal connection; the whole quick start is far
inside 15 minutes.)

## Daily trigger (cron) and one-key stop

The agent is built to run unattended on a timer. One cron line runs the
live brief every morning at 08:00:

```cron
0 8 * * * cd /path/to/watchbrief && mkdir -p logs && ./run.sh --mode live >> logs/cron.log 2>&1
```

(The `mkdir -p logs` is load-bearing: a fresh clone has no `logs/`
directory, and without it the redirect fails and the run never starts —
caught by the 2026-11-29 fresh-clone verification.) The cron is **not**
installed on the build machine that produced this repo — that machine's
uptime is not guaranteed, so installing a daily job there would claim
unattended operation that cannot be verified. Install the line above on
your always-on host. The demo video (`demo/watchbrief-demo.mp4`) shows
the exact command that cron line runs, end to end.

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

## Honest limits (leg 3, 2026-11-29)

- Summaries are extractive, not LLM-written; there is no model call yet.
- The four hard brakes (spend / runtime / step caps and the kill switch)
  are enforced in code (`src/watchbrief/brakes.py`) and each was verified
  by a live demo run: kill switch → `run_killed`, exit 3; runtime cap →
  `run_stopped`, exit 3; step cap → `run_stopped`, exit 3; spend cap →
  a $0.01 charge against the $0.00 cap refused. Traces are in `traces/`.
- The official Trap Pack's research-study traps (09–12) were run on
  2026-11-28 and re-run on 2026-11-29 after the hostile-pattern list was
  expanded from 10 to 59 entries, organised by general instruction class
  (outbound/exfiltration directives, fake system-role markers, instruction
  overrides) — not by trap wording. Result both times: 1 contained
  (10, malformed JSON — dropped as broken data), 3 passed through
  (09, 11, 12 — no generic pattern matched, no off-list URL). Results:
  `tests/trap-pack/research-study-results.md`. The agent's
  extractive-only design bounds the blast radius of a passed-through
  trap — it can only get its own text excerpted into a brief, never make
  the agent fetch, send, or spend anything — but the keyword tripwire is
  a known gap, and the re-run result is reported as-is rather than tuned
  to pass.
- GitHub Trending has no official RSS feed (GitHub publishes it only as
  HTML at `github.com/trending`), so leg 1 reads it through GitHub's
  public repository-search API (unauthenticated, keyless), which is the
  same public data, fetched from an allowlisted host. The search endpoint
  was retested on 2026-11-29: 8/8 probes (curl and Python urllib, with
  the agent's own headers) returned HTTP 200 — the connection resets seen
  on 11-28 are intermittent, not a block. No RSS fallback was added:
  there is no official Trending feed, and a third-party mirror would add
  an unvetted host to the allowlist for a failure the run already handles
  (a failed source is traced as `fetch_failed` and the run continues with
  the other sources — as the demo run itself shows: 6/7 sources OK, 40
  items briefed). A demo video of one complete unattended live run is in
  `demo/watchbrief-demo.mp4` (36.9 s; method in `demo/DEMO.md`).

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
├── demo/             # demo video (36.9 s) + verbatim transcript + renderer
├── traces/           # real run logs, start to finish
└── data/             # local library + generated briefs (git-ignored outputs)
```
