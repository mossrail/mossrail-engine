"""Prove a minimal portable artifact using the native captured replay."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/mossrail_replay_share.py"
CAP = ROOT / "tools/replay_capsule.py"
DEMO = ROOT / "demos/portable/ronda-neon"
ENGINE = ROOT / "build/engine"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(doc):
    return (json.dumps(doc, sort_keys=True, ensure_ascii=True, separators=(",", ":"))+"\n").encode()


class ReplayShare(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def run_local(self, code, *cmd):
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=45, check=False)
        self.assertEqual(proc.returncode, code, proc.stdout+proc.stderr)
        return json.loads(proc.stdout)

    def share(self, code, *opts):
        return self.run_local(code, sys.executable, str(TOOL), "--root", str(self.root), *opts)

    def write(self, filename, data):
        (self.root / filename).write_bytes(encode(data))

    def test_real_capsule_minimized_and_reproduced(self):
        work = shutil.copytree(DEMO, self.root / "private-project-path")
        self.run_local(0, str(ROOT / "mossrail"), "--workspace", str(work),
                       "project", "migrate", "--id", "private-title-19")
        cap = self.root / "private-cap.json"
        self.run_local(0, sys.executable, str(CAP), "export", "--project", str(work), "--engine", str(ENGINE),
                       "--input", str(work / "input.json"), "--frames", "200", "--out", str(cap))
        e = self.share(0, "export", "--capsule", cap.name, "--out", "public.json")
        target = self.root / "public.json"
        raw = target.read_bytes()
        self.assertLess(len(raw), len(cap.read_bytes()) // 8)
        self.assertEqual(e["share_sha256"], sha(raw))
        self.assertTrue(e["pinned"])
        self.assertEqual(e["frames"], 200)
        exported = json.loads(raw)
        payload = exported["payload"]
        self.assertEqual(set(payload), {"frames", "input", "input_sha256", "pins"})
        self.assertEqual(set(payload["pins"]), {"engine_sha256", "lock_sha256",
                                                "telemetry_sha256", "ecs_sha256"})
        self.assertNotIn(b"private-title-19", raw)
        self.assertNotIn(b"private-project-path", raw)
        self.assertNotIn(b"base64", raw)
        self.assertNotIn(b"goal", raw)
        self.assertNotIn(b"position", raw)
        self.share(0, "export", "--capsule", cap.name, "--out", "repeat.json")
        self.assertEqual((self.root / "repeat.json").read_bytes(), raw)

        moved = work.rename(self.root / "existing-sealed-copy")
        cap.unlink()  # Receiver operations cannot read the capsule.
        self.share(0, "verify", "--share", "public.json", "--expect-sha256", sha(raw))
        u = self.share(0, "unpack", "--share", "public.json", "--out", "remote-input.json")
        original = json.loads((moved / "input.json").read_bytes())
        self.assertEqual(u["output"]["sha256"], payload["input_sha256"])
        self.assertEqual((self.root / "remote-input.json").read_bytes(), encode(original))
        run = self.share(0, "reproduce", "--share", "public.json", "--project", str(moved),
                         "--engine", str(ENGINE))
        self.assertTrue(run["telemetry_bytes_equal"] and run["ecs_bytes_equal"])
        self.assertEqual(run["status"], "reproduced")

        payload["pins"]["telemetry_sha256"] = "e" * 64
        exported["payload_sha256"] = sha(encode(payload))
        self.write("other-baseline.json", exported)
        false = self.share(1, "reproduce", "--share", "other-baseline.json", "--project", str(moved),
                           "--engine", str(ENGINE))
        self.assertFalse(false["telemetry_bytes_equal"])
        self.assertTrue(false["ecs_bytes_equal"])

    def test_input_only_and_tampering(self):
        events = {"events": [{"frame": 0, "keys": ["right"]}, {"frame": 3, "keys": []}]}
        self.write("controls.json", events)
        self.share(0, "export", "--input", "controls.json", "--frames", "4", "--out", "share.json")
        raw = (self.root / "share.json").read_bytes()
        self.assertFalse(self.share(0, "verify", "--share", "share.json")["pinned"])
        self.assertEqual(self.share(2, "verify", "--share", "share.json", "--expect-sha256", "a" * 64)
                         ["diagnostic"]["code"], "MR_REPLAY_SHARE_DIGEST")
        self.assertEqual(self.share(2, "reproduce", "--share", "share.json", "--project", ".")
                         ["diagnostic"]["code"], "MR_REPLAY_SHARE_UNPINNED")
        changed = json.loads(raw)
        changed["payload"]["frames"] = 5
        self.write("tampered.json", changed)
        self.assertEqual(self.share(2, "verify", "--share", "tampered.json")["diagnostic"]["code"],
                         "MR_REPLAY_SHARE_DIGEST")
        changed["payload"]["private"] = "never-surface-this"
        changed["payload_sha256"] = sha(encode(changed["payload"]))
        self.write("tampered.json", changed)
        out = self.share(2, "unpack", "--share", "tampered.json", "--out", "discard.json")
        self.assertEqual(out["diagnostic"]["code"], "MR_REPLAY_SHARE_FORMAT")
        self.assertNotIn("never-surface-this", str(out))
        self.assertFalse((self.root / "discard.json").exists())

        events["events"][0]["secret"] = "sensitive"
        self.write("controls.json", events)
        self.assertEqual(self.share(2, "export", "--input", "controls.json", "--frames", "4",
                                    "--out", "rejected.json")["diagnostic"]["code"],
                         "MR_REPLAY_SHARE_INPUT")
        self.assertEqual(self.share(2, "unpack", "--share", "share.json", "--out", "share.json")
                         ["diagnostic"]["code"], "MR_REPLAY_SHARE_EXISTS")
        alias = self.root / "alias.json"
        alias.symlink_to(self.root / "share.json")
        for path in (alias.name, "../outside.json"):
            self.assertFalse(self.share(2, "verify", "--share", path)["ok"])
        self.assertEqual(raw, (self.root / "share.json").read_bytes())


if __name__ == "__main__":
    if len(sys.argv) == 2 and not sys.argv[1].startswith("-"):
        ENGINE = Path(sys.argv.pop(1)).resolve()
    unittest.main()
