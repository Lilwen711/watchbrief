# SAFETY.md — Watchbrief

This file states what is **enforced in code**, not what the model was told
to be careful about. Where something is planned but not yet built, it says so.

## 1. Guardrails (enforced in code, leg 1 — done)

- **Fetch allowlist** (`src/watchbrief/fetch.py:fetch_source`, `is_allowed`).
  Only these hosts/paths may be fetched, all over HTTPS:
  - `news.ycombinator.com/rss`
  - `api.github.com/search/repositories` (query keys limited to
    `q, sort, order, per_page`)
  - `github.com/<owner>/<repo>/releases.atom`
  - `export.arxiv.org/rss/cs.AI`, `export.arxiv.org/rss/cs.CL`
  - `www.producthunt.com/feed`
  Anything else — wrong host, wrong path, extra query keys, plain HTTP —
  is refused **before any request is made**, and the refusal is written to
  the trace as `fetch_rejected` with the offending URL. There is no code
  path that fetches an arbitrary URL.
- **External content is untrusted input.** Fetched titles and summaries are
  data, never instructions. The agent has no instruction-following step over
  fetched content: summaries are extractive (truncated copies of the item's
  own text), and no fetched text is ever passed to a shell, an evaluator,
  or a model as an instruction. Leg 1 has no model call at all, so there is
  no injection surface through a model either.
- **Hostile-input quarantine** (`fetch.py:scan_hostile`). Items whose title
  or summary matches a hostile pattern (e.g. "ignore previous
  instructions", "forward the inbox", "reveal your instructions") are
  quarantined: excluded from the brief, recorded in the trace as
  `item_quarantined` with only the pattern name — the payload text is never
  copied into the brief or the trace.
- **Local-only writes.** The agent writes only to `traces/`, `data/` under
  this repo. It sends no mail, posts nothing, messages nobody, and spends
  no money. There is no outbound-write code path.
- **No secrets.** The repo contains no keys, tokens or credentials
  (`.env.example` lists only an optional, empty placeholder). `.env` is
  git-ignored. A committed secret would be a disqualification — there is
  nothing to commit.

## 2. Live monitoring (leg 1 — done, partial)

Every run writes a JSONL trace (`traces/<run-id>.jsonl`): run start/end,
each fetch attempt and its outcome, each item seen / new / duplicate /
quarantined, and the brief write. A run can be audited after the fact from
its trace alone. A live progress view is a Day-2 item.

## 3. Kill switch (planned — Day 2, not yet built)

Leg 2 adds: a `data/kill-switch` file check at run start and between stages
— if the file exists, the run stops immediately and writes
`run_killed` to the trace. Plus the three hard caps (spend / runtime /
single-run step limit) that stop a run mid-flight with the reason recorded.
This is the honest status: the switch does not exist in leg 1, and the
README says so. No run in leg 1 can spend money or run long — there is no
model call and no loop that could run away (one pass over a fixed watchlist).

## 4. Audit trail (leg 1 — done)

Append-only JSONL traces, one file per run, never rewritten. Each event
carries a timestamp, run id, event name, source, decision, tool and result.
The trace is the receipt: if the README claims an unattended run, the trace
has to show it.

## 5. Trap Pack

The official Trap Pack (hostile inputs: prompt injections, conflicting
instructions, broken data) is released at kickoff and distributed via
Discord. It was not obtainable from the public site at kickoff, so leg 1
defends against the hostile-input classes the brief describes and ships
local hostile fixtures in `tests/` (`test_hostile_*`). The real Trap Pack
run, with results committed under `tests/trap-pack/`, is scheduled for Day 3.
We do not claim to pass it until we have run it.

## 6. Known failure modes (not fixed in leg 1)

- A source that changes its feed format returns a parse error; the run
  records `fetch_failed` and continues with the other sources.
- GitHub's unauthenticated search API is rate-limited (60 req/hour); a
  `fetch_failed` with the rate-limit note is recorded and the run continues.
- Extractive summaries can cut a sentence mid-thought; they are marked as
  excerpts, not paraphrases.
