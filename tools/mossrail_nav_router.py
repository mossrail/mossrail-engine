"""Deterministic bounded routing on an already validated convex tile mesh."""

from collections import defaultdict
from copy import deepcopy
from heapq import heappop, heappush
import math

from mossrail_document import Fault

MODES = ("walk", "water", "air", "vehicle")


def need(condition, message):
    if not condition:
        raise Fault("MR_NAV_ROUTE", message)


class Router:
    def __init__(self, graph):
        need(type(graph) is dict and set(graph) == {"nodes", "edges"}
             and type(graph["nodes"]) is dict and len(graph["nodes"]) <= 4096
             and type(graph["edges"]) is list and len(graph["edges"]) <= 32768,
             "Expected a bounded active navigation graph.")
        self.nodes = deepcopy(graph["nodes"])
        self._out = defaultdict(list)
        self._in = defaultdict(list)
        self.blocked = frozenset()
        self.generation = 0
        # Integer coordinates at a common exact binary scale. An L1 metric
        # times the minimum eligible cost/distance bounds *any* path including
        # teleports and works without floating-point rounding in heap keys.
        ratios = {}
        scale = 1
        for name, row in self.nodes.items():
            pos = row["center"]
            need(len(pos) == 3 and all(type(v) in (float, int) and abs(v) <= 1e12
                                        and math.isfinite(v) for v in pos),
                 "Invalid navigation node center.")
            ratios[name] = [v.as_integer_ratio() for v in pos]
            scale = max(scale, *(b for _, b in ratios[name]))
        self._xyz = {name: tuple(a * (scale // b) for a, b in parts)
                     for name, parts in ratios.items()}
        self._ratio = {}
        for edge in sorted(deepcopy(graph["edges"]), key=lambda e: (e["src"], e["dst"], e["id"])):
            src, dst, cost = edge["src"], edge["dst"], edge["cost"]
            need(src in self.nodes and dst in self.nodes and type(cost) is int and cost > 0,
                 "Navigation edge must have active endpoints and positive integer cost.")
            self._out[src].append(edge)
            self._in[dst].append(edge)
            distance = self._distance(src, dst)
            if distance:
                for mode in edge["modes"]:
                    previous = self._ratio.get(mode)
                    if previous is None or cost * previous[1] < previous[0] * distance:
                        self._ratio[mode] = cost, distance

    def _distance(self, a, b):
        return sum(abs(x - y) for x, y in zip(self._xyz[a], self._xyz[b]))

    def _mask(self, ids):
        need(type(ids) in (list, tuple, set, frozenset) and len(ids) <= len(self.nodes)
             and all(type(v) is str and v in self.nodes for v in ids)
             and len(set(ids)) == len(ids), "Block masks require distinct active navigation nodes.")
        return frozenset(ids)

    def update_blocked(self, ids):
        after = self._mask(ids)
        added = sorted(after - self.blocked)
        removed = sorted(self.blocked - after)
        changed = bool(added or removed)
        self.generation += changed
        self.blocked = after
        return {"generation": self.generation, "blocked": sorted(after),
                "added": added, "removed": removed, "changed": changed}

    def _status(self, node, mode, mask):
        if node not in self.nodes:
            return "inactive"
        if node in mask:
            return "blocked"
        if mode not in self.nodes[node]["modes"]:
            return "mode"
        return None

    def route(self, src, dst, mode, extra_blocked=()):
        need(type(src) is str and type(dst) is str and mode in MODES,
             "Expected source, destination and an explicit navigation mode.")
        mask = self.blocked | self._mask(extra_blocked)
        result = {"reachable": False, "cost": None, "nodes": [], "waypoints": [],
                  "edges": [], "expanded": 0, "generation": self.generation, "reason": None}
        for label, node in (("source", src), ("destination", dst)):
            status = self._status(node, mode, mask)
            if status:
                result["reason"] = label + "_" + status
                return result
        multiplier, denominator = self._ratio.get(mode, (0, 1))

        def estimate(node):
            return multiplier * self._distance(node, dst) // denominator

        pending = [(estimate(src), 0, src)]
        predecessor = {}
        costs = {src: 0}
        while pending:
            _, cost, node = heappop(pending)
            if cost != costs[node]:
                continue
            result["expanded"] += 1
            if node == dst:
                break
            for edge in self._out[node]:
                nxt = edge["dst"]
                if mode not in edge["modes"] or self._status(nxt, mode, mask):
                    continue
                total = cost + edge["cost"]
                if nxt not in costs or total < costs[nxt]:
                    costs[nxt] = total
                    predecessor[nxt] = edge
                    heappush(pending, (total + estimate(nxt), total, nxt))
        else:
            result["reason"] = "disconnected"
            return result

        edges = []
        node = dst
        while node != src:
            edges.append(predecessor[node])
            node = edges[-1]["src"]
        edges.reverse()
        nodes = [src] + [e["dst"] for e in edges]
        result.update(reachable=True, cost=costs[dst], nodes=nodes, edges=deepcopy(edges),
                      waypoints=self._waypoints(nodes, edges))
        return result

    def _waypoints(self, nodes, edges):
        def point(node):
            return list(self.nodes[node]["center"])

        output = [{"kind": "start", "point": point(nodes[0])}]
        for edge in edges:
            if edge["kind"] == "portal":
                output.append({"kind": "portal", "point": list(edge["point"]), "edge": edge["id"]})
            else:
                # Each boundary is explicit even when it coincides with the
                # route endpoint. Clients must not interpolate across this jump.
                output.extend((
                    {"kind": "off_mesh_start", "point": point(edge["src"]), "edge": edge["id"]},
                    {"kind": "off_mesh_end", "point": point(edge["dst"]), "edge": edge["id"]},
                ))
        if edges:
            output.append({"kind": "goal", "point": point(nodes[-1])})
        return output

    def flow(self, goal, mode):
        need(type(goal) is str and mode in MODES, "Expected a goal and an explicit navigation mode.")
        status = self._status(goal, mode, self.blocked)
        result = {"goal": goal, "mode": mode, "steps": {}, "costs": {}, "expanded": 0,
                  "generation": self.generation, "reason": "goal_" + status if status else None}
        if status:
            return result
        costs = {goal: 0}
        steps = {goal: None}
        pending = [(0, goal)]
        while pending:
            cost, node = heappop(pending)
            if cost != costs[node]:
                continue
            result["expanded"] += 1
            for edge in self._in[node]:
                previous = edge["src"]
                if mode not in edge["modes"] or self._status(previous, mode, self.blocked):
                    continue
                total = cost + edge["cost"]
                if previous not in costs or total < costs[previous]:
                    costs[previous] = total
                    steps[previous] = node
                    heappush(pending, (total, previous))
                elif total == costs[previous] and node < steps[previous]:
                    steps[previous] = node
        result["steps"] = dict(sorted(steps.items()))
        result["costs"] = dict(sorted(costs.items()))
        return result
