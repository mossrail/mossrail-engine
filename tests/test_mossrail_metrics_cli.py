#!/usr/bin/env python3
"""Integrated read-only metrics report from explicit, measured event streams."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "mossrail.metrics-events/v1"
REPORT = "mossrail.metrics-report/v1"
TIME = {"time_to_first_game_ms", "implementation_time_ms", "build_time_ms",
        "runtime_fps_milli", "peak_memory_bytes", "executable_size_bytes"}
QUALITY = {"regressions", "requirements_met", "visual_consistency_ppm", "bugs_found"}
USAGE = {"tokens_input", "tokens_output", "tokens_total", "api_calls", "api_errors",
         "correction_attempts", "human_interventions", "tasks_succeeded", "tasks_failed",
         "costs_micros_by_currency"}


def evt(task, kind, when, **data):
    return {"task": task, "kind": kind, "at_ms": when, **data}


class MetricsCLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="mossrail-metrics-")
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name)
        self.events_path = self.workspace / "events.json"
        self.marker = self.workspace / "unrelated.txt"
        self.marker.write_bytes(b"must not be changed")
        self.argv = [str(ROOT/"mossrail"), "--workspace", str(self.workspace),
                     "metrics", "report", "--events", "events.json"]

    def snapshot(self):
        return {p.relative_to(self.workspace).as_posix():
                None if p.is_dir() else hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.workspace.rglob("*")}

    def call(self, events=None, *, raw=None, source="events.json"):
        if raw is None:
            raw = json.dumps({"schema": SCHEMA, "events": events}).encode("utf-8")
        self.events_path.write_bytes(raw)
        start = self.snapshot()
        result = subprocess.run([*self.argv[:-1], source], cwd=ROOT, capture_output=True,
                                text=True, timeout=20)
        self.assertEqual(self.snapshot(), start, "Metrics report wrote into the workspace.")
        return result

    def report(self, events):
        result = self.call(events)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        report = json.loads(result.stdout)
        self.assertEqual(report["schema"], REPORT)
        self.assertEqual(report["source_sha256"], hashlib.sha256(self.events_path.read_bytes()).hexdigest())
        self.assertEqual(set(report["summary"]), TIME | QUALITY | USAGE)
        return report

    def deny(self, events=None, *, raw=None, code=None, source="events.json"):
        result = self.call(events, raw=raw, source=source)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "")
        diagnostic = json.loads(result.stderr)["diagnostics"][0]
        if code:
            self.assertEqual(diagnostic["code"], code, diagnostic)
        return diagnostic

    def test_integrated_all_metrics_and_scope(self):
        events = [
            evt("alpha", "task_started", 100),
            evt("alpha", "tokens", 102, input=12, output=34),
            evt("alpha", "api_call", 103, ok=True),
            evt("alpha", "api_call", 104, ok=False),
            evt("alpha", "correction", 105),
            evt("alpha", "human_intervention", 106),
            evt("alpha", "regression", 107, key="slider"),
            evt("alpha", "regression", 108, key="slider"),
            evt("alpha", "requirement_met", 109, key="help-catalog"),
            evt("alpha", "bug", 110, key="rounding"),
            evt("alpha", "visual", 111, score_ppm=0),
            evt("alpha", "visual", 112, score_ppm=900001),
            evt("alpha", "cost", 113, amount_micros=9000, currency="BRL"),
            evt("alpha", "first_playable", 115),
            evt("alpha", "build", 118, duration_ms=7, memory_bytes=1024, executable_bytes=301),
            evt("alpha", "runtime", 119, frames=90, duration_ms=1500, memory_bytes=2048),
            evt("alpha", "cost", 120, amount_micros=250, currency="USD"),
            evt("alpha", "implementation_completed", 140),
            evt("alpha", "task_finished", 160, success=True),
            evt("beta", "task_started", 101),
            evt("beta", "tokens", 102, input=2, output=3),
            evt("beta", "api_call", 110, ok=True),
            evt("beta", "regression", 113, key="slider"),
            evt("beta", "cost", 118, amount_micros=800, currency="BRL"),
            evt("beta", "first_playable", 126),
            evt("beta", "build", 128, duration_ms=4, memory_bytes=4096, executable_bytes=300),
            evt("beta", "runtime", 129, frames=28, duration_ms=700, memory_bytes=2049),
            evt("beta", "implementation_completed", 131),
            evt("beta", "task_finished", 150, success=False),
        ]
        # Test the actual documented input timestamp order, not grouped by task.
        events.sort(key=lambda row: row["at_ms"])
        report = self.report(events)
        self.assertEqual([row["task"] for row in report["tasks"]], ["alpha", "beta"])
        alpha, beta = (row["summary"] for row in report["tasks"])
        self.assertEqual(alpha, {
            "time_to_first_game_ms": 15, "implementation_time_ms": 40, "build_time_ms": 7,
            "runtime_fps_milli": 60000, "peak_memory_bytes": 2048, "executable_size_bytes": 301,
            "tokens_input": 12, "tokens_output": 34, "tokens_total": 46,
            "api_calls": 2, "api_errors": 1, "correction_attempts": 1, "human_interventions": 1,
            "tasks_succeeded": 1, "tasks_failed": 0, "costs_micros_by_currency": {"BRL": 9000, "USD": 250},
            "regressions": 1, "requirements_met": 1, "visual_consistency_ppm": 450000, "bugs_found": 1,
        })
        self.assertIsNone(beta["visual_consistency_ppm"])
        self.assertEqual({key: beta[key] for key in TIME}, {
            "time_to_first_game_ms": 25, "implementation_time_ms": 30, "build_time_ms": 4,
            "runtime_fps_milli": 40000, "peak_memory_bytes": 4096, "executable_size_bytes": 300,
        })
        self.assertEqual(report["summary"], {**alpha,
            "tokens_input": 14, "tokens_output": 37, "tokens_total": 51, "api_calls": 3,
            "tasks_failed": 1, "costs_micros_by_currency": {"BRL": 9800, "USD": 250},
            "regressions": 2, "time_to_first_game_ms": 40, "implementation_time_ms": 70,
            "build_time_ms": 11, "runtime_fps_milli": 53636, "peak_memory_bytes": 4096})
        self.assertEqual(self.report(events), report)

    def test_measured_zero_versus_unobserved(self):
        empty = self.report([])
        self.assertEqual(empty["tasks"], [])
        self.assertEqual({k: empty["summary"][k] for k in TIME | {"visual_consistency_ppm"}},
                         dict.fromkeys(TIME | {"visual_consistency_ppm"}))
        rows = [
            evt("zero", "task_started", 10),
            evt("zero", "first_playable", 10),
            evt("zero", "implementation_completed", 10),
            evt("zero", "visual", 10, score_ppm=0),
            evt("zero", "tokens", 10, input=0, output=0),
            evt("zero", "build", 10, duration_ms=0, memory_bytes=0, executable_bytes=0),
            evt("zero", "runtime", 10, frames=0, duration_ms=1, memory_bytes=0),
            evt("zero", "cost", 10, amount_micros=0, currency="BRL"),
            evt("zero", "task_finished", 10, success=True),
        ]
        observed = self.report(rows)["summary"]
        self.assertEqual({k: observed[k] for k in TIME | {"visual_consistency_ppm", "tokens_total"}},
                         dict.fromkeys(TIME | {"visual_consistency_ppm", "tokens_total"}, 0))
        self.assertEqual(observed["costs_micros_by_currency"], {"BRL": 0})
        self.assertEqual(empty["summary"]["costs_micros_by_currency"], {})
        for key in ("tokens_total", "tokens_input", "tokens_output"):
            self.assertIsNone(empty["summary"][key])
        self.assertEqual(self.report([evt("pending", "task_started", 5)])["summary"], empty["summary"])

    def test_rejects_untyped_duplicates_and_events_outside_task_range(self):
        start, end = evt("alpha", "task_started", 10), evt("alpha", "task_finished", 30, success=True)
        schema = "MR_METRICS_SCHEMA"
        timeline = "MR_METRICS_TIMELINE"
        bad = [
            (schema, [start, evt("alpha", "unknown", 20), end]),
            (schema, [start, evt("alpha", "tokens", 20, input=True, output=0), end]),
            (schema, [start, evt("alpha", "first_playable", 20, extra="no"), end]),
            (schema, [evt("alpha", "task_started", -1)]),
            (schema, [start, evt("alpha", "cost", 21, amount_micros=10, currency="brl"), end]),
            (timeline, [evt("alpha", "tokens", 9, input=0, output=0), start, end]),
            (timeline, [start, end, evt("alpha", "tokens", 31, input=0, output=0)]),
            (timeline, [start, evt("alpha", "task_started", 20), end]),
            (timeline, [start, evt("alpha", "first_playable", 18), evt("alpha", "first_playable", 21), end]),
            (timeline, [start, end, evt("alpha", "task_finished", 31, success=False)]),
            (timeline, [start, evt("alpha", "api_call", 20, ok=True),
                        evt("alpha", "tokens", 19, input=0, output=0), end]),
        ]
        for code, rows in bad:
            with self.subTest(rows=rows):
                self.deny(rows, code=code)
        self.deny(raw=b'{"schema":"mossrail.metrics-events/v1","events":[],"events":[]}', code=schema)


    def test_input_caps_and_aliases(self):
        size = 1024 * 1024
        payload = b'{"schema":"mossrail.metrics-events/v1","events":[]}'
        exact = payload.ljust(size, b" ")
        observed = self.call(raw=exact)
        self.assertEqual(observed.returncode, 0, observed.stderr)
        self.assertEqual(json.loads(observed.stdout)["source_sha256"], hashlib.sha256(exact).hexdigest())
        self.deny(raw=exact+b" ", code="MR_LIMIT")
        pending = evt("valid", "task_started", 0)
        correction = evt("valid", "correction", 1)
        self.deny([pending] + [correction]*4096, code="MR_METRICS_SCHEMA")
        self.deny([evt("task-"+str(i), "task_started", 0) for i in range(257)], code="MR_METRICS_SCHEMA")
        self.deny([], source="../events.json", code="MR_PATH")
        os.link(self.events_path, self.workspace/"alias.json")
        self.deny([], source="alias.json", code="MR_PATH")

    def test_runtime_measurement_bounds(self):
        start = evt("alpha", "task_started", 1)
        for frames, duration in ((-1, 1), (100_000_001, 1), (True, 1), (1, 0), (1, -1)):
            self.deny([start, evt("alpha", "runtime", 2, frames=frames,
                                  duration_ms=duration, memory_bytes=0)], code="MR_METRICS_SCHEMA")



if __name__ == "__main__":
    unittest.main()
