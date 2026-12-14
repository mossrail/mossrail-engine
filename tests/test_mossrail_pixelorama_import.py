#!/usr/bin/env python3
"""Exercise Pixelorama export exchange against an existing pixel fixture."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from PIL import Image

from mossrail_document import Fault, Workspace
from mossrail_pixelorama_import import load, run
from mossrail_render2d_atlas import atlas


class PixeloramaImport(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(prefix="mossrail-pixelorama-")
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        (self.root / "sprite.png").write_bytes((ROOT / "fixtures/workshop/courier-front.png").read_bytes())
        self.metadata = {
            "pixelorama_version": "1.2.4", "size_x": 18, "size_y": 18, "fps": 10,
            "frames": [{"duration": x, "cels": []} for x in (1, 1.5, 2)],
            "export_profile": {"current_tab": "1", "file_format": "0", "resize": "100",
                               "frame_current_tag": "0", "split_layers": "false",
                               "repeat_count": "0", "orientation": "0", "lines_count": "2",
                               "direction": "0", "number_of_frames": "3",
                               "directory_path": "not-opened/path", "file_name": "ignored"},
        }
        self.spec = {"png": "sprite.png", "metadata": "project.json", "id": "courier"}

    def write_sidecar(self):
        data = json.dumps(self.metadata).encode()
        (self.root / "project.json").write_bytes(data)
        return data

    def opening(self):
        return Workspace(self.root, ROOT / "build/engine", read_only=True)

    def test_existing_png_static(self):
        out, report = load(self.root, {"png": "sprite.png", "id": "courier"})
        img = Image.open(self.root / "sprite.png").convert("RGBA")
        self.assertEqual(out["courier"].tobytes(), img.tobytes())
        self.assertEqual(report["mode"], "static-png")
        self.assertIsNone(report["frames"][0]["duration_ms"])
        self.assertNotIn("metadata_sha256", report)

    def test_grid_durations_and_pinned_renderer_replay(self):
        raw = self.write_sidecar()
        out, report = load(self.root, {**self.spec, "metadata_sha256": sha256(raw).hexdigest()})
        frames = report["frames"]
        self.assertEqual([r["rect"] for r in frames], [[0,0,18,18],[0,18,18,18],[18,0,18,18]])
        self.assertEqual([r["duration_ms"] for r in frames], [100,150,200])
        expected = Image.open(self.root / "sprite.png").convert("RGBA").crop((0,18,18,36))
        self.assertEqual(out["courier-002"].tobytes(), expected.tobytes())
        with self.opening() as ws:
            replay, _ = atlas(report["atlas"], ws)
        self.assertEqual({k: img.tobytes() for k, img in out.items()},
                         {k: img.tobytes() for k, img in replay.items()})
        self.assertNotIn("not-opened/path", json.dumps(report))
        self.assertEqual((self.root / "project.json").read_bytes(), raw)

    def test_rows_backward_and_pingpong(self):
        self.metadata["export_profile"].update(orientation="1", direction="1")
        self.write_sidecar()
        report = run(self.root, self.spec)
        self.assertEqual([f["source_frame"] for f in report["frames"]], [3,2,1])
        self.assertEqual([f["rect"] for f in report["frames"]], [[0,0,18,18],[18,0,18,18],[0,18,18,18]])
        self.metadata["export_profile"].update(direction="2", number_of_frames="4")
        self.write_sidecar()
        self.assertEqual([f["source_frame"] for f in run(self.root, self.spec)["frames"]], [1,2,3,2])

    def test_bounds_profiles_and_files(self):
        self.write_sidecar()
        for spec in ({**self.spec, "png_sha256": "0"*64}, {**self.spec, "metadata_sha256": "0"*64},
                     {**self.spec, "metadata": "project.pxo"}, {**self.spec, "png": "../sprite.png"}):
            with self.assertRaises(Fault):
                run(self.root, spec)
        self.metadata["export_profile"]["resize"] = "200"
        self.write_sidecar()
        with self.assertRaises(Fault):
            run(self.root, self.spec)
        self.metadata["export_profile"]["resize"] = "100"
        self.metadata["size_x"] = 17
        self.write_sidecar()
        with self.assertRaises(Fault) as result:
            run(self.root, self.spec)
        self.assertEqual(result.exception.data["code"], "MR_PIXELORAMA_DIMENSIONS")


if __name__ == "__main__":
    unittest.main()
