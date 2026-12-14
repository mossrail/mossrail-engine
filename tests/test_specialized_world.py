"""Exercise the exact read-only CLI recipes installed in the world workbench."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_specialized_world import TOOLS


class SpecializedWorld(unittest.TestCase):
    def run_tool(self, key):
        tool = TOOLS[key]
        original = {path: (ROOT / path).read_bytes() for path in tool["sample"].values()}
        result = subprocess.run([str(ROOT / "mossrail"), "--workspace", str(ROOT),
                                 *[arg.format(**tool["sample"]) for arg in tool["argv"]]],
                                cwd=ROOT, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["schema"], tool["schema"])
        for path, raw in original.items():
            self.assertEqual((ROOT / path).read_bytes(), raw)
        return data

    def test_streamed_terrain_and_tilemap(self):
        terrain = self.run_tool("terrain")
        self.assertGreater(terrain["stats"]["loads"], 0)
        self.assertGreater(terrain["stats"]["evictions"], 0)
        self.assertEqual(len(terrain["frames"]), 6)
        blockout = self.run_tool("tilemap")
        self.assertTrue(blockout["passed"])
        self.assertEqual(blockout["grid"]["tile_px"], 16)
        goal = blockout["routes"]["goals"][0]
        self.assertTrue(goal["reachable"])
        self.assertEqual(len(goal["portal_transitions"]), 1)

    def test_checked_navigation_and_scripted_input(self):
        navigation = self.run_tool("navigation")
        self.assertTrue(navigation["ok"])
        self.assertEqual(navigation["model"]["movement"], "cardinal")
        self.assertEqual(navigation["checks"][0]["witness"]["cost_milli_tiles"], 10_000)
        self.assertGreater(len(navigation["checks"][0]["witness"]["path"]), 2)
        results = self.run_tool("input")["frames"]
        self.assertEqual(len(results), 42)
        self.assertIn("walk", {row["action"] for row in results})
        self.assertTrue(any(row["contacts"] for row in results))
        self.assertNotEqual(results[0]["pos"], results[-1]["pos"])


if __name__ == "__main__":
    unittest.main()
