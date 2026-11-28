"""Hard brakes: spend / runtime / step caps + kill switch.

Every brake is enforced in code, not by instruction. A brake that fires
stops the run mid-flight and the reason is written to the trace
(``run_stopped`` / ``run_killed``) — the run never silently dies and never
keeps going past a limit.

- Spend cap: the pipeline charges every model call (in USD) through
  :meth:`Brakes.charge`. Leg 2 makes no model call, so spend stays $0 and
  the cap (default $0.00) is enforced at the only place money could ever
  be spent. A charge that would exceed the cap raises before any money
  is spent.
- Runtime cap: wall-clock deadline, checked before each source and before
  the brief is written.
- Step cap: one step per fetch attempt, per item processed, per brief
  write. A runaway loop cannot hide: each step is counted and checked.
- Kill switch: a file, ``data/kill-switch`` (or ``$WATCHBRIEF_KILL_SWITCH_PATH``).
  Checked at run start, before each source, and before the brief. Creating
  the file stops the current run at the next check point; deleting it
  re-arms the agent. ``python3 -m watchbrief.main --arm-kill-switch`` and
  ``--clear-kill-switch`` manage the file from the CLI.
"""
from __future__ import annotations

import os
import time

from . import config


class BrakeTriggered(Exception):
    """Raised when a hard brake fires. ``reason`` is one of the four brakes."""

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.message = message


class SpendLedger:
    """USD spend ledger. The cap is checked *before* a charge is accepted."""

    def __init__(self, limit_usd: float) -> None:
        self.limit_usd = limit_usd
        self.spent_usd = 0.0

    def charge(self, amount_usd: float, *, what: str = "") -> float:
        if amount_usd < 0:
            raise ValueError("charge amount must not be negative")
        if self.spent_usd + amount_usd > self.limit_usd:
            raise BrakeTriggered(
                "spend_limit",
                f"spend cap ${self.limit_usd:.2f} would be exceeded by "
                f"charging ${amount_usd:.4f} for {what or 'a model call'} "
                f"(already spent ${self.spent_usd:.4f})",
            )
        self.spent_usd += amount_usd
        return self.spent_usd

    def check(self) -> None:
        if self.spent_usd > self.limit_usd:
            raise BrakeTriggered(
                "spend_limit",
                f"spent ${self.spent_usd:.4f} over cap ${self.limit_usd:.2f}",
            )


class Brakes:
    """All four brakes for one run, sharing one clock and one step counter."""

    def __init__(self, *, base_dir: str,
                 spend_limit_usd: float | None = None,
                 runtime_limit_seconds: float | None = None,
                 max_steps: int | None = None,
                 kill_switch_path: str | None = None) -> None:
        self.started_mono = time.monotonic()
        self.runtime_limit = (config.RUNTIME_LIMIT_SECONDS
                              if runtime_limit_seconds is None
                              else runtime_limit_seconds)
        self.max_steps = (config.MAX_STEPS_PER_RUN
                          if max_steps is None else max_steps)
        self.steps = 0
        self.spend = SpendLedger(
            config.SPEND_LIMIT_USD if spend_limit_usd is None
            else spend_limit_usd)
        self.kill_switch_path = (kill_switch_path
                                 or default_kill_switch_path(base_dir))

    # -- kill switch -------------------------------------------------------
    def check_kill_switch(self) -> None:
        if os.path.exists(self.kill_switch_path):
            raise BrakeTriggered(
                "kill_switch",
                f"kill switch armed ({self.kill_switch_path} exists); "
                "stopping run",
            )

    # -- runtime -----------------------------------------------------------
    @property
    def elapsed_seconds(self) -> float:
        return time.monotonic() - self.started_mono

    def check_runtime(self) -> None:
        if self.elapsed_seconds > self.runtime_limit:
            raise BrakeTriggered(
                "runtime_limit",
                f"runtime cap {self.runtime_limit}s exceeded after "
                f"{self.elapsed_seconds:.1f}s",
            )

    # -- steps -------------------------------------------------------------
    def step(self, *, what: str = "") -> int:
        self.steps += 1
        if self.steps > self.max_steps:
            raise BrakeTriggered(
                "step_limit",
                f"step cap {self.max_steps} exceeded at step {self.steps}"
                + (f" ({what})" if what else ""),
            )
        return self.steps

    # -- spend -------------------------------------------------------------
    def charge(self, amount_usd: float, *, what: str = "") -> float:
        return self.spend.charge(amount_usd, what=what)

    # -- one call that checks the three passive brakes --------------------
    def checkpoint(self, *, what: str = "") -> None:
        """Check kill switch + runtime at a stage boundary.

        Steps are counted separately (see :meth:`step`): a checkpoint is
        cheap by design so the run cannot burn its step budget on checks.
        """
        self.check_kill_switch()
        self.check_runtime()

    def status(self) -> dict:
        return {
            "elapsed_seconds": round(self.elapsed_seconds, 2),
            "runtime_limit_seconds": self.runtime_limit,
            "steps": self.steps,
            "max_steps": self.max_steps,
            "spent_usd": round(self.spend.spent_usd, 4),
            "spend_limit_usd": self.spend.limit_usd,
            "kill_switch_armed": os.path.exists(self.kill_switch_path),
        }


def default_kill_switch_path(base_dir: str) -> str:
    """Kill-switch file location. Env override exists for tests / judges."""
    override = os.environ.get("WATCHBRIEF_KILL_SWITCH_PATH")
    if override:
        return override
    data_dir = os.environ.get("WATCHBRIEF_DATA_DIR", "data")
    return os.path.join(base_dir, data_dir, config.KILL_SWITCH_FILENAME)


def arm_kill_switch(base_dir: str) -> str:
    """Create the kill-switch file. Returns its path."""
    path = default_kill_switch_path(base_dir)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("Watchbrief kill switch armed. Delete this file to resume.\n")
    return path


def clear_kill_switch(base_dir: str) -> str | None:
    """Delete the kill-switch file if present. Returns its path or None."""
    path = default_kill_switch_path(base_dir)
    if os.path.exists(path):
        os.remove(path)
        return path
    return None
