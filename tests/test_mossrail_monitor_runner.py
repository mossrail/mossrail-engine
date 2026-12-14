#!/usr/bin/env python3
"""Isolated local fixture for the monitored native process and journal CAS."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_document import Fault, Workspace
import mossrail_monitor_runner as runner
import mossrail_monitor_store as store

ENGINE = ROOT / "build/engine"
DEMO = ROOT / "demos/portable/ronda-neon"
JOURNAL = ".monitor"
SESSION = "fixture-run"
PROJECT = "ronda/project.json"


class NativeRunner(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory(prefix="mossrail-native-monitor-test-")
        self.addCleanup(holder.cleanup)
        self.root = Path(holder.name)
        shutil.copytree(DEMO, self.root / "ronda")
        self.work = Workspace(self.root, ENGINE, read_only=True)
        self.addCleanup(self.work.__exit__, None, None, None)
        store.create(self.work, JOURNAL, SESSION, "fixture-agent")
        self.original = (self.root / PROJECT).read_bytes()

    def invoke(self, project=PROJECT, frames=12):
        return runner.run(self.work, JOURNAL, SESSION, project, frames)

    def assert_state(self, result, state):
        self.assertEqual(store.state(result), state)
        self.assertEqual(result, store.read(self.work, JOURNAL, SESSION))
        self.assertEqual((self.root / PROJECT).read_bytes(), self.original)
        self.assertIs(type(result["events"][-1]["duration_ms"]), int)
        self.assertGreaterEqual(result["events"][-1]["duration_ms"], 0)

    def test_observes_a_real_native_artifact_and_preserves_authored_inputs(self):
        result = self.invoke()
        self.assert_state(result, "finished")
        self.assertEqual([row["kind"] for row in result["events"]], ["created", "started", "finished"])
        started = result["events"][1]
        self.assertEqual(started["project"], PROJECT)
        self.assertEqual(started["project_sha256"], hashlib.sha256(self.original).hexdigest())
        self.assertEqual(started["frames_requested"], 12)
        final = result["events"][-1]
        self.assertEqual(final["frames"], 12)
        self.assertEqual(set(p.name for p in self.root.iterdir()), {"ronda", JOURNAL})
        # Independently reproduce the same genuine execution to verify the
        # stored receipt describes observed bytes, not a planned artifact.
        separate = self.root / "oracle"
        subprocess.run([str(ENGINE), "--project", str(self.root / PROJECT), "--headless", "1",
                        "--frames", "12", "--out", str(separate)], cwd=self.root,
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=20, check=True)
        actual = (separate / "telemetry.json").read_bytes()
        self.assertEqual(final["artifacts"], [{"name": "telemetry.json", "bytes": len(actual),
                                               "sha256": hashlib.sha256(actual).hexdigest()}])

    def test_cancel_requested_after_native_output_prevents_receipt_publication(self):
        finish = runner.finish

        def inject(workspace, journal, session, result, started):
            self.assertEqual(result["kind"], "finished")
            self.assertEqual(result["frames"], 12)
            self.assertEqual(result["artifacts"][0]["name"], "telemetry.json")
            store.append(workspace, journal, session, {"kind": "cancel_requested"},
                         allowed_states={"running"})
            return finish(workspace, journal, session, result, started)

        with patch.object(runner, "finish", side_effect=inject):
            result = self.invoke()
        self.assert_state(result, "cancelled")
        self.assertEqual([row["kind"] for row in result["events"]],
                         ["created", "started", "cancel_requested", "cancelled"])
        self.assertNotIn("artifacts", result["events"][-1])
        self.assertNotIn("frames", result["events"][-1])

    def test_failed_engine_run_does_not_claim_artifacts(self):
        invalid = self.root / "ronda/invalid.json"
        invalid.write_text('{"version": 1}', encoding="utf-8")
        result = self.invoke("ronda/invalid.json")
        self.assert_state(result, "failed")
        final = result["events"][-1]
        self.assertEqual(final["code"], "MR_MONITOR_NATIVE_EXIT")
        self.assertNotEqual(final["exit_code"], 0)
        self.assertNotIn("artifacts", final)

    def test_invalid_host_request_keeps_session_ready(self):
        with self.assertRaises(Fault):
            self.invoke("../outside.json")
        with self.assertRaises(Fault):
            self.invoke(frames=3601)
        record = store.read(self.work, JOURNAL, SESSION)
        self.assertEqual(store.state(record), "ready")
        self.assertEqual(record["events"], [{"kind":"created"}])


if __name__ == "__main__":
    options = argparse.ArgumentParser(add_help=False)
    options.add_argument("engine", nargs="?")
    args, rest = options.parse_known_args()
    if args.engine is not None:
        ENGINE = Path(args.engine).resolve()
    unittest.main(argv=[sys.argv[0], *rest])
