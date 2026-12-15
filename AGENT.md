# AGENT.md — Watchbrief

Track: **Research & Study** · Agentware 2026 · solo, Python 3.11+ stdlib only.

## What it is

A research brief agent. Trigger: a timer or one command. Job: watch a fixed
list of public sources, pull what is new, check it against a local reference
library, and draft a dated Markdown brief where every item carries its source
link. Nothing else.

## Architecture

```
main.py  — CLI + run orchestration (one run = one trace file)
  ├─ fetch.py   — allowlist check → transport (live HTTP or mock fixtures)
  │              → RSS/Atom/JSON parsing → hostile-input scan
  ├─ dedup.py   — canonical URL + content hash against data/library.jsonl
  ├─ topics.py  — deterministic keyword topic classifier
  ├─ brief.py   — extractive summaries → topic-grouped Markdown brief
  │              in data/briefs/ + multi-day archive index (INDEX.md)
  ├─ brakes.py  — spend / runtime / step caps + kill-switch file check
  └─ trace.py   — JSONL append-only event log in traces/<run-id>.jsonl
config.py — the watchlist and the limits; the only place a source can be added
```

No framework, no model call in leg 1. The pipeline is deliberately boring:
fetch → dedup → draft → trace. The model (optional, Day 2) only ever writes
summaries of already-fetched, already-quarantined items, and never decides
what to fetch.

## Tools (what the agent may call)

| Tool | Permission | Notes |
|---|---|---|
| HTTP GET to an allowlisted URL | read-only, 15 s timeout, 1 retry | see `fetch.py:ALLOWED`; anything else is refused pre-request |
| Read fixture files in `fixtures/` | read-only | mock mode only; no network at all |
| Append `traces/<run-id>.jsonl` | append-only | one event per line, never rewritten |
| Append `data/library.jsonl` | append-only | new items only, added after the brief is written so a brake stop never marks un-briefed items as seen |
| Write `data/briefs/<date>.md` + `INDEX.md` | create today's brief (same-day re-runs get `<date>-2.md`, never overwrite) + rebuild index | local files only |
| Create/delete `data/kill-switch` | via `--arm/--clear-kill-switch` only | the one-key stop; checked at run start, before each source, before the brief |
| Charge spend through `brakes.SpendLedger` | cap $0.00 by default | any charge above the cap is refused before money is spent |

The agent has **no** tool that sends mail, posts, messages anyone, spends
money, or touches credentials. There is no such code path to misuse.

## Permissions, in one line

Read the public web from five allowlisted hosts; write only local files under
this repo. Everything else is denied by construction, not by instruction.

## Track

Research & Study. The agent watches sources you care about and keeps your
reference library and reading briefs in order — the track's own example run
(a paper lands → check against what you hold → file it with notes → add it
to the brief) is exactly this pipeline.

## Models / stack used

- Leg 1: no model. Summaries are extractive (the item's own text, truncated).
- Stack: Python 3.12 stdlib (`urllib`, `xml.etree`, `json`, `hashlib`).
  No third-party packages, so a stranger needs nothing installed.
- Day 2 (planned): optional LLM summarisation behind
  `WATCHBRIEF_MODEL_API_KEY`; mock/extractive mode stays the default.

## Run modes

- `--mode mock` — fixtures in `fixtures/`, zero network, zero keys.
  Reproducible: the same fixture set always yields the same brief.
- `--mode live` — real allowlisted sources, still keyless.
- `./run.sh [--mode live|mock]` — one-line trigger from the repo root;
  the same line goes in cron for the daily 08:00 run (see README).
- `--arm-kill-switch` / `--clear-kill-switch` — stop / resume the agent.
  A run stopped by a brake exits with code 3.

## Brakes (leg 2 — enforced, verified)

- **Spend cap** `$0.00` (`WATCHBRIEF_SPEND_LIMIT_USD`): every model call
  must charge through `SpendLedger`; a charge over the cap raises before
  money is spent. No model call exists yet, so spend is $0.
- **Runtime cap** 600 s (`WATCHBRIEF_RUNTIME_LIMIT_SECONDS`): wall-clock
  deadline, checked before each source and before the brief.
- **Step cap** 200 (`WATCHBRIEF_MAX_STEPS`): one step per fetch attempt,
  item processed, and brief write.
- **Kill switch** `data/kill-switch` (`WATCHBRIEF_KILL_SWITCH_PATH`):
  checked at run start, before each source, and before the brief. A
  stopped run writes `run_killed` / `run_stopped` with the reason to its
  trace and writes no brief for unfinished work. Full verification log in
  `SAFETY.md`.
