"""The same real scene and accepted edit through CLI, RPC, SDK and MCP."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_document import Fault, Workspace, sha
from mossrail_foundation_interfaces import run


class FoundationInterfaces(unittest.TestCase):
    def test_actual_interface_parity_and_read_only_default(self):
        scene = (ROOT / "demos/scene-visual/clareira.json").read_bytes()
        node = json.loads(scene)["nodes"][0]["id"]
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            (base / "scene.json").write_bytes(scene)
            ops = [{"op": "set_local", "id": node, "local": {"position": [12, 11]}}]
            (base / "ops.json").write_text(json.dumps(ops))
            spec = {"scene": "scene.json", "operations": "ops.json", "expected_revision": sha(scene)}
            with Workspace(base, ROOT / "build/engine", read_only=True) as workspace:
                got = run(workspace, spec)
                self.assertEqual(set(got["interfaces"]), {"cli", "rpc", "python_sdk", "mcp"})
                self.assertEqual(len({v["dry_run_sha256"] for v in got["interfaces"].values()}), 1)
                self.assertNotEqual(got["dry_run"]["before"], got["dry_run"]["after"])
                self.assertTrue(got["default_write_denied"])
                self.assertTrue(got["scene_unchanged"])
                with self.assertRaisesRegex(Fault,"scene changed"):
                    run(workspace, dict(spec, expected_revision="0" * 64))
            self.assertEqual((base / "scene.json").read_bytes(), scene)
            self.assertFalse((base / ".mossrail").exists())


if __name__ == "__main__":
    unittest.main()
