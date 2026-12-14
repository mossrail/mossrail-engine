#!/usr/bin/env python3
"""Offline Linux integration: external host slot contention is retryable in RPC."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else ROOT / "build/engine"
HOLDER = """
import fcntl, sys
with open(sys.argv[1], 'rb') as slot:
    fcntl.flock(slot, fcntl.LOCK_EX | fcntl.LOCK_NB)
    print('held', flush=True)
    sys.stdin.read()
"""


def receive(process):
    if not select.select([process.stdout], [], [], 15)[0]:
        raise AssertionError("timed out waiting for child output")
    line = process.stdout.readline()
    if not line:
        raise AssertionError(process.stderr.read())
    return line


@contextmanager
def process(args):
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True) as child:
        try:
            yield child
        finally:
            child.stdin.close()
            try:
                child.wait(timeout=15)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
                raise


@contextmanager
def held(path):
    with process([sys.executable, "-c", HOLDER, str(path)]) as child:
        assert receive(child) == "held\n"
        yield
    assert child.returncode == 0, child.returncode


@unittest.skipUnless(sys.platform == "linux", "native isolation requires Linux")
class NativeSlotsCLI(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="mossrail-native-slots-")))
        self.project = home / "project"
        self.project.mkdir()
        self.room = self.project / "room.json"
        self.body = json.dumps({"version":1, "nodes":[{"id":"A", "collider2d":{
            "box":[0,0,2,2], "layer":1, "mask":1}}]}).encode()
        self.room.write_bytes(self.body)
        policy = home / "policy.json"
        policy.write_text(json.dumps({"schema":"mossrail.access-policy/v1", "rules":[{
            "project":"world", "actor":"editor", "directories":["."], "operations":[],
            "tools":["scene.physics_preview"]
        }]}))
        policy.chmod(0o600)
        self.budget = home / "budget"
        self.budget.mkdir(mode=0o700)
        self.slots = [self.budget / f"slot-{i}.lock" for i in range(2)]
        for slot in self.slots:
            slot.touch(mode=0o600)
        self.binding = self.budget / "project.json"
        stat = self.project.stat()
        self.record = {"schema":"mossrail.native-slots/v1", "project":"world",
                       "workspace_device":stat.st_dev, "workspace_inode":stat.st_ino}
        self.binding.write_text(json.dumps(self.record))
        self.binding.chmod(0o600)
        pin = hashlib.sha256(ENGINE.read_bytes()).hexdigest()
        self.command = [str(ROOT / "mossrail"), "--workspace", str(self.project),
                        "--access-policy", str(policy), "--project-id", "world",
                        "--session-actor", "editor", "--engine", str(ENGINE),
                        "--engine-sha256", pin, "--isolated-budget", str(self.budget), "rpc"]

    def request(self, child, ident):
        params = {"path":"room.json", "expected_revision":hashlib.sha256(self.body).hexdigest(),
                  "probe":{"box":[-3,0,1,1], "velocity":[8,0], "ticks":24}}
        child.stdin.write(json.dumps({"jsonrpc":"2.0", "id":ident,
                                      "method":"scene.physics_preview", "params":params}) + "\n")
        child.stdin.flush()
        reply = json.loads(receive(child))
        self.assertEqual(reply["id"], ident)
        return reply

    def reject_config(self):
        result = subprocess.run(self.command, input="", capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 2, result)
        self.assertIn("MR_BUDGET_CONFIG", result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertEqual(self.room.read_bytes(), self.body)

    def test_binding_must_identify_the_real_workspace(self):
        self.record["workspace_inode"] += 1
        self.binding.write_text(json.dumps(self.record))
        self.reject_config()

    def test_slot_must_be_regular_not_symlink(self):
        external = self.budget.parent / "unrelated.lock"
        external.touch(mode=0o600)
        self.slots[0].unlink()
        self.slots[0].symlink_to(external)
        self.reject_config()
        self.assertTrue(self.slots[0].is_symlink())
        self.assertEqual(external.read_bytes(), b"")

    def test_both_slots_busy_then_same_session_retries_after_one_released(self):
        with held(self.slots[0]):
            with process(self.command) as rpc:
                with held(self.slots[1]):
                    busy = self.request(rpc, 1)
                    self.assertEqual(busy["error"]["data"]["code"], "MR_BUDGET_NATIVE_BUSY")
                    self.assertNotIn("result", busy)
                result = self.request(rpc, 2)["result"]
                self.assertTrue(any(sample["contacts"] for sample in result["samples"]))
                # The completed native call released slot 1 again, while slot 0 is still held.
                with held(self.slots[1]):
                    again = self.request(rpc, 3)
                    self.assertEqual(again["error"]["data"]["code"], "MR_BUDGET_NATIVE_BUSY")
        self.assertEqual(rpc.returncode, 0, rpc.returncode)
        self.assertEqual(self.room.read_bytes(), self.body)
        self.assertEqual(set(self.project.iterdir()), {self.room})
        self.assertTrue(all(slot.read_bytes() == b"" for slot in self.slots))


if __name__ == "__main__":
    unittest.main()
