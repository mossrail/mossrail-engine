#!/usr/bin/env python3
"""Test the live collaboration host with real HTTP and disposable private lanes."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from http.client import HTTPConnection
import json
from pathlib import Path
import secrets
import selectors
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "build" / "engine"
ACTORS = ("alice", "bob", "reviewer")
SCENE = "rooms/demo.json"
ORIGINAL = b'{"version":1,"nodes":[{"id":"A"},{"id":"B"}]}'


class LiveHost(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix="mossrail-live-")
        self.addCleanup(directory.cleanup)
        host = Path(directory.name)
        self.workspace = host / "project"
        (self.workspace / "rooms").mkdir(parents=True)
        self.scene = self.workspace / SCENE
        self.scene.write_bytes(ORIGINAL)
        policy = host / "policy.json"
        policy.write_text(json.dumps({"schema": "mossrail.access-policy/v1", "rules": [
            {"project": "world", "actor": actor, "directories": ["rooms"],
             "tools": ["scene.query"] if actor == "reviewer" else ["scene.query", "scene.apply"],
             "operations": [] if actor == "reviewer" else ["set_local", "remove"]}
            for actor in ACTORS
        ]}))
        self.tokens = {actor: secrets.token_hex(32) for actor in ACTORS}
        lanes = host / "lanes.json"
        lanes.write_text(json.dumps({"schema": "mossrail.live-lanes/v1", "lanes": [
            {"actor": actor, "token_sha256": sha256(token.encode("ascii")).hexdigest()}
            for actor, token in self.tokens.items()
        ]}))
        lanes.chmod(0o600)
        argv = [sys.executable, "-B", str(ROOT / "tools/mossrail_collab_live.py"),
                "--workspace", str(self.workspace), "--policy", str(policy), "--project-id", "world",
                "--lanes", str(lanes), "--scene", SCENE, "--engine", str(ENGINE),
                "--pin", sha256(ENGINE.read_bytes()).hexdigest(), "--port", "0"]
        self.proc = subprocess.Popen(argv, cwd=ROOT, stdin=subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.stop)
        with selectors.DefaultSelector() as wait:
            wait.register(self.proc.stdout, selectors.EVENT_READ)
            self.assertTrue(wait.select(timeout=15), "Live host did not announce readiness.")
        row = self.proc.stdout.readline()
        if not row:
            self.fail(f"Live host exited before readiness: {self.proc.stderr.read()}")
        self.assert_private(row)
        self.url = urlsplit(json.loads(row)["url"])
        self.assertEqual((self.url.scheme, self.url.hostname), ("http", "127.0.0.1"))
        self.assertTrue(self.url.port)
        self.origin = f"http://{self.url.netloc}"

    def assert_private(self, text):
        for token in self.tokens.values():
            self.assertNotIn(token, text)
            self.assertNotIn(sha256(token.encode("ascii")).hexdigest(), text)

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
        try:
            out, err = self.proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            out, err = self.proc.communicate(timeout=5)
        self.assert_private(out + err)

    def http(self, method, path, *, actor=None, token=None, payload=None, overrides=None):
        headers = {}
        data = None
        if method == "POST":
            headers.update({"Content-Type": "application/json", "Origin": self.origin})
        if actor is not None or token is not None:
            headers["Authorization"] = "Bearer " + (token if token is not None else self.tokens[actor])
        if payload is not None:
            data = json.dumps(payload).encode()
        headers.update(overrides or {})
        conn = HTTPConnection(self.url.hostname, self.url.port, timeout=10)
        try:
            conn.request(method, path, body=data, headers=headers)
            reply = conn.getresponse()
            value = reply.read().decode("utf-8")
            self.assert_private(value + repr(reply.getheaders()))
            return reply.status, dict(reply.getheaders()), value
        finally:
            conn.close()

    def api(self, actor=None, payload=None, **kwargs):
        status, _, body = self.http("POST", "/api/scene", actor=actor, payload=payload, **kwargs)
        return status, json.loads(body)

    def inspect(self, actor):
        status, reply = self.api(actor, {"action": "inspect"})
        self.assertEqual(status, 200, reply)
        self.assertTrue(reply["ok"], reply)
        self.assertEqual(reply["result"]["actor"], actor)
        self.assertEqual(reply["result"]["path"], SCENE)
        self.assertEqual(reply["result"]["revision"], sha256(self.scene.read_bytes()).hexdigest())
        self.assertIn("nodes", reply["result"])
        return reply["result"]["revision"]

    @staticmethod
    def plan(revision, position):
        return {"action": "apply", "expected_revision": revision, "operations": [
            {"op": "set_local", "id": "A", "local": {"position": position}}
        ]}

    def deny(self, pair, expected_status=None, code=None):
        status, reply = pair
        self.assertGreaterEqual(status, 400, reply)
        self.assertLess(status, 500, reply)
        if expected_status is not None:
            self.assertEqual(status, expected_status, reply)
        self.assertFalse(reply["ok"], reply)
        if code is not None:
            self.assertEqual(reply["diagnostic"]["code"], code, reply)
        else:
            self.assertIsInstance(reply["diagnostic"]["code"], str)
        return reply

    def test_authorized_editors_race_on_same_revision(self):
        start = self.inspect("alice")
        self.assertEqual(start, self.inspect("bob"))
        barrier = Barrier(2, timeout=5)
        positions = {"alice": [2, 4], "bob": [6, 8]}

        def edit(actor):
            barrier.wait()
            return self.api(actor, self.plan(start, positions[actor]))

        with ThreadPoolExecutor(max_workers=2) as pool:
            submissions = {actor: pool.submit(edit, actor) for actor in positions}
            results = {actor: future.result() for actor, future in submissions.items()}
        wins = [actor for actor, (status, reply) in results.items() if status == 200 and reply["ok"]]
        self.assertEqual(len(wins), 1, results)
        winning_actor = wins[0]
        losing_actor, = (set(positions) - {winning_actor})
        first = results[winning_actor][1]["result"]
        self.assertEqual(first["actor"], winning_actor)
        self.assertEqual(first["before"], start)
        conflict = self.deny(results[losing_actor], 409)
        self.assertIn(conflict["diagnostic"]["code"], {"MR_BUSY", "MR_CONFLICT"})
        after = self.scene.read_bytes()
        self.assertEqual(first["after"], sha256(after).hexdigest())
        self.assertEqual(json.loads(after)["nodes"][0]["local"]["position"], positions[winning_actor])
        self.deny(self.api(losing_actor, self.plan(start, positions[losing_actor])), 409, "MR_CONFLICT")
        self.assertEqual(self.scene.read_bytes(), after)
        retry = self.api(losing_actor, self.plan(self.inspect(losing_actor), positions[losing_actor]))
        self.assertEqual(retry[0], 200, retry)
        self.assertEqual(retry[1]["result"]["actor"], losing_actor)
        self.assertEqual(json.loads(self.scene.read_bytes())["nodes"][0]["local"]["position"],
                         positions[losing_actor])

    def test_readonly_and_exact_wire_commands(self):
        current = self.inspect("reviewer")
        self.deny(self.api("reviewer", self.plan(current, [3, 4])), 403, "MR_POLICY_DENIED")
        for field, value in (("actor", "bob"), ("path", SCENE)):
            self.deny(self.api("alice", {"action": "inspect", field: value}), 400, "MR_LIVE_REQUEST")
            self.deny(self.api("alice", {**self.plan(current, [3, 4]), field: value}), 400, "MR_LIVE_REQUEST")
        # The policy grants remove to alice; the narrower live API does not.
        self.deny(self.api("alice", {"action": "apply", "expected_revision": current,
                                    "operations": [{"op": "remove", "id": "B"}]}), 400, "MR_LIVE_REQUEST")
        self.assertEqual(self.scene.read_bytes(), ORIGINAL)
        self.assertFalse((self.workspace / ".mossrail").exists())

    def test_methods_and_trusted_host_origins(self):
        status, headers, page = self.http("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers["Content-Type"])
        self.assertTrue("<title>Mossrail" in page, "Expected the trusted Mossrail editor shell.")
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertIn("connect-src 'self'", headers["Content-Security-Policy"])
        for method, path, expected in (("GET", "/api/scene", 405), ("GET", "/rooms/demo.json", 404),
                                       ("OPTIONS", "/api/scene", 405), ("POST", "/", 405)):
            result = self.http(method, path, actor="alice")
            self.assertEqual(result[0], expected, result)
        for header, expected, code in (
            ({"Origin": f"http://localhost:{self.url.port}"}, 403, "MR_LIVE_ORIGIN"),
            ({"Host": f"localhost:{self.url.port}"}, 403, "MR_LIVE_HOST"),
            ({"Content-Type": "text/plain"}, 415, "MR_LIVE_MEDIA"),
        ):
            self.deny(self.api("alice", {"action": "inspect"}, overrides=header), expected, code)
        self.deny(self.api(payload={"action": "inspect"}), 401, "MR_LIVE_AUTH")
        self.deny(self.api(payload={"action": "inspect"}, token=secrets.token_hex(32)), 401, "MR_LIVE_AUTH")
        self.deny(self.api("alice", {"action": "inspect"}, overrides={"Content-Length": "131073"}), 413, "MR_LIVE_SIZE")
        self.assertEqual(self.scene.read_bytes(), ORIGINAL)


if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-") and Path(sys.argv[1]).is_file():
        ENGINE = Path(sys.argv.pop(1)).resolve()
    unittest.main()
