#!/usr/bin/env python3
"""Observe real local scene revision changes, and enforce watch bounds."""
import hashlib
import json
import os
from pathlib import Path
from selectors import DefaultSelector, EVENT_READ
import subprocess
import sys
import tempfile
from threading import Event, Thread
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_agent_events import watch
from mossrail_document import Fault


A, B, C = "a" * 64, "b" * 64, "c" * 64


def receipt(p, revision):
    return {"schema": 1, "path": p["path"], "after_revision": p["after_revision"],
            "revision": revision, "changed": p["after_revision"] != revision}


class LocalWire:
    """Minimal test transport around the real native CLI JSON-RPC loop."""

    def __init__(self, root):
        self.process = subprocess.Popen([ROOT / "mossrail", "--workspace", root, "rpc"],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.request = 0
        self.watching = Event()

    def call(self, method, params, *, timeout):
        self.request += 1
        if method == "scene.watch":
            self.watching.set()
        self.process.stdin.write((json.dumps({"jsonrpc": "2.0", "id": self.request,
            "method": method, "params": params}) + "\n").encode())
        self.process.stdin.flush()
        with DefaultSelector() as available:
            available.register(self.process.stdout, EVENT_READ)
            if not available.select(timeout):
                raise TimeoutError("Local test RPC did not respond.")
        response = json.loads(self.process.stdout.readline())
        assert "result" in response, response
        return response["result"]

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=4)
        finally:
            if self.process.poll() is None:
                self.process.kill()
                self.process.wait(timeout=4)
            self.process.stdout.close()
            self.process.stderr.close()


class WatchTest(unittest.TestCase):
    def test_actual_cli_atomic_replacement_observed_exactly_once(self):
        with tempfile.TemporaryDirectory(prefix="mossrail-watch-") as folder:
            root = Path(folder)
            source = root / "scene.json"
            earlier = b'{"version":1,"nodes":[]}'
            later = b'{"version":1,"nodes":[{"id":"root"}]}'
            source.write_bytes(earlier)
            client = LocalWire(root)
            self.addCleanup(client.close)
            client.call("mossrail.capabilities", {}, timeout=4)

            def update():
                if client.watching.wait(2):
                    temp = root / "replacement.json"
                    temp.write_bytes(later)
                    os.replace(temp, source)

            worker = Thread(target=update)
            worker.start()
            seen = list(watch(client, source.name, hashlib.sha256(earlier).hexdigest(), max_events=1, timeout=1))
            worker.join(timeout=4)
            self.assertEqual(len(seen), 1)
            self.assertEqual(seen[0]["revision"], hashlib.sha256(later).hexdigest())
            self.assertEqual(list(watch(client, source.name, seen[0]["revision"], poll_ms=10, timeout=.12)), [])

    def test_initial_change_then_resume_revision_contract_and_bounds(self):
        rows = iter((B, C))

        class Client:
            def __init__(self):
                self.prior = []

            def call(self, method, params, *, timeout):
                assert method == "scene.watch"
                assert params["timeout_ms"] / 1000 < timeout <= 2
                self.prior.append(params["after_revision"])
                return receipt(params, next(rows))

        client = Client()
        results = list(watch(client, "scene.json", A, max_events=2))
        self.assertEqual([r["revision"] for r in results], [B, C])
        self.assertEqual(client.prior, [A, B])

    def test_cancel_while_inflight_and_pre_cancel_produce_no_event(self):
        token = Event()

        class Client:
            def __init__(self):
                self.count = 0

            def call(self, method, params, *, timeout):
                self.count += 1
                token.set()
                return receipt(params, B)

        client = Client()
        self.assertEqual(list(watch(client, "scene.json", A, cancel=token)), [])
        self.assertEqual(list(watch(client, "scene.json", A, cancel=token)), [])
        self.assertEqual(client.count, 1)

    def test_invalid_observation_cannot_masquerade_as_a_change(self):
        class Client:
            def call(self, method, params, *, timeout):
                return {**receipt(params, A), "changed": True}

        with self.assertRaises(Fault) as denied:
            list(watch(Client(), "scene.json", A))
        self.assertEqual(denied.exception.data["code"], "MR_SDK_EVENTS")
        with self.assertRaises(Fault):
            list(watch(Client(), "../scene.json", A))
        with self.assertRaises(Fault):
            list(watch(Client(), "scene.json", A, poll_ms=0))


if __name__ == "__main__":
    unittest.main()
