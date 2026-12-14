"""Use a real native scene and its actual local transaction journal."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
import subprocess

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_document import Fault, Workspace, sha
from mossrail_governance_recovery import run


class Recovery(unittest.TestCase):
    def test_read_only_review_and_cas(self):
        with tempfile.TemporaryDirectory() as folder:
            scene = Path(folder) / "scene.json"
            original = (ROOT / "demos/scene-visual/clareira.json").read_bytes()
            scene.write_bytes(original)
            node = json.loads(original)["nodes"][0]["id"]
            op = {"op": "set_local", "id": node, "local": {"position": [12, 11]}}
            with Workspace(folder, ROOT / "build/engine") as w:
                receipt = w.apply("scene.json", sha(original), [op], "recorded-writer")
                live = scene.read_bytes()
                tx = receipt["transaction"]
            request = {"path": "scene.json", "transaction": tx, "actor": "requester",
                       "reviewer": "reviewer", "expected_revision": sha(live)}
            with Workspace(folder, ROOT / "build/engine", read_only=True) as w:
                reviewed = run(w, request)
                self.assertEqual(reviewed, run(w, request))
                self.assertEqual(reviewed["restored_revision"], sha(original))
                self.assertEqual(reviewed["restored_bytes"], len(original))
                self.assertEqual(reviewed["verified_snapshots"], 1)
                self.assertFalse(reviewed["authorizes_restoration"])
                self.assertEqual(scene.read_bytes(), live)
                with self.assertRaisesRegex(Fault, "labels must differ"):
                    run(w, dict(request, reviewer=request["actor"]))
                with self.assertRaisesRegex(Fault, "scene changed"):
                    run(w, dict(request, expected_revision=sha(original)))
                with self.assertRaisesRegex(Fault, "exact live journal tip"):
                    run(w, dict(request, transaction="0" * 20 + "-" + "0" * 16))
            (Path(folder) / "review.json").write_text(json.dumps({"schema": "mossrail.governance-plan/v1",
                                                                 "checks": {"recovery": request}}))
            p = subprocess.run([str(ROOT / "mossrail"), "--workspace", folder, "--engine", str(ROOT / "build/engine"),
                                "governance", "verify", "--plan", "review.json", "--part", "recovery"],
                               capture_output=True, text=True, timeout=20, check=True)
            self.assertEqual(json.loads(p.stdout)["checks"]["recovery"], reviewed)
            self.assertEqual(scene.read_bytes(), live)
            with Workspace(folder, ROOT / "build/engine") as w:
                # A distinct already-authorized operation owns mutation; the receipt alone never applies.
                w.revert("scene.json", tx, sha(live), "authorized-writer")
                self.assertEqual(scene.read_bytes(), original)
                with self.assertRaisesRegex(Fault, "scene changed"):
                    run(w, request)


if __name__ == "__main__":
    unittest.main()
