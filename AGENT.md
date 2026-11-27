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
  ├─ brief.py   — extractive summaries → Markdown brief in data/briefs/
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
| Append `data/library.jsonl` | append-only | new items only |
| Write `data/briefs/<date>.md` | create/overwrite today's brief | local files only |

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
