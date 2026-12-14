"""Real operator review/issue -> managed scene commit, on disposable projects."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "build/engine"
ORIGINAL = b'{"version":1,"nodes":[{"id":"A"},{"id":"B"}]}'


class OperatorIntegration(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="mossrail-operator-")
        self.addCleanup(temp.cleanup)
        self.host = Path(temp.name)
        self.work = self.host / "project"
        (self.work / "rooms").mkdir(parents=True)
        self.path = "rooms/fixture.json"
        self.scene = self.work / self.path
        self.scene.write_bytes(ORIGINAL)
        self.policy = self.host / "policy.json"
        self.policy.write_text(json.dumps({"schema": "mossrail.access-policy/v1", "rules": [
            {"project": "world", "actor": "editor",
             "tools": ["scene.apply", "scene.revert", "scene.history"],
             "directories": ["rooms"], "operations": ["remove", "revert", "rename", "set_local"]}
        ]}))
        self.inbox = self.host / "inbox"
        self.inbox.mkdir(mode=0o700)
        self.receipts = self.inbox / "receipts"
        self.used = self.inbox / "used"
        for directory in (self.receipts, self.used):
            directory.mkdir(mode=0o700)
        self.key = self.host / "key"
        self.secret = b"mossrail-only-test-key-not-for-production"
        self.key.write_bytes(self.secret)
        self.key.chmod(0o600)
        self.request = self.host / "request.json"
        self.params = {"path": self.path, "expected_revision": hashlib.sha256(ORIGINAL).hexdigest(),
                       "operations": [{"op": "remove", "id": "B"}]}
        self.cli = [str(ROOT / "mossrail"), "--workspace", str(self.work), "--engine", str(ENGINE)]

    def json_call(self, args, *, data=None):
        p = subprocess.run(self.cli + args, input=data, capture_output=True,
                           timeout=20, text=True, cwd=ROOT)
        self.assert_private(p.stdout + p.stderr)
        if p.returncode:
            self.assertEqual(p.stdout, "")
            self.assertEqual(len(p.stderr.splitlines()), 1, (p.returncode, p.stderr))
            return p.returncode, json.loads(p.stderr)
        self.assertEqual(p.stderr, "")
        self.assertEqual(len(p.stdout.splitlines()), 1, p.stdout)
        return p.returncode, json.loads(p.stdout)

    def assert_private(self, streams):
        self.assertNotIn(self.secret.decode(), streams)
        self.assertNotIn(self.secret.hex(), streams)
        for receipt in self.receipts.iterdir():
            disk = json.loads(receipt.read_bytes())
            for field in ("hmac_sha256", "nonce"):
                self.assertNotIn(disk[field], streams)

    def operator(self, params, *, method="scene.apply", code=None, ttl=120, path=None, pin=None):
        location = path or self.request
        if params is not None:
            location.write_text(json.dumps(params))
        args = ["collab", "approval", "--policy", str(self.policy), "--project-id", "world",
                "--actor", "editor", "--method", method, "--request", str(location), "--ttl", str(ttl)]
        if pin is not None:
            args += ["--pin", pin]
        if code is not None:
            args += ["--approve-review", code, "--inbox", str(self.inbox), "--key", str(self.key)]
        status, reply = self.json_call(args)
        if reply["ok"]:
            self.assertEqual(reply["schema"], "mossrail.approval-operator/v1")
            self.assertEqual(status, 0)
        else:
            self.assertIn(status, (2, 3, 4))
            self.assertEqual(len(reply["diagnostics"]), 1)
        return reply

    def review(self, params, *, method="scene.apply"):
        reply = self.operator(params, method=method)
        self.assertTrue(reply["ok"], reply)
        self.assertFalse(reply["issued"])
        self.assertRegex(reply["review_sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(reply["review"]["before"], params["expected_revision"])
        self.assertEqual(reply["review"]["actor"], "editor")
        return reply

    def issue(self, params, review, *, method="scene.apply", path=None):
        reply = self.operator(params, method=method, code=review["review_sha256"], path=path)
        self.assertTrue(reply["ok"], reply)
        self.assertTrue(reply["issued"])
        self.assertEqual(reply["review_sha256"], review["review_sha256"])
        self.assertEqual(reply["review"], review["review"])
        self.assertIsInstance(reply["expires_at"], int)
        return reply

    def managed(self, params, *, method="scene.apply", mcp=False):
        args = ["--access-policy", str(self.policy), "--project-id", "world", "--session-actor",
                "editor", "--approval-inbox", str(self.inbox), "--approval-key", str(self.key)]
        if not mcp:
            request = {"id": 1, "jsonrpc": "2.0", "method": method, "params": params}
            status, reply = self.json_call(args + ["rpc", "--allow-write"], data=json.dumps(request)+"\n")
            self.assertEqual(status, 0, reply)
            return reply
        requests = [
            {"id": 1, "method": "initialize", "params": {
                "protocolVersion": "2025-11-25", "capabilities": {},
                "clientInfo": {"name": "operator-fixture", "version": "1"}}},
            {"method": "notifications/initialized"},
            {"id": 2, "method": "tools/call",
             "params": {"name": method.replace(".", "_"), "arguments": params}},
        ]
        p = subprocess.run(self.cli + args + ["mcp", "--allow-write"], capture_output=True,
                           text=True, timeout=20, cwd=ROOT,
                           input="".join(json.dumps({"jsonrpc": "2.0", **r})+"\n" for r in requests))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assert_private(p.stdout + p.stderr)
        self.assertTrue("result" in json.loads(p.stdout.splitlines()[0]), p.stdout)
        result = json.loads(p.stdout.splitlines()[1])["result"]
        self.assertFalse(result["isError"], result)
        return result["structuredContent"]

    def no_install(self):
        self.assertEqual(list(self.receipts.iterdir()), [])
        self.assertEqual(list(self.used.iterdir()), [])

    def diagnostic(self, reply, expected):
        self.assertFalse(reply["ok"], reply)
        self.assertEqual(reply["diagnostics"][0]["code"], expected, reply)

    def test_remove_review_and_rpc_consume(self):
        preview = self.review(self.params)
        self.assertEqual(preview, self.review(self.params))
        self.assertEqual(self.scene.read_bytes(), ORIGINAL)
        self.assertFalse((self.work / ".mossrail").exists())
        self.no_install()
        self.assertEqual(self.managed(self.params)["error"]["data"]["code"], "MR_POLICY_APPROVAL")
        self.issue(self.params, preview)
        self.assertEqual(self.scene.read_bytes(), ORIGINAL)
        self.assertFalse((self.work / ".mossrail").exists())
        files = list(self.receipts.iterdir())
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].stat().st_mode & 0o777, 0o600)
        self.assertEqual(len(list(self.used.iterdir())), 0)
        done = self.managed(self.params)["result"]
        self.assertEqual(done["after"], preview["review"]["after"])
        self.assertEqual([n["id"] for n in json.loads(self.scene.read_bytes())["nodes"]], ["A"])
        self.assertIn("error", self.managed(self.params))
        self.assertEqual(len(list(self.used.iterdir())), 1)

    def test_renamed_request_file_and_rename_operation_mcp(self):
        request = {**self.params, "operations": [{"op": "rename", "id": "B", "new_id": "C"}]}
        preview = self.review(request)
        relocated = self.host / "renamed.json"
        self.request.rename(relocated)
        missing = self.operator(None, code=preview["review_sha256"])
        self.diagnostic(missing, "MR_EDITOR_REQUEST")
        self.no_install()
        self.issue(None, preview, path=relocated)
        done = self.managed(request, mcp=True)
        self.assertEqual(done["after"], preview["review"]["after"])
        self.assertEqual([n["id"] for n in json.loads(self.scene.read_bytes())["nodes"]], ["A", "C"])
        self.assertEqual(len(list(self.used.iterdir())), 1)

    def test_wrong_code_plan_change_and_stale_base(self):
        preview = self.review(self.params)
        self.diagnostic(self.operator(self.params, code="0"*64), "MR_APPROVAL_OPERATOR_REVIEW")
        different = {**self.params, "operations": [{"op": "remove", "id": "A"}]}
        self.diagnostic(self.operator(different, code=preview["review_sha256"]), "MR_APPROVAL_OPERATOR_REVIEW")
        self.diagnostic(self.operator(self.params, code=preview["review_sha256"], ttl=121),
                        "MR_APPROVAL_OPERATOR_REVIEW")
        self.no_install()
        self.scene.write_bytes(ORIGINAL+b" ")
        stale = self.operator(self.params, code=preview["review_sha256"])
        self.diagnostic(stale, "MR_CONFLICT")
        self.assertEqual(self.scene.read_bytes(), ORIGINAL+b" ")
        self.no_install()

    def test_ordinary_edit_not_issued(self):
        ordinary = {**self.params, "operations": [
            {"op": "set_local", "id": "A", "local": {"position": [3, 5]}}]}
        self.diagnostic(self.operator(ordinary), "MR_APPROVAL_OPERATOR_INTENT")
        self.no_install()
        self.assertEqual(self.scene.read_bytes(), ORIGINAL)

    def test_separate_revert_and_replay(self):
        self.issue(self.params, self.review(self.params))
        commit = self.managed(self.params)["result"]
        restore = {"path": self.path, "expected_revision": commit["after"],
                   "transaction": commit["transaction"]}
        self.assertEqual(self.managed(restore, method="scene.revert")["error"]["data"]["code"],
                         "MR_POLICY_APPROVAL")
        preview = self.review(restore, method="scene.revert")
        changed = self.scene.read_bytes()
        self.issue(restore, preview, method="scene.revert")
        self.assertEqual(self.scene.read_bytes(), changed)
        result = self.managed(restore, method="scene.revert")["result"]
        self.assertEqual(result["reverts"], commit["transaction"])
        self.assertEqual(self.scene.read_bytes(), ORIGINAL)
        self.assertEqual(self.managed(self.params)["error"]["data"]["code"], "MR_POLICY_APPROVAL_REPLAY")
        self.assertEqual(len(list(self.used.iterdir())), 2)


if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-") and Path(sys.argv[1]).is_file():
        ENGINE = Path(sys.argv.pop(1)).resolve()
    unittest.main()
