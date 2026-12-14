#!/usr/bin/env python3
"""Native replay smoke tests for authored camera and visibility observations."""
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else ROOT / "build/engine"
PROJECT = ROOT / "demos/portable/ronda-neon"
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_document import Fault
from mossrail_feedback_capture import capture


class NativeFeedbackTest(unittest.TestCase):
    def test_actual_captures_sorted_native_probe_frames_and_recording(self):
        source_paths = (PROJECT / "project.json", PROJECT / "input.json")
        before = [hashlib.sha256(path.read_bytes()).hexdigest() for path in source_paths]
        with tempfile.TemporaryDirectory(prefix="mossrail-feedback-native-") as tmp:
            root = Path(tmp)
            rows = capture(ENGINE, PROJECT, source_paths[1], [20, 0, 6], root)
            self.assertEqual([row["frame"] for row in rows], [0, 6, 20])
            for row in rows:
                frame, probe = row["frame"], row["probe"]
                self.assertEqual(row["telemetry"]["frame"], frame)
                self.assertEqual(probe["frame"], frame)
                self.assertEqual(len(probe["camera_offset"]), 2)
                self.assertTrue(row["png"].is_relative_to(root))
                player = next(entity for entity in probe["entities"] if entity["id"] == "player")
                self.assertGreater(player["drawn_pixels_in_canvas"], 0)
                with Image.open(row["png"]) as native:
                    self.assertEqual(list(native.size), probe["resolution"])
            self.assertNotIn("recording", rows[0])
            self.assertNotIn("recording", rows[1])
            with Image.open(rows[-1]["recording"]) as animation:
                self.assertEqual(animation.format, "GIF")
                self.assertGreater(animation.n_frames, 1)
                self.assertEqual(list(animation.size), rows[-1]["probe"]["resolution"])
            self.assertNotEqual(rows[0]["png"].read_bytes(), rows[-1]["png"].read_bytes())
        self.assertEqual([hashlib.sha256(path.read_bytes()).hexdigest() for path in source_paths], before)

    def test_bad_plan_does_not_start_and_outputs_require_private_staging(self):
        with tempfile.TemporaryDirectory(prefix="mossrail-feedback-deny-") as tmp:
            root = Path(tmp)
            for frames in ([], [0, 0], [True], [-1], [601], list(range(9))):
                with self.assertRaises(Fault) as fault:
                    capture(ENGINE, PROJECT, PROJECT / "input.json", frames, root)
                self.assertEqual(fault.exception.data["code"], "MR_FEEDBACK_SCHEMA")
            with self.assertRaises(Fault) as fault:
                capture(ENGINE, PROJECT, PROJECT / "input.json", [0], root, neutral=1)
            self.assertEqual(fault.exception.data["code"], "MR_FEEDBACK_SCHEMA")
            root.chmod(0o755)
            with self.assertRaises(Fault) as fault:
                capture(ENGINE, PROJECT, PROJECT / "input.json", [0], root)
            self.assertEqual(fault.exception.data["code"], "MR_FEEDBACK_CAPTURE")
            self.assertEqual(list(root.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
