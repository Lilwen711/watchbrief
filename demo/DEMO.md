# Demo video — Watchbrief, one unattended run

**File:** `demo/watchbrief-demo.mp4` — 1280×720, H.264, **36.9 s**
(under the 3-minute limit). Rendered 2026-11-29 from the verbatim output
of a real run; re-render with `python3 demo/render_demo.py`.

## What it shows

One complete unattended run, from trigger to brief:

| Step | What the video shows |
| --- | --- |
| Trigger | `$ ./run.sh --mode live` — the same one-line command the daily cron runs |
| Run | `run 20261129-020931 (live): 40 new, 0 quarantined` |
| Brief | `data/briefs/2026-11-29.md` — the first 25 lines, on screen |
| Trace | `traces/20261129-020931.jsonl` — 137 events; 6 sources `fetch_ok`, 1 `fetch_failed` |

The run is real: it fetched the live whitelisted sources at 02:09 UTC on
2026-11-29, took ~10 s, cost $0, and wrote the brief and trace that are
in this repo. The brief text on screen is verbatim fetched content —
including one real Hacker News headline with strong language, shown as-is
because it is what the agent actually briefed.

One honest blemish, kept in the video: the GitHub Trending source
(`api.github.com`) failed once in this run with a reset connection
(`fetch_failed`), and the run continued with the other six sources. The
endpoint itself was retested the same morning — 8/8 probes (curl and
Python urllib, with the agent's own headers) succeeded — so the failure
was intermittent, not a block. See README / SAFETY.md for the conclusion.

## How it was made

This build machine has no terminal emulator installed, so the video is a
replay render, not a screen capture: the run's complete stdout was
captured verbatim to `demo/demo-transcript.txt`, and
`demo/render_demo.py` draws it as terminal frames (PIL, DejaVu Sans Mono)
and encodes them with ffmpeg. No output line was edited — lines are only
wrapped at 95 columns. The transcript, the brief and the trace in this
repo let anyone verify that what the video shows is what the run did.

## Daily trigger (cron) — decided 2026-11-29

**Not installed on this build machine.** The daily trigger is **08:00
CST**, via the one-line cron entry in the README, to be installed on the
operator's always-on host. This VM is a build machine whose uptime is not
guaranteed, so installing a cron here would claim daily operation that
cannot be verified. The demo shows the exact command that cron line runs,
so the unattended behaviour is demonstrated, not just documented.
