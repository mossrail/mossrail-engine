#!/usr/bin/env python3
"""Exercise editor handoff through the local CLI and its real managed journal."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_access_policy import seal_approval
from mossrail_approval_inbox import receipt_filename
from mossrail_document import RPC_LIMIT

REQUEST = "mossrail.editor-edit/v1"
RESULT = "mossrail.editor-edit-result/v1"
ENGINE = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else ROOT / "build/engine"


class Handoff(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.host = Path(temp.name)
        self.project = self.host / "project"
        (self.project / "rooms").mkdir(parents=True)
        self.scene = self.project / "rooms" / "cena.json"
        self.scene.write_bytes(b'{"version":1,"nodes":[{"id":"A"},{"id":"B"}]}')
        self.path = "rooms/cena.json"
        self.policy = self.host / "policy.json"
        self.policy.write_text(json.dumps({"schema":"mossrail.access-policy/v1","rules":[
            {"project":"demo","actor":"alice","tools":["scene.apply","scene.history"],
             "directories":["rooms"],"operations":["remove","set_local"]},
            {"project":"demo","actor":"bob","tools":["scene.apply","scene.history"],
             "directories":["rooms"],"operations":["set_local"]},
        ]}))
        self.request = self.host / "editor.json"
        raw = self.scene.read_bytes()
        self.before = hashlib.sha256(raw).hexdigest()
        self.content = {
            "schema": REQUEST, "path": self.path, "expected_revision": self.before,
            "operations": [{"op": "set_local", "id": "A", "local": {"position": [3, 5]}}],
        }
        self.request.write_text(json.dumps(self.content))
        self.cli = [
            sys.executable, str(ROOT / "tools/mossrail_collab_handoff.py"), "--engine", str(ENGINE),
            "--workspace", str(self.project), "--access-policy", str(self.policy),
            "--project-id", "demo",
        ]

    def call(self, actor="alice", mode=None, *, opt=(), request=None):
        process = subprocess.run([*self.cli, "--session-actor", actor, *opt,
                                  *([mode] if mode else []), str(request or self.request)],
                                 capture_output=True, text=True, timeout=20)
        self.assertEqual(process.stderr, "")
        self.assertEqual(len(process.stdout.splitlines()), 1)
        reply = json.loads(process.stdout)
        self.assertEqual(reply["schema"], RESULT)
        self.assertEqual(process.returncode, (0 if reply["ok"] else 2))
        self.assertEqual(set(reply), {"ok", "schema", "result" if reply["ok"] else "diagnostic"})
        return reply

    def history(self):
        request = {"jsonrpc":"2.0", "id":1, "method":"scene.history", "params":{"path":self.path}}
        command = [str(ROOT / "mossrail"), *self.cli[2:], "--session-actor", "alice", "rpc"]
        process = subprocess.run(command, input=json.dumps(request)+"\n", capture_output=True, text=True, timeout=20)
        self.assertEqual(process.returncode,0,process.stderr)
        return json.loads(process.stdout)["result"]

    def conflict(self, reply):
        self.assertFalse(reply["ok"])
        self.assertEqual(reply["diagnostic"]["code"], "MR_CONFLICT")

    def test_default_explicit_review_and_attributed_commits(self):
        self.assertEqual(self.call()["result"], self.call(mode="--dry-run")["result"])
        dry = self.call(actor="bob")["result"]
        self.assertTrue(dry["dry_run"])
        self.assertEqual(dry["before"], self.before)
        self.assertEqual(self.history()["total"], 0)
        self.assertFalse((self.project / ".mossrail").exists())
        self.assertEqual(hashlib.sha256(self.scene.read_bytes()).hexdigest(), self.before)

        committed = self.call(mode="--commit")["result"]
        self.assertEqual(committed["actor"], "alice")
        self.assertEqual(committed["after"], dry["after"])
        self.conflict(self.call("bob", "--commit"))
        self.conflict(self.call("bob"))

        self.content["expected_revision"] = committed["after"]
        self.content["operations"][0]["local"]["position"] = [8, 10]
        self.request.write_text(json.dumps(self.content))
        self.assertEqual(self.call("bob", "--commit")["result"]["actor"], "bob")
        history = self.history()
        self.assertEqual(history["total"], 2)
        self.assertEqual([entry["actor"] for entry in history["rows"]], ["bob","alice"])

    def test_commit_race_preserves_one_winner(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(self.call, "alice", "--commit")
            b = pool.submit(self.call, "bob", "--commit")
            results = {actor: future.result() for actor, future in (("alice", a), ("bob", b))}
        winners = [actor for actor in results if results[actor]["ok"]]
        self.assertEqual(len(winners), 1)
        loser = (set(results) - set(winners)).pop()
        self.assertIn(results[loser]["diagnostic"]["code"], {"MR_BUSY", "MR_CONFLICT"})
        self.conflict(self.call(loser, "--commit"))
        rows = self.history()["rows"]
        self.assertEqual([entry["actor"] for entry in rows], winners)

    def test_receipts_stay_host_only_and_are_spent_only_on_authorized_commit(self):
        self.content["operations"] = [{"op":"remove","id":"B"}]
        self.request.write_text(json.dumps(self.content))
        inbox = self.host/"inbox"
        for folder in (inbox, inbox/"receipts", inbox/"used"):
            folder.mkdir(mode=0o700)
        key = self.host/"secret"
        key.write_bytes(os.urandom(32))
        key.chmod(0o600)
        opts = ("--approval-inbox", str(inbox), "--approval-key", str(key))
        self.assertEqual(self.call(mode="--commit",opt=opts)["diagnostic"]["code"], "MR_POLICY_APPROVAL")

        params = {k:v for k,v in self.content.items() if k!="schema"}
        params["actor"] = "alice"
        receipt = seal_approval(key.read_bytes(),project="demo",actor="alice",method="scene.apply",
                                params=params,expires_at=int(time.time())+60)
        file = inbox/"receipts"/receipt_filename("demo","alice","scene.apply",params)
        file.write_text(json.dumps(receipt))
        file.chmod(0o600)
        self.assertTrue(self.call(opt=opts)["result"]["dry_run"])
        self.assertEqual(self.call("bob","--commit",opt=opts)["diagnostic"]["code"], "MR_POLICY_DENIED")
        self.assertEqual(list((inbox/"used").iterdir()), [])
        self.assertTrue(self.call(mode="--commit",opt=opts)["ok"])
        self.assertTrue((inbox/"used"/(receipt["nonce"]+".used")).is_file())
        self.assertEqual([row["id"] for row in json.loads(self.scene.read_bytes())["nodes"]], ["A"])
        self.assertEqual(self.history()["rows"][0]["actor"], "alice")

    def test_malformed_envelopes_flags_and_path_types_fail_closed(self):
        for k,v in (("actor","bob"), ("dry_run",False), ("receipt",{}), ("method","scene.revert"),
                    ("schema","unknown")):
            self.request.write_text(json.dumps({**self.content,k:v}))
            self.assertEqual(self.call(mode="--commit")["diagnostic"]["code"],"MR_EDITOR_REQUEST")
        self.request.write_text('{"schema":"x","schema":"y"}')
        self.assertEqual(self.call()["diagnostic"]["code"],"MR_JSON_DUPLICATE")
        self.request.write_text(json.dumps(self.content))
        self.assertEqual(self.call(mode="--comm")["diagnostic"]["code"],"MR_ARGUMENT")
        self.assertEqual(self.call(mode="--commit",opt=("--dry-run",))["diagnostic"]["code"],"MR_ARGUMENT")
        self.assertEqual(self.call(opt=("--engine-sha256","bad"))["diagnostic"]["code"],"MR_BOUND_PIN")
        self.assertEqual(self.call(mode="--commit",opt=("--engine-sha256","0"*64))["diagnostic"]["code"],"MR_BOUND_PIN")
        pin = hashlib.sha256(ENGINE.read_bytes()).hexdigest()
        self.assertTrue(self.call(opt=("--engine-sha256",pin))["result"]["dry_run"])
        for name in ("file-link", "dir-link", "hard-link", "fifo", "directory"):
            bad = self.host/name
            if name == "file-link":
                bad.symlink_to(self.request)
            elif name == "dir-link":
                bad.symlink_to(self.host, target_is_directory=True)
                bad = bad/self.request.name
            elif name == "hard-link":
                os.link(self.request,bad)
            elif name == "fifo":
                os.mkfifo(bad)
            else:
                bad.mkdir()
            self.assertEqual(self.call(request=bad)["diagnostic"]["code"],"MR_EDITOR_REQUEST")
        huge = self.host/"huge"
        huge.write_bytes(b" "*(RPC_LIMIT+1))
        self.assertEqual(self.call(request=huge)["diagnostic"]["code"],"MR_LIMIT")
        self.assertEqual(self.history()["total"],0)
        self.assertEqual(hashlib.sha256(self.scene.read_bytes()).hexdigest(),self.before)


if __name__ == "__main__":
    unittest.main()
