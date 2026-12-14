"""Use disposable pixels to check exact grading and alpha preservation."""
import hashlib
from pathlib import Path
import tempfile
import unittest
import sys

from PIL import Image, PngImagePlugin

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_art_direction_grade import apply
from mossrail_document import Fault

RULES = {"light_rgb": [0, 255, 255], "light_strength_ppm": 0,
         "saturation_pct": 100, "contrast_pct": 100}
PIXELS = [(200, 100, 50, 255), (100, 20, 60, 127), (9, 8, 7, 0)]


class GradeTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "frame.png"
        image = Image.new("RGBA", (3, 1))
        image.putdata(PIXELS)
        notes = PngImagePlugin.PngInfo()
        notes.add_text("fixture", "byte preservation")
        image.save(self.path, pnginfo=notes)
        self.original = self.path.read_bytes()

    def test_identity_preserves_source_bytes(self):
        report = apply(self.path, RULES)
        self.assertEqual(report["changed_pixels"], 0)
        self.assertEqual(report["before_sha256"], report["after_sha256"])
        self.assertEqual(self.path.read_bytes(), self.original)

    def test_grade_exact_pixels_without_changing_alpha_or_geometry(self):
        report = apply(self.path, {**RULES, "light_strength_ppm": 500_000})
        with Image.open(self.path) as result:
            self.assertEqual(result.size, (3, 1))
            self.assertEqual(list(result.getdata()), [(100, 100, 50, 255), (50, 20, 60, 127), PIXELS[-1]])
        self.assertEqual((report["width"], report["height"], report["changed_pixels"]), (3, 1, 2))
        self.assertEqual(report["before_sha256"], hashlib.sha256(self.original).hexdigest())
        self.assertEqual(report["after_sha256"], hashlib.sha256(self.path.read_bytes()).hexdigest())

    def test_luma_and_neutral_contrast(self):
        apply(self.path, {**RULES, "saturation_pct": 0, "contrast_pct": 0})
        with Image.open(self.path) as result:
            self.assertEqual(list(result.getdata()), [(128, 128, 128, 255), (128, 128, 128, 127), PIXELS[-1]])

    def test_invalid_rules_leave_frame_unchanged(self):
        for rules in ({**RULES, "light_rgb": [False, 0, 0]}, {**RULES, "contrast_pct": 201},
                      {**RULES, "extra": None}):
            with self.assertRaises(Fault) as caught:
                apply(self.path, rules)
            self.assertEqual(caught.exception.data["code"], "MR_ART_DIRECTION_SCHEMA")
        self.assertEqual(self.path.read_bytes(), self.original)


if __name__ == "__main__":
    unittest.main()
