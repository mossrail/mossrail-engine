"""Independent GOAP minimum-cost oracles and CLI validation."""
from __future__ import annotations

import importlib.util
import itertools
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools/game_goap.py"
spec = importlib.util.spec_from_file_location("mossrail_goap_runtime", SCRIPT)
runtime = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = runtime
spec.loader.exec_module(runtime)
GoapError, apply_action, compile_domain, plan = (
    runtime.GoapError, runtime.apply_action, runtime.compile_domain, runtime.plan)


def action(aid, cost, requires, effects):
    return dict(id=aid, cost=cost, requires=requires, effects=effects)


def domain(facts, actions):
    return dict(version=1, facts=facts, actions=actions)


def oracle(source, initial, goal):
    """Enumerate tiny truth tables and relax edges (no planner internals)."""
    facts = source["facts"]
    states = [dict(zip(facts, row)) for row in itertools.product([False, True], repeat=len(facts))]
    key = lambda state: tuple(state.get(k, False) for k in facts)
    scores = {key(initial): (0, 0)}
    for _ in range(len(states)):
        before = scores.copy()
        for state in states:
            origin = key(state)
            if origin not in before:
                continue
            for step in source["actions"]:
                if not all(state[k] is v for k, v in step["requires"].items()):
                    continue
                dest = key({**state, **step["effects"]})
                cand = before[origin][0]+step["cost"], before[origin][1]+1
                scores[dest] = min(scores.get(dest, cand), cand)
        if scores == before:
            break
    candidates = [scores[key(s)] for s in states
                  if key(s) in scores and all(s[k] is v for k, v in goal.items())]
    return min(candidates) if candidates else None


SCOUT = domain(["at_gate", "has_key", "gate_open", "reported", "alert"],
    [action("force_gate", 30, {}, {"gate_open": True}),
     action("approach", 1, {"alert": False}, {"at_gate": True}),
     action("collect_key", 2, {}, {"has_key": True}),
     action("unlock", 3, {"at_gate": True, "has_key": True}, {"gate_open": True, "has_key": False}),
     action("report", 1, {"gate_open": True}, {"reported": True}),
     action("turn_back", 1, {"at_gate": True}, {"at_gate": False})])


class GoapTest(unittest.TestCase):
    def test_min_cost_with_negative_requirements_and_effects(self):
        d = compile_domain(SCOUT)
        want = {"reported": True, "has_key": False}
        out = plan(d, {}, want)
        self.assertEqual((out["status"], out["cost"]), ("ok", 7))
        self.assertEqual(out["actions"], ["approach", "collect_key", "unlock", "report"])
        state = {}
        for aid in out["actions"]:
            state = apply_action(d, state, aid)["final"]
        self.assertEqual(state, out["final"])
        self.assertEqual(plan(d, {"alert": True}, want)["actions"], ["force_gate", "report"])
        with self.assertRaises(GoapError) as cm:
            apply_action(d, {"alert": True}, "approach")
        self.assertEqual(cm.exception.data["unmet"], {"alert": False})
        self.assertEqual(cm.exception.data["code"], "GOAP_PRECONDITION")

    def test_deterministic_order_fewer_steps(self):
        data = domain(["goal", "ready"], [
            action("last", 2, {"ready": True}, {"goal": True}),
            action("start", 1, {}, {"ready": True}),
            action("x_direct", 3, {}, {"goal": True}),
            action("w_direct", 3, {}, {"goal": True})])
        out = plan(compile_domain(data), {}, {"goal": True})
        self.assertEqual(out["actions"], ["w_direct"])
        data["facts"].reverse()
        data["actions"].reverse()
        self.assertEqual(out, plan(compile_domain(data), {}, {"goal": True}))

    def test_proof_and_budget_are_different(self):
        d = compile_domain(SCOUT)
        want = {"reported": True}
        self.assertEqual(plan(d, want, want, max_expansions=0, max_states=1, max_cost=0)["actions"], [])
        for limit, cap in [("expansions", 0), ("states", 1), ("cost", 1)]:
            output = plan(d, {}, want, **{"max_"+limit: cap})
            self.assertEqual((output["status"], output["reason"]), ("limit", limit))
        unreachable = plan(compile_domain(domain(["x"], [])), {}, {"x": True})
        self.assertEqual((unreachable["status"], unreachable["reason"]), ("unreachable", "exhausted"))

    def test_random_oracle(self):
        rng = random.Random(74021)
        facts = ["a", "b", "c", "d"]
        def assignment(p):
            return {f: bool(rng.randrange(2)) for f in facts if rng.random() < p}
        for i in range(300):
            source = domain(facts, [action("step"+str(j), rng.randint(1, 9), assignment(.4),
                      assignment(.5) or {rng.choice(facts): True}) for j in range(rng.randrange(1, 12))])
            start, end = assignment(.6), assignment(.45)
            d = compile_domain(source)
            out = plan(d, start, end)
            expected = oracle(source, start, end)
            if expected is None:
                self.assertEqual(out["status"], "unreachable", i)
            else:
                self.assertEqual((out["cost"], len(out["actions"])), expected, i)
                observed = start
                for aid in out["actions"]:
                    observed = apply_action(d, observed, aid)["final"]
                self.assertTrue(all(observed.get(k, False) is v for k, v in end.items()), i)
                if out["actions"]:
                    self.assertEqual(observed, out["final"])

    def test_invalid(self):
        bad = [
            domain(["x", "x"], []),
            domain(["x"], [action("a", 1, {}, {})]),
            domain(["x"], [action("a", True, {}, {"x": True})]),
            domain(["x"], [action("a", -1, {}, {"x": True})]),
            domain(["x"], [action("a", 1, {"zzz": True}, {"x": True})]),
            domain(["x"], [action("a", 1, {}, {"x": "true"})]),
            domain(["x"], [action("a", 1, {}, {"x": True})]*2),
            domain([], []),
        ]
        for value in bad:
            with self.assertRaises(GoapError):
                compile_domain(value)
        with self.assertRaises(GoapError):
            apply_action(compile_domain(SCOUT), {}, "nonexistent")
        with self.assertRaises(GoapError):
            plan(compile_domain(SCOUT), {"oops": True}, {})

    def test_cli(self):
        def run(op, payload, expected_code, diagnostic=None):
            with tempfile.TemporaryDirectory() as folder:
                p = Path(folder)/"request.json"
                p.write_bytes(payload if isinstance(payload, bytes) else json.dumps(payload).encode())
                done = subprocess.run([sys.executable, SCRIPT, op, p], capture_output=True, timeout=10)
            self.assertEqual(done.returncode, expected_code)
            if diagnostic:
                self.assertFalse(done.stdout)
                self.assertEqual(json.loads(done.stderr)["diagnostics"][0]["code"], diagnostic)
                return None
            self.assertFalse(done.stderr)
            return json.loads(done.stdout)
        result = run("plan", {"domain": SCOUT, "initial": {}, "goal": {"reported": True}}, 0)
        self.assertEqual(result["cost"], 7)
        result = run("apply", {"domain": SCOUT, "world": {"has_key": True, "at_gate": True}, "action": "unlock"}, 0)
        self.assertFalse(result["final"]["has_key"])
        run("apply", {"domain": SCOUT, "world": {}, "action": "unlock"}, 2, "GOAP_PRECONDITION")
        run("plan", b'{"domain":{}, "domain":{}}', 2, "GOAP_JSON")
        run("plan", b'{"domain":NaN}', 2, "GOAP_JSON")
        run("plan", b" "*262145, 2, "GOAP_SIZE")
        if hasattr(os, "mkfifo"):
            with tempfile.TemporaryDirectory() as folder:
                p = Path(folder)/"pipe"
                os.mkfifo(p)
                result = subprocess.run([sys.executable, SCRIPT, "plan", p], capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(json.loads(result.stderr)["diagnostics"][0]["code"], "GOAP_IO")


if __name__ == "__main__":
    unittest.main(verbosity=2)
