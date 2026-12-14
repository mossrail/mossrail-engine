#!/usr/bin/env python3
"""Exact RGBA material staging; in-memory fixtures are not authored assets."""
import base64
from copy import deepcopy
import hashlib
import io
from pathlib import Path
import sys
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_art_direction_materials import PREFIX, apply
from mossrail_document import Fault


def scene():
    original = bytes.fromhex("112233ff 11223360 11223300 445566ff")
    buffer = io.BytesIO()
    Image.frombytes("RGBA", (4,1), original).save(buffer, format="PNG")
    url = PREFIX + base64.b64encode(buffer.getvalue()).decode("ascii")
    item = {"data":url, "frames":2, "frame_width":2, "frame_height":1, "pivot":[0,0]}
    return {"visual":{"sprites":{"stone":item, "unchanged":dict(item)}}}, original


def rule(sprite="stone", swatches=None):
    return {"sprite":sprite, "role":"ground", "swatches":{
        "#112233":"#445566", "#445566":"#149578", "#FFFFFF":"#535353"
    } if swatches is None else swatches}


class StagedMaterials(unittest.TestCase):
    def test_exact_visible_rgb_swap_does_not_cascade_or_resample_and_preserves_alpha(self):
        original, rgba = scene()
        staged = deepcopy(original)
        sprites = staged["visual"]["sprites"]
        rows = apply(staged, [rule()])
        expected = bytes.fromhex("445566ff 44556660 11223300 149578ff")
        self.assertEqual(rows, [{
            "sprite":"stone", "role":"ground", "size":[4,1], "visible_pixels":3,
            "matched_pixels":3, "changed_pixels":3, "matched_swatches":{"#112233":2, "#445566":1},
            "source_rgba_sha256":hashlib.sha256(rgba).hexdigest(),
            "result_rgba_sha256":hashlib.sha256(expected).hexdigest(),
        }])
        with Image.open(io.BytesIO(base64.b64decode(sprites["stone"]["data"][len(PREFIX):]))) as image:
            self.assertEqual((image.size, image.convert("RGBA").tobytes()), ((4,1), expected))
        baseline = original["visual"]["sprites"]
        self.assertEqual(sprites["unchanged"], baseline["unchanged"])
        self.assertEqual({k:v for k,v in sprites["stone"].items() if k != "data"},
                         {k:v for k,v in baseline["stone"].items() if k != "data"})

    def test_existing_unicode_node_name(self):
        staged, _ = scene()
        sprites = staged["visual"]["sprites"]
        sprites["Onça da Clareira"] = sprites.pop("stone")
        row = apply(staged, [rule(sprite="Onça da Clareira")])[0]
        self.assertEqual((row["sprite"],row["changed_pixels"]),("Onça da Clareira",3))

    def test_empty_and_noop_preserve_original_data(self):
        staged, _ = scene()
        before = deepcopy(staged)
        self.assertEqual(apply(staged, []), [])
        report = apply(staged, [rule(swatches={"#112233":"#112233"})])[0]
        self.assertEqual((report["matched_pixels"], report["changed_pixels"]), (2,0))
        self.assertEqual(report["source_rgba_sha256"], report["result_rgba_sha256"])
        self.assertEqual(staged, before)

    def test_invalid_rules_or_references_do_not_partially_mutate_staged_scene(self):
        for material, code in (
            ([rule(), rule(sprite="absent")], "MR_ART_DIRECTION_REFERENCE"),
            ([rule(), rule()], "MR_ART_DIRECTION_SCHEMA"),
            ([rule(swatches={"#abcdf0":"#111111","#ABCDF0":"#222222"})], "MR_ART_DIRECTION_SCHEMA"),
            ([rule(swatches={"#11223300":"#445566"})], "MR_ART_DIRECTION_SCHEMA"),
            ([rule(sprite="unchanged")], "MR_ART_DIRECTION_REFERENCE"),
        ):
            with self.subTest(material=material):
                staged, _ = scene()
                staged["visual"]["sprites"]["unchanged"]["data"] = PREFIX + "YWJj"
                before = deepcopy(staged)
                with self.assertRaises(Fault) as caught:
                    apply(staged, material)
                self.assertEqual(caught.exception.data["code"], code)
                self.assertEqual(staged, before)


if __name__ == "__main__":
    unittest.main()
