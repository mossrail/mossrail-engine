#!/usr/bin/env python3
"""Real local CLI coverage of measured build and headless frame events."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
CAPTURE = ROOT / "tools/mossrail_metrics_capture.py"
ENGINE = ROOT / "build/engine"
PROJECT = ROOT / "demos/portable/ronda-neon"
COMMON = {"task", "kind", "at_ms", "duration_ms", "memory_bytes"}


@unittest.skipUnless(sys.platform == "linux", "Linux wait4 metrics")
class MetricsCaptureCLI(unittest.TestCase):
    def invoke(self, *args, timeout=15):
        return subprocess.run([sys.executable, str(CAPTURE), *map(str, args)], cwd=ROOT,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)

    def successful(self, kind, *args, timeout=15):
        task = "measurement:fixture-1"
        proc = self.invoke(kind, *args, "--task", task, timeout=timeout)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stderr, "")
        value = json.loads(proc.stdout)
        self.assertEqual(set(value), {"schema", "events"})
        self.assertEqual(value["schema"], "mossrail.metrics-events/v1")
        self.assertEqual(len(value["events"]), 1)
        event = value["events"][0]
        exact = COMMON | ({"frames"} if kind == "runtime" else {"executable_bytes"})
        self.assertEqual(set(event), exact)
        self.assertEqual((event["task"], event["kind"]), (task, kind))
        for key in exact - {"task", "kind"}:
            self.assertIs(type(event[key]), int)
            self.assertGreater(event[key], 0)
        self.assertEqual(event["memory_bytes"] % 1024, 0)
        return event

    def test_fixed_build_and_runtime_capture_real_measured_events(self):
        originally = time.time_ns() // 1_000_000
        built = self.successful("build", ROOT, timeout=310)
        self.assertEqual(built["executable_bytes"], ENGINE.stat().st_size)
        self.assertGreaterEqual(built["at_ms"], originally - 500)
        before = self.snapshot(PROJECT)
        run = self.successful("runtime", ENGINE, PROJECT, "--frames", 20)
        self.assertEqual(run["frames"], 20)
        self.assertGreaterEqual(run["at_ms"], built["at_ms"] - 500)
        self.assertEqual(self.snapshot(PROJECT), before, "Headless experiment wrote into the project.")

    @staticmethod
    def snapshot(project):
        return {path.relative_to(project).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in project.rglob("*") if path.is_file()}

    def test_rejects_untrusted_execution_targets_and_invalid_limits(self):
        with tempfile.TemporaryDirectory(prefix="mossrail-metrics-test-root-") as temp:
            foreign = Path(temp)
            self.reject("build", foreign, "--task", "wrong-root")
        self.reject("runtime", "/bin/sh", PROJECT, "--frames", 1, "--task", "invalid-engine")
        self.reject("runtime", ENGINE, PROJECT, "--frames", 3601, "--task", "too-many-frames")
        self.reject("runtime", ENGINE, PROJECT, "--frames", 1, "--task", "has spaces")

    def reject(self, *args):
        result = self.invoke(*args)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("mossrail metrics capture:", result.stderr)


if __name__ == "__main__":
    unittest.main()
