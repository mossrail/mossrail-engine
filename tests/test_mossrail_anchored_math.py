#!/usr/bin/env python3
"""Exact rebasing, namespaces and composed hierarchy validation."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_anchored_math import compose
from mossrail_document import Fault


ORIGIN = ["1000000000000000.000001", "-1000000000000000.000001", 0]


def node(name, at, parent=None, *, kind="3d", persistent=True):
    return {"id": name, "kind": kind, "at": at, "parent": parent, "persistent": persistent,
            "layer": "foreground", "groups": ["visible", "world"]}


def fragment(instance, *nodes, origin=None, boxes=None, volumes=None):
    return {"instance": instance, "origin": ORIGIN[:] if origin is None else origin,
            "fragment": {"version": 1, "nodes": list(nodes), "boxes": boxes or [], "volumes": volumes or []}}


class RebaseTest(unittest.TestCase):
    def test_large_origin_preserves_micro_difference_and_native_numeric_positions(self):
        a = fragment("one", node("root", [0.000001, -0.000001, 2], kind="2d"),
                     origin=["1000000000000000.000002", "-1000000000000000.000002", 0],
                     boxes=[{"id": "box", "min": [0.000001, 0, 0], "max": [1.000001, 1, 1]}],
                     volumes=[{"id": "volume", "min": [0, 0, 0], "max": [2, 2, 2]}])
        result = compose([a], ORIGIN)
        self.assertEqual(result["origin"], [ORIGIN[0], ORIGIN[1], "0"])
        self.assertEqual(result["nodes"]["one.root"], {
            "kind": "2d", "position": [0.000002, -0.000002, 2], "parent": None,
            "local": [0.000001, -0.000001, 2], "persistent": True,
            "layer": "foreground", "groups": ["visible", "world"],
        })
        self.assertEqual(result["boxes"][0], {"id": "one.box", "min": [.000002, -.000001, 0],
                                             "max": [1.000002, .999999, 1]})
        self.assertEqual(result["volumes"][0]["min"], [.000001, -.000001, 0])

    def test_cross_instance_parent_ignores_child_instance_anchor_and_normalizes_local_parent(self):
        parent = fragment("alpha", node("a", [5, 0, 0]), node("b", [0, 2, 0], "a"))
        child = fragment("beta", node("same", [1.25, 0, 3], "alpha.b"),
                         node("leaf", [0.000001, 0, 0], "same"),
                         origin=["1000000000000900.000001", ORIGIN[1], 0])
        result = compose([child, parent], ORIGIN)
        self.assertEqual(result, compose([parent, child], ORIGIN))
        self.assertEqual(result["nodes"]["alpha.b"]["parent"], "alpha.a")
        self.assertEqual(result["nodes"]["beta.same"]["parent"], "alpha.b")
        self.assertEqual(result["nodes"]["beta.same"]["position"], [6.25, 2, 3])
        self.assertEqual(result["nodes"]["beta.leaf"]["position"], [6.250001, 2, 3])

    def test_same_fragment_can_be_reused_without_identity_or_source_mutation(self):
        source = fragment("left", node("same", [1, 0, 0]))
        right = {**source, "instance": "right", "origin": [ORIGIN[0], ORIGIN[1], 4]}
        before = deepcopy([source, right])
        result = compose([source, right], ORIGIN)
        self.assertEqual([source, right], before)
        self.assertEqual(result["nodes"]["left.same"]["position"], [1, 0, 0])
        self.assertEqual(result["nodes"]["right.same"]["position"], [1, 0, 4])
        result["nodes"]["left.same"]["groups"].clear()
        self.assertEqual(right["fragment"]["nodes"][0]["groups"], ["visible", "world"])

    def test_bad_references_cycles_bounds_and_exact_decimal_inputs(self):
        for entries, origin, code in (
            ([fragment("one", node("a", [0, 0, 0], "f"))], ORIGIN, "MR_ANCHORED_REFERENCE"),
            ([fragment("one", node("a", [0, 0, 0], "two.b")),
              fragment("two", node("b", [0, 0, 0], "one.a"))], ORIGIN, "MR_ANCHORED_REFERENCE"),
            ([fragment("one", node("a", [1.0000001, 0, 0]))], ORIGIN, "MR_ANCHORED_BOUNDS"),
            ([fragment("one", node("a", [1, 0, 0]), origin=[0, 0, 0])], ORIGIN, "MR_ANCHORED_BOUNDS"),
            ([fragment("one", node("a", [1, 0, 0]), boxes=[{"id": "a", "min": [0, 0, 0],
                                                         "max": [1, 1, 1]}])], ORIGIN, "MR_ANCHORED_SCHEMA"),
            ([], ["0.0000001", 0, 0], "MR_ANCHORED_SCHEMA"),
            ([], [1.25, 0, 0], "MR_ANCHORED_SCHEMA"),
            ([], ["10000000000000000.000001", 0, 0], "MR_ANCHORED_BOUNDS"),
        ):
            with self.subTest(entries=entries, origin=origin), self.assertRaises(Fault) as denied:
                compose(entries, origin)
            self.assertEqual(denied.exception.data["code"], code)
        self.assertEqual(compose([], ["-0.000000", "+1.230000", 0])["origin"], ["0", "1.23", "0"])


if __name__ == "__main__":
    unittest.main()
