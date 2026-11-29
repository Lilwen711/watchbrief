#!/usr/bin/env bash
# Watchbrief one-line trigger: run the daily brief, mock or live.
#
#   ./run.sh                # mock mode: fixed fixtures, zero network
#   ./run.sh --mode live    # live mode: real whitelisted sources
#
# Timed trigger (cron) — one line, runs the live brief every day at 08:00:
#   0 8 * * * cd /path/to/watchbrief && mkdir -p logs && ./run.sh --mode live >> logs/cron.log 2>&1
# (mkdir -p logs is load-bearing: a fresh clone has no logs/ directory.)
#
# One-key stop (kill switch) — stops a running run at its next check point,
# and blocks new runs until cleared:
#   python3 -m watchbrief.main --arm-kill-switch    (PYTHONPATH=src)
#   python3 -m watchbrief.main --clear-kill-switch
set -euo pipefail
cd "$(dirname "$0")"
PYTHONPATH=src python3 -m watchbrief.main "$@"
