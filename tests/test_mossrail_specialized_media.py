"""Exercise real sample audio, renders, graph edges and branching timeline."""

import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_document import Workspace
from mossrail_specialized_media import TOOLS


class SpecializedMedia(unittest.TestCase):
    def test_mix_has_real_buses_clips_and_pcm_without_writing(self):
        with Workspace(ROOT, ROOT / "build/engine", read_only=True) as work:
            tool = TOOLS["audio-mixer"]
            report = tool["handler"](work, **tool["sample"])
        self.assertEqual(report["frames"], 192000)
        self.assertEqual(report["wav_bytes"], 44 + report["frames"] * 4)
        self.assertEqual([source["id"] for source in report["sources"]], ["bed", "beacon"])
        self.assertEqual(report["sources"][1]["start"], 33600)
        self.assertGreater(report["buses"]["space"]["output_peak"], 0)
        self.assertFalse(report["output_written"])

    def test_frame_and_graph_share_actual_pass_hashes(self):
        f = TOOLS["frame-debugger"]
        g = TOOLS["render-graph-viewer"]
        with Workspace(ROOT, ROOT / "build/engine", read_only=True) as work:
            view = f["handler"](work, **f["sample"])
            graph = g["handler"](work, **g["sample"])
        self.assertEqual(view["pass_order"], ["courtyard", "presentation"])
        self.assertEqual(graph["passes"][1]["rgba_sha256"], view["passes"]["presentation"]["rgba_sha256"])
        self.assertGreater(view["passes"]["courtyard"]["drawn"], 0)
        self.assertIn(
            {"from": "courtyard", "to": "presentation", "kind": "render-target", "use": "sprite"},
            graph["edges"],
        )

    def test_cinematic_choice_selects_actual_timeline(self):
        tool = TOOLS["cinematic-sequencer"]
        args = [
            tool["sample"][token[1:-1]] if token.startswith("{") else token
            for token in tool["argv"]
        ]
        call = subprocess.run([ROOT / "mossrail", *args], cwd=ROOT,
                              capture_output=True, check=True, timeout=30)
        result = json.loads(call.stdout)
        self.assertEqual(result["timeline"]["duration_ms"], 1250)
        self.assertEqual([x["id"] for x in result["timeline"]["shots"]], ["abertura", "clareira"])
        self.assertEqual(len(result["timeline"]["frames"]), 5)
        self.assertEqual(result["frames"], [])
        self.assertTrue(result["skipped"])


if __name__ == "__main__":
    unittest.main()
