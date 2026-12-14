"""Deterministic route and flow oracles for the navigation graph API."""
from pathlib import Path
import random
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
from mossrail_nav_router import Router


def graph(points, edges):
    return {"nodes": {f"tile.{k}": {"center": v, "modes": ["walk", "air"]} for k, v in points.items()},
            "edges": [{"id": str(index), "src": f"tile.{a}", "dst": f"tile.{b}",
                       "cost": cost, "modes": modes, "kind": kind, "point": middle}
                      for index, (a, b, cost, modes, kind, middle) in enumerate(edges)]}


class NavigationRouter(unittest.TestCase):
    def test_cheap_long_link_and_mode(self):
        source = graph({"a": [0, 0, 0], "b": [1000, 8, 0], "c": [2, 0, 0]}, [
            ("a", "c", 50, ["walk", "air"], "portal", [1, 0, 0]),
            ("a", "b", 1, ["walk"], "off_mesh", None),
            ("b", "c", 1, ["walk"], "off_mesh", None),
        ])
        router = Router(source)
        route = router.route("tile.a", "tile.c", "walk")
        self.assertEqual((route["cost"], route["nodes"]), (2, ["tile.a", "tile.b", "tile.c"]))
        self.assertEqual([p["kind"] for p in route["waypoints"]],
                         ["start", "off_mesh_start", "off_mesh_end", "off_mesh_start", "off_mesh_end", "goal"])
        route["edges"][0]["modes"].clear()
        self.assertEqual(router.route("tile.a", "tile.c", "walk")["cost"], 2)
        flying = router.route("tile.a", "tile.c", "air")
        self.assertEqual(flying["cost"], 50)
        self.assertEqual(flying["waypoints"][1]["point"], [1, 0, 0])
        backward = router.route("tile.c", "tile.a", "walk")
        self.assertEqual(backward["reason"], "disconnected")
        flow = router.flow("tile.c", "walk")
        self.assertEqual(flow["steps"], {"tile.a": "tile.b", "tile.b": "tile.c", "tile.c": None})
        self.assertEqual(flow["costs"], {"tile.a": 2, "tile.b": 1, "tile.c": 0})

    def test_incremental_mask_and_reason(self):
        router = Router(graph({"a": [0, 0, 0], "b": [1, 0, 0]}, [
            ("a", "b", 1, ["walk"], "portal", [0.5, 0, 0]),
        ]))
        self.assertEqual(router.route("tile.a", "tile.a", "walk")["cost"], 0)
        self.assertEqual(router.route("tile.a", "tile.b", "walk", ["tile.b"])["reason"],
                         "destination_blocked")
        self.assertEqual(router.generation, 0)
        self.assertEqual(router.update_blocked(["tile.b"])["added"], ["tile.b"])
        self.assertFalse(router.update_blocked(["tile.b"])["changed"])
        with self.assertRaises(Fault):
            router.update_blocked(["tile.a", "tile.missing"])
        self.assertEqual(router.flow("tile.b", "walk")["reason"], "goal_blocked")
        self.assertEqual(router.route("tile.a", "tile.missing", "walk")["reason"],
                         "destination_inactive")
        self.assertEqual(router.update_blocked([])["generation"], 2)
        self.assertTrue(router.route("tile.a", "tile.b", "walk")["reachable"])

    def test_seeded_shortest_costs_against_exhaustive_relaxation(self):
        rng = random.Random(31)
        ids = "abcdef"
        for case in range(30):
            points = {a: [rng.randrange(-30, 30) / 8, case, rng.randrange(-300, 300)] for a in ids}
            edges = [(a, b, rng.randrange(1, 20), ["walk"], "off_mesh", None)
                     for a in ids for b in ids if a != b and rng.random() < .32]
            raw = graph(points, edges)
            router = Router(raw)
            reversed_router = Router({"nodes": raw["nodes"], "edges": list(reversed(raw["edges"]))})
            for start in ids:
                costs = {start: 0}
                for _ in ids:
                    for a, b, cost, *_ in edges:
                        if a in costs and (b not in costs or costs[a] + cost < costs[b]):
                            costs[b] = costs[a] + cost
                for dst in ids:
                    s, d = f"tile.{start}", f"tile.{dst}"
                    route = router.route(s, d, "walk")
                    self.assertEqual(route["cost"], costs.get(dst))
                    self.assertEqual(route, reversed_router.route(s, d, "walk"))
                    self.assertEqual(router.flow(d, "walk")["costs"].get(s), costs.get(dst))


if __name__ == "__main__":
    unittest.main()
