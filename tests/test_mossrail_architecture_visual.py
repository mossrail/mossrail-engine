#!/usr/bin/env python3
"""Real native evidence on approved existing pixels; no source mutations."""
from hashlib import sha256
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from mossrail_architecture_visual import run
from mossrail_document import Fault

SPEC = {"png": "demos/studio/art/onca-amostra.png",
        "import_spec": "demos/studio/art/onca-import.json"}


class ArchitectureVisual(unittest.TestCase):
    def test_visual_programmatic_counterparts(self):
        paths = [ROOT / p for p in SPEC.values()]
        original = [sha256(p.read_bytes()).digest() for p in paths]
        result = run(ROOT, SPEC)
        self.assertEqual(result["schema"], "mossrail.architecture-visual/v1")
        o = result["operations"]
        self.assertEqual(o["hierarchy"]["world_position"],[20,14])
        self.assertEqual(o["terrain"]["rgba"], [[31,93,39,255], [0,0,0,0], [31,93,39,255]])
        self.assertEqual(o["raster"]["opaque_texels_matching"], 963)
        self.assertTrue(o["assets"]["lossless_import"])
        self.assertEqual(o["assets"]["dry_run_changed_pixels"], 1)
        self.assertFalse(o["assets"]["editor_pixel_patch_equivalent"])
        self.assertEqual(o["timeline"]["delta_px"], [8,0])
        self.assertNotEqual(*o["timeline"]["preview_sha256"])
        self.assertEqual([sha256(p.read_bytes()).digest() for p in paths], original)

    def test_rejects_unscoped_or_untyped_inputs(self):
        for spec in ({**SPEC, "png": "../onca-amostra.png"}, {**SPEC, "extra": True},
                     {**SPEC, "png": "demos/studio/art/onca-import.json"}):
            with self.assertRaises(Fault):
                run(ROOT, spec)


if __name__ == "__main__":
    unittest.main()
