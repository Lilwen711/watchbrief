"""Leg 2 tests: hard brakes, topic grouping, brief archive index.

Run from the repo root:  PYTHONPATH=src python3 -m unittest discover -s tests -v
"""
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from watchbrief import config
from watchbrief.brakes import (BrakeTriggered, Brakes, SpendLedger,
                               arm_kill_switch, clear_kill_switch)
from watchbrief.brief import build_brief, rebuild_index
from watchbrief.fetch import Item
from watchbrief.main import main as watchbrief_main
from watchbrief.main import run
from watchbrief.topics import classify, group_by_topic

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def fresh_copy(tmp: str) -> str:
    work = os.path.join(tmp, "repo")
    shutil.copytree(REPO, work,
                    ignore=shutil.ignore_patterns("data", "traces",
                                                  "__pycache__"))
    return work


class TestSpendCap(unittest.TestCase):
    def test_zero_cap_refuses_any_charge(self):
        ledger = SpendLedger(0.0)
        self.assertEqual(ledger.charge(0.0, what="no model call"), 0.0)
        with self.assertRaises(BrakeTriggered) as ctx:
            ledger.charge(0.01, what="test model call")
        self.assertEqual(ctx.exception.reason, "spend_limit")

    def test_positive_cap_allows_up_to_limit(self):
        ledger = SpendLedger(1.0)
        ledger.charge(0.6, what="call one")
        with self.assertRaises(BrakeTriggered):
            ledger.charge(0.5, what="call two")


class TestRuntimeCap(unittest.TestCase):
    def test_zero_runtime_limit_stops_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = fresh_copy(tmp)
            brakes = Brakes(base_dir=work, runtime_limit_seconds=0.0)
            summary = run(mode="mock", run_id="test-runtime",
                          base_dir=work, brakes=brakes)
            self.assertEqual(summary["stopped_by"], "runtime_limit")
            self.assertIsNone(summary["brief"])
            self.assertFalse(os.path.exists(
                os.path.join(work, "data", "briefs")))


class TestStepCap(unittest.TestCase):
    def test_tiny_step_cap_stops_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = fresh_copy(tmp)
            brakes = Brakes(base_dir=work, max_steps=3)
            summary = run(mode="mock", run_id="test-steps",
                          base_dir=work, brakes=brakes)
            self.assertEqual(summary["stopped_by"], "step_limit")
            self.assertIsNone(summary["brief"])
            self.assertLessEqual(summary["brakes"]["steps"], 4)

    def test_default_step_cap_allows_full_mock_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = fresh_copy(tmp)
            summary = run(mode="mock", run_id="test-steps-ok", base_dir=work)
            self.assertIsNone(summary["stopped_by"])
            self.assertEqual(summary["new_items"], 12)
            self.assertLessEqual(summary["brakes"]["steps"],
                                 config.MAX_STEPS_PER_RUN)


class TestKillSwitch(unittest.TestCase):
    def test_armed_switch_stops_run_at_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = fresh_copy(tmp)
            path = arm_kill_switch(work)
            self.assertTrue(os.path.exists(path))
            summary = run(mode="mock", run_id="test-killed",
                          base_dir=work)
            self.assertEqual(summary["stopped_by"], "kill_switch")
            self.assertIsNone(summary["brief"])
            self.assertEqual(summary["new_items"], 0)

    def test_clear_switch_rearms(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = fresh_copy(tmp)
            arm_kill_switch(work)
            self.assertIsNotNone(clear_kill_switch(work))
            self.assertIsNone(clear_kill_switch(work))  # already clear
            summary = run(mode="mock", run_id="test-rearmed", base_dir=work)
            self.assertIsNone(summary["stopped_by"])
            self.assertEqual(summary["new_items"], 12)

    def test_cli_exit_code_3_when_killed(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = fresh_copy(tmp)
            arm_kill_switch(work)
            code = watchbrief_main(["--mode", "mock", "--run-id", "test-cli",
                                    "--base-dir", work])
            self.assertEqual(code, 3)
            trace = os.path.join(work, "traces", "test-cli.jsonl")
            with open(trace, encoding="utf-8") as fh:
                kinds = [line.split('"event": ')[1].split('"')[1]
                         for line in fh if '"event": ' in line]
            self.assertIn("run_killed", kinds)
            self.assertIn("run_end", kinds)


class TestTopics(unittest.TestCase):
    def test_classify_by_keyword(self):
        arxiv = Item("arxiv_cs_ai", "A new benchmark for LLM reasoning",
                     "https://arxiv.org/abs/2611.1", "We train a transformer")
        self.assertEqual(classify(arxiv), "Agents & LLM tooling")

    def test_classify_falls_back_to_source_home(self):
        item = Item("arxiv_cs_cl", "Untitled note", "https://example.com/x",
                    "No keyword anywhere.")
        self.assertEqual(classify(item), "AI research")

    def test_group_by_topic_preserves_order(self):
        items = [
            Item("hackernews", "A rust CLI", "https://example.com/a", ""),
            Item("arxiv_cs_ai", "A paper", "https://arxiv.org/abs/1", ""),
            Item("hackernews", "Another rust tool", "https://example.com/b", ""),
        ]
        groups = group_by_topic(items)
        self.assertEqual([g[0] for g in groups],
                         ["Developer tools", "AI research"])
        self.assertEqual(len(groups[0][1]), 2)


class TestBriefArchive(unittest.TestCase):
    def test_brief_grouped_by_topic_and_index_rebuilt(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = fresh_copy(tmp)
            summary = run(mode="mock", run_id="test-index", base_dir=work)
            self.assertIsNone(summary["stopped_by"])
            briefs_dir = os.path.join(work, "data", "briefs")
            index = os.path.join(briefs_dir, "INDEX.md")
            self.assertTrue(os.path.exists(index))
            with open(index, encoding="utf-8") as fh:
                index_text = fh.read()
            today = datetime.now(timezone(timedelta(hours=8))).date()
            self.assertIn(today.isoformat(), index_text)
            self.assertIn("12 new item(s)", index_text)
            with open(summary["brief"], encoding="utf-8") as fh:
                brief = fh.read()
            self.assertIn("## ", brief)  # topic sections, not source sections
            self.assertIn("https://arxiv.org/abs/2611.12345", brief)

    def test_rebuild_index_over_multiple_days(self):
        with tempfile.TemporaryDirectory() as tmp:
            briefs = os.path.join(tmp, "briefs")
            os.makedirs(briefs)
            for date_str, count in (("2026-11-26", 5), ("2026-11-27", 0),
                                    ("2026-11-28", 12)):
                with open(os.path.join(briefs, f"{date_str}.md"),
                          "w", encoding="utf-8") as fh:
                    fh.write(f"# Research brief — {date_str}\n\n"
                             f"{count} new item(s) from 7 whitelisted source(s).\n")
            path = rebuild_index(briefs)
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            self.assertLess(text.index("2026-11-28"), text.index("2026-11-26"))
            self.assertIn("12 new item(s)", text)
            self.assertIn("0 new item(s)", text)


class TestDataLossRegressions(unittest.TestCase):
    """Agentware judge feedback: two ways items/briefs used to vanish."""

    def test_same_day_rerun_does_not_overwrite_first_brief(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = fresh_copy(tmp)
            first = run(mode="mock", run_id="test-day1-a", base_dir=work)
            with open(first["brief"], encoding="utf-8") as fh:
                first_text = fh.read()
            self.assertIn("12 new item(s)", first_text)
            second = run(mode="mock", run_id="test-day1-b", base_dir=work)
            # Second run is a new numbered file; the first is untouched.
            self.assertNotEqual(second["brief"], first["brief"])
            self.assertTrue(second["brief"].endswith("-2.md"))
            with open(first["brief"], encoding="utf-8") as fh:
                self.assertEqual(fh.read(), first_text)
            with open(os.path.join(work, "data", "briefs", "INDEX.md"),
                      encoding="utf-8") as fh:
                index_text = fh.read()
            self.assertIn(os.path.basename(first["brief"]), index_text)
            self.assertIn(os.path.basename(second["brief"]), index_text)

    def test_brake_stop_items_are_briefed_on_next_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = fresh_copy(tmp)
            # 5 steps covers the first source (fetch + 3 items); the
            # brake then fires before any brief exists, with new items
            # already fetched.
            brakes = Brakes(base_dir=work, max_steps=5)
            stopped = run(mode="mock", run_id="test-stopped",
                          base_dir=work, brakes=brakes)
            self.assertEqual(stopped["stopped_by"], "step_limit")
            self.assertIsNone(stopped["brief"])
            self.assertGreater(stopped["new_items"], 0)
            # Nothing may be recorded as seen: the next run must brief
            # the full set, including the items fetched before the stop.
            rerun = run(mode="mock", run_id="test-rerun", base_dir=work)
            self.assertIsNone(rerun["stopped_by"])
            self.assertEqual(rerun["new_items"], 12)
            with open(rerun["brief"], encoding="utf-8") as fh:
                self.assertIn("https://arxiv.org/abs/2611.12345", fh.read())


if __name__ == "__main__":
    unittest.main()
