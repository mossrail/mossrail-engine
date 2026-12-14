"""Prove managed destructive edits use exact approvals at the real commit boundary."""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_access_policy import seal_approval
from mossrail_approval_inbox import receipt_filename


class ManagedApprovals(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.work = self.base / "project"
        (self.work / "rooms").mkdir(parents=True)
        self.scene = self.work / "rooms" / "start.json"
        self.scene.write_bytes(b'{"version":1,"nodes":[{"id":"A"},{"id":"B"}]}')
        self.policy = self.base / "policy.json"
        self.policy.write_text(json.dumps({"schema":"mossrail.access-policy/v1","rules":[
            {"project":"world","actor":"editor","tools":["scene.apply","scene.revert","scene.history"],
             "directories":["rooms"],"operations":["remove","revert","rename"]}]}))
        self.home = self.base / "inbox"
        self.home.mkdir(mode=0o700)
        for name in ("receipts", "used"):
            (self.home / name).mkdir(mode=0o700)
        self.key_path = self.base / "secret"
        self.key = secrets.token_bytes(32)
        self.key_path.write_bytes(self.key)
        self.key_path.chmod(0o600)
        self.args = {"path":"rooms/start.json", "expected_revision":self.revision(),
                     "operations":[{"op":"remove","id":"B"}]}
        self.cli = [str(ROOT / "mossrail"), "--workspace", str(self.work), "--access-policy",
                    str(self.policy), "--project-id", "world", "--session-actor", "editor",
                    "--approval-inbox", str(self.home), "--approval-key", str(self.key_path), "rpc", "--allow-write"]

    def revision(self):
        return hashlib.sha256(self.scene.read_bytes()).hexdigest()

    def install(self, args, method="scene.apply", nonce=None):
        normalized={**args,"actor":"editor"}
        r=seal_approval(self.key,project="world",actor="editor",method=method,
                        params=normalized,expires_at=int(time.time())+90,nonce=nonce)
        dest=self.home/"receipts"/receipt_filename("world","editor",method,normalized)
        dest.write_text(json.dumps(r))
        dest.chmod(0o600)
        return r["nonce"]

    def call(self, args, method="scene.apply"):
        request={"jsonrpc":"2.0","id":1,"method":method,"params":args}
        p=subprocess.run(self.cli,input=json.dumps(request)+"\n",capture_output=True,text=True,timeout=20)
        self.assertEqual(p.returncode,0,p.stderr)
        return json.loads(p.stdout)

    def verdict(self, response):
        return response.get("error",{}).get("data",{}).get("code")

    def test_exact_apply_and_rollback_always_need_separate_authorization(self):
        self.assertEqual(self.verdict(self.call(self.args)),"MR_POLICY_APPROVAL")
        self.install(self.args)
        original=self.scene.read_bytes()
        done=self.call(self.args)["result"]
        self.assertEqual(done["actor"],"editor")
        self.assertEqual(len(list((self.home/"used").iterdir())),1)
        restore={"path":self.args["path"],"transaction":done["transaction"],"expected_revision":done["after"]}
        self.assertEqual(self.verdict(self.call(restore,"scene.revert")),"MR_POLICY_APPROVAL")
        self.install(restore,"scene.revert")
        result=self.call(restore,"scene.revert")["result"]
        self.assertEqual(result["reverts"],done["transaction"])
        self.assertEqual(self.scene.read_bytes(),original)
        self.assertEqual(self.verdict(self.call(self.args)),"MR_POLICY_APPROVAL_REPLAY")
        self.assertEqual(self.scene.read_bytes(),original)

    def test_bad_scope_and_stale_revision_do_not_spend(self):
        self.install(self.args)
        other={**self.args,"operations":[{"op":"remove","id":"A"}]}
        self.assertEqual(self.verdict(self.call(other)),"MR_POLICY_APPROVAL")
        self.assertEqual(self.verdict(self.call({**self.args,"actor":"other"})),"MR_POLICY_ACTOR")
        raw=self.scene.read_bytes()
        self.scene.write_bytes(raw+b" ")
        self.assertIn("error",self.call(self.args))
        self.assertFalse(list((self.home/"used").iterdir()))
        self.scene.write_bytes(raw)
        self.assertIn("result",self.call(self.args))

    def test_concurrent_sessions_publish_only_one_receipt(self):
        self.install(self.args)
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
            responses=list(executor.map(lambda _:self.call(self.args),range(4)))
        self.assertEqual(sum("result" in r for r in responses),1,responses)
        self.assertEqual(len(list((self.home/"used").iterdir())),1)
        history=self.call({"path":self.args["path"]},"scene.history")["result"]
        self.assertEqual(history["total"],1)

    def test_real_mcp_transport_obeys_the_same_receipt(self):
        self.install(self.args)
        cmds=[
            {"jsonrpc":"2.0","id":1,"method":"initialize","params":{
                "protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"test","version":"1"}}},
            {"jsonrpc":"2.0","method":"notifications/initialized"},
            {"jsonrpc":"2.0","id":2,"method":"tools/list"},
            {"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"scene_apply","arguments":self.args}},
        ]
        args=self.cli[:]
        args[args.index("rpc")]="mcp"
        p=subprocess.run(args,input="".join(json.dumps(c)+"\n" for c in cmds),
                         capture_output=True,text=True,timeout=20)
        self.assertEqual(p.returncode,0,p.stderr)
        init, discovery, call=[json.loads(row)["result"] for row in p.stdout.splitlines()]
        self.assertEqual(init["protocolVersion"],"2025-11-25")
        tools={r["name"]:r["inputSchema"] for r in discovery["tools"]}
        self.assertEqual(set(tools),{"scene_apply","scene_revert","scene_history"})
        self.assertNotIn("_before_commit",tools["scene_apply"]["properties"])
        self.assertFalse(call["isError"])
        self.assertEqual(call["structuredContent"]["actor"],"editor")
        self.assertEqual(len(list((self.home/"used").iterdir())),1)

    def test_publicly_readable_key_denies(self):
        self.install(self.args)
        self.key_path.chmod(0o644)
        self.assertEqual(self.verdict(self.call(self.args)),"MR_POLICY_APPROVAL")
        self.assertEqual(self.revision(),self.args["expected_revision"])


if __name__=="__main__":
    unittest.main()
