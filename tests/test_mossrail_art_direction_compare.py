#!/usr/bin/env python3
"""Compare temporary native-pixel test fixtures in a real read-only workspace."""
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"tools"))
from mossrail_art_direction_compare import compare
from mossrail_document import Fault, Workspace


class ArtCompare(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="mossrail-art-compare-")
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name)
        self.reference = self.image("reference.png")
        self.candidate = self.image("candidate.png")

    def image(self, path, size=(3, 1), *, pixel=None):
        output = self.project/path
        with Image.new("RGBA", size, (0, 0, 0, 0)) as img:
            if pixel is not None:
                img.putpixel(*pixel)
            img.save(output)
        return {"path": path, "sha256": hashlib.sha256(output.read_bytes()).hexdigest()}

    def call(self, limit=0, *, ref=None, candidate=None):
        with Workspace(self.project, ROOT/"build/engine", read_only=True) as work:
            return compare(work, self.reference if ref is None else ref,
                           self.candidate["path"] if candidate is None else candidate, limit)

    def test_exact_rgba_closes_fractional_budget(self):
        self.assertEqual(self.call(), {
            "reference": {**self.reference, "size": [3, 1]},
            "candidate": {**self.candidate, "size": [3, 1]}, "max_diff_ppm": 0,
            "changed_pixels": 0, "diff_ppm": 0, "bbox": None, "passed": True, "reason": None,
        })
        self.candidate = self.image("candidate.png", pixel=((2, 0), (255, 0, 0, 0)))
        report = self.call(333333)
        self.assertEqual((report["changed_pixels"], report["diff_ppm"], report["bbox"]), (1, 333334, [2, 0, 3, 1]))
        self.assertFalse(report["passed"])
        self.assertEqual(report["reason"], "over_budget")
        self.assertTrue(self.call(333334)["passed"])
        self.assertEqual(sorted(p.name for p in self.project.iterdir()), ["candidate.png", "reference.png"])

    def test_dimension_mismatch_does_not_compute_stats(self):
        self.candidate = self.image("candidate.png", size=(1, 3))
        report = self.call(1_000_000)
        self.assertEqual(report["reference"]["size"], [3, 1])
        self.assertEqual(report["candidate"]["size"], [1, 3])
        self.assertFalse(report["passed"])
        self.assertEqual(report["reason"], "dimensions_mismatch")
        self.assertIsNone(report["diff_ppm"])
        self.assertIsNone(report["bbox"])
        self.assertIsNone(report["changed_pixels"])

    def test_invalid_pin_format_resolution_and_path(self):
        (self.project/"bad.png").write_bytes(b"not an image")
        self.image("too-many.png", size=(2049, 2048))
        for kwargs, expected in (
            ({"ref": {**self.reference, "sha256": "0"*64}}, "MR_ART_DIRECTION_REFERENCE"),
            ({"ref": {**self.reference, "unknown": 1}}, "MR_ART_DIRECTION_SCHEMA"),
            ({"limit": True}, "MR_ART_DIRECTION_SCHEMA"),
            ({"candidate": "bad.png"}, "MR_ART_DIRECTION_REFERENCE"),
            ({"candidate": "too-many.png"}, "MR_ART_DIRECTION_REFERENCE"),
            ({"candidate": "../outside.png"}, "MR_ART_DIRECTION_REFERENCE"),
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(Fault) as result:
                self.call(**kwargs)
            self.assertEqual(result.exception.data["code"], expected)


if __name__ == "__main__":
    unittest.main()
