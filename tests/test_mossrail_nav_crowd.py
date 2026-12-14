#!/usr/bin/env python3
"""Exercise discrete crowd reservations against the actual route implementation."""
from itertools import combinations
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
from mossrail_nav_crowd import simulate
from mossrail_nav_router import Router


def qualified(node):
    return "tile." + node


def graph(channels):
    names = sorted({name for edge in channels for name in edge})
    centers = {name: [index, 0, 0] for index, name in enumerate(names)}
    nodes = {qualified(name): {
        "center": center, "modes": ["walk"], "cost": 1, "tile": "tile",
        "polygon": [[center[0], 0, 0], [center[0] + 1, 0, 0], [center[0] + 1, 1, 0], [center[0], 1, 0]],
    } for name, center in centers.items()}
    edges = []
    for s, t in channels:
        for src, dst in ((s, t), (t, s)):
            edges.append({"id": src + "-" + dst, "src": qualified(src), "dst": qualified(dst),
                          "cost": 1, "modes": ["walk"], "kind": "portal",
                          "point": [(centers[src][0] + centers[dst][0]) / 2, 0, 0]})
    return Router({"nodes": nodes, "edges": edges})


def agent(label, start, goal, mode="walk"):
    return {"id": label, "start": qualified(start), "goal": qualified(goal), "mode": mode}


class CrowdTest(unittest.TestCase):
    def assert_safe(self, result):
        for sample in result["timeline"]:
            positions = list(sample["positions"].values())
            self.assertEqual(len(positions), len(set(positions)))
            self.assertEqual(len({move["to"] for move in sample["moves"]}), len(sample["moves"]))
            for a, b in combinations(sample["moves"], 2):
                self.assertNotEqual((a["from"], a["to"]), (b["to"], b["from"]))

    def test_two_agents_reserve_bottleneck_and_follow_confirmed_departure(self):
        router = graph([("a", "m"), ("b", "m"), ("c", "m"), ("d", "m")])
        agents = [agent("beta", "b", "d"), agent("alpha", "a", "c")]
        result = simulate(router, agents, 10)
        self.assertEqual(result, simulate(router, agents[::-1], 10))
        self.assert_safe(result)
        self.assertEqual(result["priority"], ["alpha", "beta"])
        self.assertEqual(result["status"], "arrived")
        self.assertEqual(result["ticks_simulated"], 3)
        self.assertEqual(result["timeline"][1]["positions"], {"alpha": qualified("m"), "beta": qualified("b")})
        self.assertEqual(result["timeline"][2]["positions"], {"alpha": qualified("c"), "beta": qualified("m")})
        self.assertEqual(result["agents"][1]["wait_ticks"], 1)
        self.assertTrue(all(agent["status"] == "arrived" for agent in result["agents"]))

    def test_head_on_swap_is_blocked_and_reported_as_discrete_deadlock(self):
        router = graph([("a", "b")])
        result = simulate(router, [agent("alpha", "a", "b"), agent("beta", "b", "a")], 100)
        self.assert_safe(result)
        self.assertEqual(result["status"], "deadlock")
        self.assertEqual(result["ticks_simulated"], 1)
        self.assertEqual(result["timeline"][0]["positions"], result["timeline"][1]["positions"])
        self.assertEqual(result["timeline"][1]["waiting"], [
            {"id": "alpha", "reason": "occupied_or_reserved"},
            {"id": "beta", "reason": "occupied_or_reserved"},
        ])

    def test_can_approach_occupied_goal_without_claiming_it_and_stop_on_limit(self):
        router = graph([("a", "b"), ("b", "c")])
        agents = [agent("alpha", "a", "c"), agent("beta", "c", "c")]
        short = simulate(router, agents, 1)
        self.assertEqual(short["status"], "tick_limit")
        self.assertEqual(short["timeline"][-1]["positions"], {"alpha": qualified("b"), "beta": qualified("c")})
        result = simulate(router, agents, 5)
        self.assertEqual(result["status"], "deadlock")
        self.assert_safe(result)
        self.assertEqual(result["agents"][0]["status"], "waiting")
        self.assertEqual(result["agents"][1]["status"], "arrived")

    def test_intrinsic_cut_and_already_arrived_plus_schema(self):
        router = graph([("a", "b"), ("b", "c")])
        self.assertEqual(simulate(router, [agent("alpha", "a", "a")], 10)["ticks_simulated"], 0)
        self.assertEqual(simulate(router, [agent("alpha", "a", "c")], 0)["status"], "tick_limit")
        router.update_blocked([qualified("b")])
        blocked = simulate(router, [agent("alpha", "a", "c")], 5)
        self.assertEqual(blocked["timeline"][-1]["waiting"][0]["reason"], "no_intrinsic_route")
        self.assertEqual(blocked["agents"][0]["status"], "blocked")
        for agents, ticks in (([agent("alpha", "a", "c")], True),
                              ([agent("alpha", "a", "c"), agent("beta", "a", "b")], 1),
                              ([agent("same", "a", "c"), agent("same", "b", "c")], 1),
                              ([{**agent("alpha", "a", "c"), "command": "extra"}], 1),
                              ([agent("alpha", "a", "c")], 121)):
            with self.assertRaises(Fault) as fault:
                simulate(router, agents, ticks)
            self.assertEqual(fault.exception.data["code"], "MR_NAV_CROWD")


if __name__ == "__main__":
    unittest.main()
