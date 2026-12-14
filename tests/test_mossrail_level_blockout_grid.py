#!/usr/bin/env python3
"""Deterministic modular topology with geometry and schema denials."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
from mossrail_level_blockout_grid import assemble


def plan():
    return {
        "width":5, "height":3, "tile_px":16,
        "modules":[{"id":"room","rows":["..", ".#"]}, {"id":"neck","rows":["."]}],
        "placements":[{"module":"room","x":0,"y":0}, {"module":"room","x":2,"y":0},
                      {"module":"neck","x":4,"y":0}],
    }


class BlockoutGrid(unittest.TestCase):
    def test_reusable_rooms_touch_edges_without_overlap(self):
        raw = plan()
        before = deepcopy(raw)
        result = assemble(raw)
        self.assertEqual(result, {
            "width":5,"height":3,"tile_px":16,"rows":[".....",".#.##","#####"],
            "placements":before["placements"],"walkable_cells":7,"uncovered_cells":6,
        })
        self.assertEqual(raw, before)
        self.assertEqual(assemble({**raw, "placements":list(reversed(raw["placements"]))})["rows"],
                         result["rows"])
        result["placements"][0]["x"] = 10
        self.assertEqual(raw, before)

    def test_single_cell_and_maximum_grid_are_valid(self):
        raw = {"width":1,"height":1,"tile_px":4,"modules":[{"id":"tile","rows":["."]}],
               "placements":[{"module":"tile","x":0,"y":0}]}
        self.assertEqual(assemble(raw)["rows"], ["."])
        largest = {**raw,"width":128,"height":128,"tile_px":64,
                   "placements":[{"module":"tile","x":127,"y":127}]}
        result = assemble(largest)
        self.assertEqual((len(result["rows"]), len(result["rows"][0])), (128,128))
        self.assertEqual(result["rows"][-1], "#" * 127 + ".")
        self.assertEqual(result["uncovered_cells"], 16383)

    def reject(self, edit, code):
        raw = plan()
        edit(raw)
        with self.assertRaises(Fault) as caught:
            assemble(raw)
        self.assertEqual(caught.exception.data["code"], code)

    def test_geometry_rejects_solid_overlap_outside_unknown_and_solid_only(self):
        for edit in (
            lambda d: d["placements"][2].update(x=1,y=1),
            lambda d: d["placements"][0].update(x=-1),
            lambda d: d["placements"][1].update(y=2),
            lambda d: d["placements"][1].update(module="unknown"),
            lambda d: (d["modules"][0].update(rows=["##","##"]), d["placements"].pop()),
        ):
            self.reject(edit, "MR_BLOCKOUT_GEOMETRY")

    def test_schema_rejects_extra_fields_bool_duplicates_and_invalid_rows(self):
        for edit in (
            lambda d: d.update(y=0),
            lambda d: d.update(width=129),
            lambda d: d.update(tile_px=3),
            lambda d: d["placements"][0].update(y=False),
            lambda d: d["modules"][1].update(id="room"),
            lambda d: d["modules"][1].update(rows=["#.","."]),
            lambda d: d["modules"][1].update(rows=["x"]),
            lambda d: d["modules"][1].update(rows=[""]),
        ):
            self.reject(edit, "MR_BLOCKOUT_SCHEMA")


if __name__ == "__main__":
    unittest.main()
