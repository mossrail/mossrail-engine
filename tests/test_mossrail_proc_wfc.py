#!/usr/bin/env python3
"""Validate bounded WFC against exhaustive tiny authored tile systems."""
from itertools import combinations_with_replacement, product
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
from mossrail_document import Fault
from mossrail_proc_wfc import generate


def options(tiles, edges, fixed=()):
    return {"tiles": list(tiles), "adjacency": [{"from": a, "to": b} for a, b in edges],
            "fixed": [{"at": [x, y], "tile": tile} for x, y, tile in fixed]}


class WFC(unittest.TestCase):
    def denied(self, code, *args):
        with self.assertRaises(Fault) as received:
            generate(*args)
        self.assertEqual(received.exception.data["code"], code)

    def test_checkerboard_pins_and_orthogonal_adjacency(self):
        settings = options("AB", [("A","B")], [(0,0,"A"), (63,63,"A")])
        rows = generate(64, 64, 51, settings)
        self.assertEqual(rows, ["AB"*32 if y%2 == 0 else "BA"*32 for y in range(64)])
        self.denied("MR_PROC_UNSAT", 3, 2, 0, options("AB", [("A","B")], [(0,0,"A"), (1,0,"A")]))
        self.denied("MR_PROC_UNSAT", 3, 2, 0, options("AB", [("A","B")], [(0,0,"A"), (0,0,"B")]))

    def test_seed_repeatability_and_untouched_inputs(self):
        settings = options("ABC", list(combinations_with_replacement("ABC", 2)), [(0,0,"C")])
        before = repr(settings)
        run = generate(20, 20, 42, settings)
        self.assertEqual(run, generate(20, 20, 42, settings))
        self.assertNotEqual(run, generate(20, 20, 43, settings))
        self.assertEqual(run[0][0], "C")
        self.assertEqual(repr(settings), before)

    def test_exhaustive_tiny_oracle(self):
        tiles = "ABC"
        edge_catalog = list(combinations_with_replacement(tiles, 2))
        # Both diagonal pins share one grid parity; do not assume they agree.
        pins = [(0,0,"A"), (1,1,"B")]
        for enabled in product((False, True), repeat=len(edge_catalog)):
            choices = [edge for edge, use in zip(edge_catalog, enabled) if use]
            allowed = set(choices) | {(b, a) for a, b in choices}

            def valid(row):
                return row[0] == "A" and row[3] == "B" and all((row[i], row[j]) in allowed
                       for i, j in ((0,1), (0,2), (1,3), (2,3)))

            expected = any(valid(row) for row in product(tiles, repeat=4))
            fixture = options(tiles, choices, pins)
            with self.subTest(adjacency=choices):
                if expected:
                    self.assertTrue(valid("".join(generate(2, 2, 43, fixture))))
                else:
                    self.denied("MR_PROC_UNSAT", 2, 2, 43, fixture)

    def test_resource_and_schema_errors_are_distinct(self):
        fixture = options("AB", [("A","A"),("A","B"),("B","B")])
        with patch("mossrail_proc_wfc.MAX_ATTEMPTS", 1):
            self.denied("MR_PROC_BUDGET", 2, 2, 1, fixture)
        with patch("mossrail_proc_wfc.MAX_WORK", 1):
            self.denied("MR_PROC_BUDGET", 2, 2, 1, fixture)
        self.denied("MR_PROC_SCHEMA", 65, 2, 1, fixture)
        self.denied("MR_PROC_SCHEMA", 2, 2, 1, options("Aβ", [("A","A")]))
        self.denied("MR_PROC_SCHEMA", 2, 2, 1, options("AB", [("A","Z")]))
        self.denied("MR_PROC_SCHEMA", 2, 2, 1, options("AB", [("A","B")], [(2,0,"A")]))


if __name__ == "__main__":
    unittest.main()
