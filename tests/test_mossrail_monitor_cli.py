#!/usr/bin/env python3
"""Run the local monitoring CLI across real sessions and native workloads."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "build/engine"
DEMO = ROOT / "demos/portable/ronda-neon"
JOURNAL = "monitor-log"
SCHEMA = "mossrail.monitor-status/v1"
CATEGORIES = ("files", "entities", "components", "imports", "tests", "errors", "proposals", "applied",
              "diffs", "approvals", "snapshots", "conflicts", "logs")


class Monitoring(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="mossrail-monitor-cli-")
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name)
        shutil.copytree(DEMO, self.project/"demo")
        self.argv = [str(ROOT/"mossrail"), "--workspace", str(self.project),
                     "--engine", str(ENGINE), "monitor"]

    def command(self, action, *options, journal=JOURNAL):
        return [*self.argv, action, "--journal", journal, *options]

    def cli(self, action, *options, journal=JOURNAL, rc=0):
        p = subprocess.run(self.command(action, *options, journal=journal), cwd=ROOT,
                           capture_output=True, text=True, timeout=25)
        self.assertEqual(p.returncode, rc, (p.stdout, p.stderr))
        if not rc:
            self.assertEqual(p.stderr, "")
        return p

    def view(self, action, *options, **kwargs):
        p = self.cli(action, *options, **kwargs)
        data = json.loads(p.stdout)
        self.assertEqual(data["schema"], SCHEMA)
        return data["sessions"]

    def create(self, session, agent="agent1"):
        rows = self.view("create", "--session", session, "--agent", agent)
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["session"], rows[0]["agent"], rows[0]["state"]), (session, agent, "ready"))
        return rows[0]

    def status(self, session):
        rows = self.view("status", "--session", session)
        self.assertEqual([s["session"] for s in rows], [session])
        return rows[0]

    def deny(self, action, *options, code=None, journal=JOURNAL):
        p = subprocess.run(self.command(action, *options, journal=journal), cwd=ROOT,
                           capture_output=True, text=True, timeout=20)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(p.stdout, "")
        diag = json.loads(p.stderr)["diagnostics"][0]
        if code:
            self.assertEqual(diag["code"], code, diag)
        return diag

    def observation(self, data, name="observation.json"):
        (self.project/name).write_text(json.dumps(data), encoding="utf-8")
        return name

    def test_shared_views_and_manual_lifecycle_cannot_be_forged(self):
        self.create("editor", "agent1")
        self.create("review", "agent2")
        selected = []
        for category in CATEGORIES:
            data = {"kind": category, "operation": "fixture.review", "subject": "rooms/demo.json",
                    "status": "observed", "detail": "local evidence "+category}
            selected.append(data)
            self.view("mark", "--session", "editor", "--observation", self.observation(data))
        manual = {**selected[0], "kind": "finished"}
        self.deny("mark", "--session", "editor", "--observation", self.observation(manual),
                  code="MR_MONITOR_SCHEMA")
        self.assertEqual(self.status("editor")["state"], "ready")
        sessions = self.view("status", "--format", "json")
        self.assertEqual([s["session"] for s in sessions], ["editor", "review"])
        self.assertEqual([s["agent"] for s in sessions], ["agent1", "agent2"])
        isolated = self.status("editor")
        self.assertEqual(isolated, sessions[0])
        self.assertEqual(isolated["events"], [{"kind": "created"}, *selected])
        self.assertEqual(len(sessions[1]["events"]), 1)
        text = self.cli("status", "--format", "text").stdout
        for word in ("editor", "review", "agent1", "agent2", "ready"):
            self.assertIn(word, text)

    def test_journal_links_and_observation_links_are_denied(self):
        self.create("editor")
        record = self.status("editor")
        (self.project/"linked-journal").symlink_to(self.project/JOURNAL, target_is_directory=True)
        self.deny("status", journal="linked-journal", code="MR_MONITOR_PATH")
        self.deny("status", journal="../monitor-log", code="MR_MONITOR_PATH")
        ordinary = self.observation({"kind": "tests", "operation": "check", "subject": "fixture",
                                     "status": "pass", "detail": ""})
        (self.project/"linked.json").symlink_to(self.project/ordinary)
        self.deny("mark", "--session", "editor", "--observation", "linked.json")
        self.assertEqual(self.status("editor"), record)

    def test_native_finished_report_and_replay_denial(self):
        self.create("normal")
        rows = self.view("run", "--session", "normal", "--project", "demo/project.json", "--frames", "24")
        row, = rows
        self.assertEqual(row, self.status("normal"))
        self.assertEqual(row["agent"], "agent1")
        self.assertEqual(row["state"], "finished")
        status_events = row["events"]
        self.assertEqual([event["kind"] for event in status_events], ["created", "started", "finished"])
        self.assertEqual(status_events[1]["operation"], "native-headless")
        self.assertEqual(status_events[1]["frames_requested"], 24)
        self.assertEqual(status_events[2]["frames"], 24)
        entries = status_events[2]["artifacts"]
        artifact = {entry["name"]:entry for entry in entries}["telemetry.json"]
        self.assertRegex(artifact["sha256"], r"^[a-f0-9]{64}$")
        demo = self.project/"demo/project.json"
        self.assertEqual(status_events[1]["project_sha256"], hashlib.sha256(demo.read_bytes()).hexdigest())
        oracle = self.project/"direct-engine"
        subprocess.run([str(ENGINE), "--project", str(demo), "--headless", "1", "--frames", "24", "--out", str(oracle)],
                       capture_output=True, check=True, timeout=15)
        native = (oracle/"telemetry.json").read_bytes()
        self.assertEqual(artifact, {"name": "telemetry.json", "bytes": len(native),
                                    "sha256": hashlib.sha256(native).hexdigest()})
        self.deny("run", "--session", "normal", "--project", "demo/project.json", "--frames", "24",
                  code="MR_MONITOR_STATE")
        self.assertEqual(self.status("normal"), row)

    def test_cancel_running_native_workload(self):
        self.create("stop")
        project_path = self.project/"demo/project.json"
        project = json.loads(project_path.read_bytes())
        project["map"] = ["2"*24] + ["2"+"0"*22+"2"]*13 + ["2"*24]
        actor = project["actors"][0]
        project["actors"] = [
            {**actor, "id": f"keeper-{i}", "at": [24+i%16*16, 32+i//16*16]}
            for i in range(64)
        ]
        project_path.write_text(json.dumps(project), encoding="utf-8")
        command = self.command("run", "--session", "stop", "--project", "demo/project.json", "--frames", "3600")
        with subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as p:
            deadline = time.monotonic() + 10
            try:
                while True:
                    current = self.status("stop")["state"]
                    if current != "ready" or time.monotonic() > deadline:
                        break
                    time.sleep(0.005)
                self.assertEqual(current, "running", "Expected a running real native session before cancellation.")
                submitted = self.view("cancel", "--session", "stop")
                self.assertIn(submitted[0]["state"], ("cancelling", "cancelled"))
                out, err = p.communicate(timeout=15)
            finally:
                if p.poll() is None:
                    # Test harness cleanup only; pass/fail is decided via the actual CLI command.
                    p.terminate()
                    p.communicate(timeout=5)
        self.assertEqual(p.returncode, 3, (out, err))
        partial, = json.loads(out)["sessions"]
        self.assertEqual(partial["state"], "cancelled")
        last = self.status("stop")
        self.assertEqual(last, partial)
        self.assertEqual([event["kind"] for event in last["events"]],
                         ["created", "started", "cancel_requested", "cancelled"])
        self.assertNotIn("artifacts", last["events"][-1])


if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-") and Path(sys.argv[1]).is_file():
        ENGINE = Path(sys.argv.pop(1)).resolve()
    unittest.main()
