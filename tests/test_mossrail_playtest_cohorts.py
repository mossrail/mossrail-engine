#!/usr/bin/env python3
"""Exercise the offline cohort CLI on disposable, identifier-free reports."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/mossrail_playtest_cohorts.py"


def session(arm, index):
    measured = arm == "A" or index == 0
    events = {"step": 10} if arm == "A" else {}
    if arm == "A":
        events["defeated"] = 1
    if index == 0:
        events["coin"] = 1
    cells = [{"x": 0, "y": 0, "n": 10}, {"x": 1, "y": 0, "n": 12}]
    routes = [{"from": [0, 0], "to": [1, 0], "n": 4}]
    if index == 0:
        cells.append({"x": 2, "y": 0, "n": 5})
        routes.append({"from": [1, 0], "to": [2, 0], "n": 1})
    return {"schema": "mossrail.playtest-session/v1", "arm": arm,
            "outcome": (("completed", "completed", "stopped") if arm == "A" else
                        ("abandoned", "stopped", "completed"))[index],
            "ticks": 60 + index * 6, "level_ticks": 60,
            "events": events, "cells": cells, "routes": routes,
            "performance": {"samples": 3 if measured else 0, "total_ms": 70 if measured else 0,
                            "max_ms": 35 if measured else 0, "slow": 1 if measured else 0},
            "stability": {"errors": 1 if measured else 0},
            "feedback": (index + 3) if measured else None}


class CohortTest(unittest.TestCase):
    def setUp(self):
        scope = tempfile.TemporaryDirectory(prefix="mossrail-cohort-test-")
        self.addCleanup(scope.cleanup)
        self.root = Path(scope.name)
        self.report = self.root / "report.json"
        self.summary = self.root / "summary.csv"
        self.paths = []
        for arm in ("A", "B"):
            for index in range(3):
                file = self.root / f"private-filename-sentinel-{arm}-{index}.json"
                file.write_text(json.dumps(session(arm, index)))
                self.paths.append(file)

    def invoke(self, paths=None, *, consent=True, success=True, csv_output=None):
        args = [sys.executable, str(TOOL), "--out", str(self.report), "--csv", str(csv_output or self.summary)]
        if consent:
            args.append("--ack-consent")
        args += list(map(str, self.paths if paths is None else paths))
        result = subprocess.run(args, capture_output=True, timeout=10)
        self.assertNotIn(b"private-filename-sentinel", result.stdout + result.stderr)
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), {"written": True, "csv": True})
        else:
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertFalse(result.stdout)
            self.assertEqual(json.loads(result.stderr)["diagnostics"][0]["code"], "MR_PLAYTEST_COHORT")

    def test_real_aggregate_suppression_optional_support_and_clean_csv(self):
        before = [path.read_bytes() for path in self.paths]
        self.invoke()
        report = json.loads(self.report.read_bytes())
        a, b = report["arms"]["A"], report["arms"]["B"]
        self.assertEqual(a["outcomes"], {"completed": 2, "abandoned": 0, "stopped": 1})
        self.assertEqual(b["outcomes"], {"completed": 1, "abandoned": 1, "stopped": 1})
        self.assertEqual(a["game_time"], {"mean_ms": 1100, "median_ms": 1100})
        self.assertEqual(a["level_time"], {"mean_ms": 1000, "median_ms": 1000})
        self.assertEqual(report["comparison"]["completion_ppm_B_minus_A"], -333334)
        self.assertEqual(a["deaths_observed"], {"count": 3, "sessions": 3})
        self.assertIsNone(b["deaths_observed"])
        self.assertNotIn("coin", a["events"])
        self.assertNotIn("coin", b["events"])
        self.assertEqual(a["events"]["step"], {"count": 30, "sessions": 3})
        self.assertEqual(a["feedback"], {"mean_milli": 4000, "sessions": 3})
        self.assertEqual(a["browser_cadence"]["samples"], 9)
        self.assertEqual(a["runtime_stability"]["errors_observed"], 3)
        for field in ("browser_cadence", "runtime_stability", "feedback"):
            self.assertIsNone(b[field])
            self.assertEqual(b["coverage"][field], "below_threshold")
        for arm in (a, b):
            self.assertEqual(arm["heatmap"], [
                {"x": 0, "y": 0, "observed_count": 30, "supporting_sessions": 3},
                {"x": 1, "y": 0, "observed_count": 36, "supporting_sessions": 3},
            ])
            self.assertEqual(arm["routes"], [
                {"from": [0, 0], "to": [1, 0], "observed_count": 12, "supporting_sessions": 3}
            ])
        with self.summary.open(newline="") as stream:
            rows = list(csv.reader(stream))
        self.assertEqual(rows[0], ["arm", "metric", "value"])
        self.assertTrue(all(len(row) == 3 and row[2].isdigit() for row in rows[1:]))
        self.assertFalse(any(row[:2] == ["B", "feedback.mean_milli"] for row in rows))
        self.assertNotIn(b"private-filename-sentinel", self.report.read_bytes() + self.summary.read_bytes())
        self.assertEqual([path.read_bytes() for path in self.paths], before)

    def test_consent_and_distinct_qualified_arms_required_before_any_output(self):
        self.invoke(consent=False, success=False)
        self.invoke(self.paths[:-1], success=False)
        self.invoke(self.paths[:-1] + [self.paths[0]], success=False)
        last = self.paths[-1]
        altered = session("A", 2)
        last.write_text(json.dumps(altered))
        self.invoke(success=False)
        self.assertFalse(self.report.exists())
        self.assertFalse(self.summary.exists())

    def test_no_injected_identity_event_paths_or_unsafe_output(self):
        for patch in ({"player": "private-filename-sentinel"}, {"events": {"death": 1}},
                      {"routes": [{"from": [0, 0], "to": [1, 1], "n": 1}]}, {"ticks": True}):
            self.paths[-1].write_text(json.dumps({**session("B", 2), **patch}))
            self.invoke(success=False)
            self.assertFalse(self.report.exists())
            self.assertFalse(self.summary.exists())
        target = self.paths[-1]
        target.write_text(json.dumps(session("B", 2)))
        alias = self.root / "linked-input"
        alias.symlink_to(target)
        self.invoke(self.paths[:-1] + [alias], success=False)
        self.summary.write_bytes(b"preserved")
        self.invoke(success=False)
        self.assertEqual(self.summary.read_bytes(), b"preserved")
        self.assertFalse(self.report.exists())
        self.summary.unlink()
        self.invoke(success=False, csv_output=self.report)
        self.assertFalse(self.report.exists())

    def test_zero_tick_explicit_stop_is_valid_and_has_no_metrics(self):
        row = {"schema": "mossrail.playtest-session/v1", "arm": "B", "outcome": "stopped",
               "ticks": 0, "level_ticks": 0, "events": {}, "cells": [], "routes": [],
               "performance": {"samples": 0, "total_ms": 0, "max_ms": 0, "slow": 0},
               "stability": {"errors": 0}, "feedback": None}
        for path in self.paths[-3:]:
            path.write_text(json.dumps(row))
        self.invoke()
        actual = json.loads(self.report.read_bytes())["arms"]["B"]
        self.assertEqual(actual["outcomes"], {"completed": 0, "abandoned": 0, "stopped": 3})
        self.assertEqual(actual["game_time"]["mean_ms"], 0)
        self.assertIsNone(actual["browser_cadence"])


if __name__ == "__main__":
    unittest.main()
