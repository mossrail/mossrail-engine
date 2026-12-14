#!/usr/bin/env python3
"""Exact deterministic scalar fields and strict procedural-noise schemas."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
from mossrail_proc_noise import generate


def options(algorithm, value=4):
    return {"sites" if algorithm == "voronoi" else "scale":value}


class Noise(unittest.TestCase):
    def test_fixed_absolute_cell_samples_are_reproducible_and_distinct(self):
        expected = {
            "perlin":[[381,437,591,587], [229,325,580,672], [226,290,545,702]],
            "simplex":[[202,425,712,437], [317,674,810,578], [278,422,400,438]],
            "voronoi":[[175,27,206,19], [13,195,274,182], [105,271,433,382]],
        }
        for algorithm, field in expected.items():
            with self.subTest(algorithm=algorithm):
                self.assertEqual(generate(algorithm, 4, 3, 73, options(algorithm)), field)
                self.assertEqual(generate(algorithm, 4, 3, 73, options(algorithm)), field)

    def test_each_algorithm_uses_seed_and_options_and_produces_bounded_diverse_fields(self):
        for algorithm in ("perlin","simplex","voronoi"):
            with self.subTest(algorithm=algorithm):
                baseline = generate(algorithm, 20, 13, 0, options(algorithm))
                self.assertEqual(len(baseline), 13)
                self.assertTrue(all(len(row) == 20 for row in baseline))
                values = {value for row in baseline for value in row}
                self.assertTrue(all(type(value) is int and 0 <= value <= 1000 for value in values))
                self.assertGreater(len(values), 40)
                self.assertNotEqual(baseline, generate(algorithm, 20, 13, 0xFFFFFFFF, options(algorithm)))
                self.assertNotEqual(baseline, generate(algorithm, 20, 13, 0, options(algorithm, 2)))

    def test_gradient_coordinates_are_independent_of_request_extent(self):
        for algorithm in ("perlin","simplex"):
            small = generate(algorithm, 4, 3, 73, options(algorithm, 10))
            large = generate(algorithm, 8, 7, 73, options(algorithm, 10))
            self.assertEqual(small, [row[:4] for row in large[:3]])

    def test_schema_rejects_wrong_option_or_shape_without_silent_defaults(self):
        for argv in (
            ([],1,1,0,{"scale":2}), ("value",1,1,0,{"scale":2}),
            ("perlin",0,1,0,{"scale":2}), ("perlin",1,129,0,{"scale":2}),
            ("perlin",True,1,0,{"scale":2}), ("perlin",1,1,-1,{"scale":2}),
            ("simplex",1,1,2**32,{"scale":2}), ("simplex",1,1,0,{}),
            ("simplex",1,1,0,{"scale":65}), ("voronoi",1,1,0,{"sites":True}),
            ("voronoi",1,1,0,{"scale":2}), ("voronoi",1,1,0,{"sites":1}),
            ("voronoi",1,1,0,{"sites":64,"scale":2}),
        ):
            with self.subTest(argv=argv), self.assertRaises(Fault) as caught:
                generate(*argv)
            self.assertEqual(caught.exception.data["code"], "MR_PROC_SCHEMA")

    def test_minimum_and_maximum_fields(self):
        self.assertEqual(len(generate("voronoi", 1, 1, 0, {"sites":64})[0]), 1)
        field = generate("perlin", 128, 128, 0xFFFFFFFF, {"scale":64})
        self.assertEqual((len(field), len(field[-1])), (128,128))


if __name__ == "__main__":
    unittest.main()
