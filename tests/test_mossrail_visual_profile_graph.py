#!/usr/bin/env python3
"""Verify typed declarative profile graphs, nested calls and evaluation limits."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
from mossrail_document import Fault
from mossrail_visual_profile_graph import evaluate


def node(node_id, opcode, **kwargs):
    return {"id": node_id, "op": opcode, **kwargs}


def graph(nodes, outputs, *, inputs=None, subgraphs=None):
    return {"inputs": inputs or {}, "nodes": nodes, "outputs": outputs, "subgraphs": subgraphs or {}}


class ProfileGraph(unittest.TestCase):
    def fault(self, definition, bindings, message):
        with self.assertRaises(Fault) as result:
            evaluate(definition, bindings)
        self.assertEqual(result.exception.data["code"], "MR_PROFILE_GRAPH")
        self.assertIn(message, str(result.exception))

    def test_arithmetic_boolean_profiles_with_call_and_repeat(self):
        sub = {"params": ["rate", "level"], "nodes": [
            node("a", "input", name="rate"), node("b", "input", name="level"),
            node("compute", "repeat-add", args=["b","a"], count=3)],
            "result": "compute"}
        definition = graph([
            node("n", "input", name="base"), node("b", "input", name="enabled"),
            node("one", "const", value=1), node("two", "const", value=2),
            node("zero", "const", value=0), node("computed", "call", name="profile_step", args=["one","n"]),
            node("scaled", "mul", args=["computed","two"]), node("back", "div", args=["scaled","two"]),
            node("half", "sub", args=["back","two"]), node("final", "add", args=["half","two"]),
            node("bounded", "clamp", args=["final","zero","two"]),
            node("guard", "lt", args=["n","two"]), node("eq", "eq", args=["back","final"]),
            node("enabled_guard", "and", args=["b","guard"]),
            node("disable", "not", args=["eq"]),
            node("use_computed", "or", args=["enabled_guard","disable"]),
            node("selected", "select", args=["use_computed","final","bounded"]),
        ], {"selected": "selected", "validated": "eq"},
            inputs={"base":"number","enabled":"bool"}, subgraphs={"profile_step": sub})
        before = deepcopy(definition)
        true = evaluate(definition, {"base": 1, "enabled": True})
        false = evaluate(definition, {"base": 1, "enabled": False})
        self.assertEqual(true["outputs"], {"selected": 4.0, "validated": True})
        self.assertEqual(false["outputs"], {"selected": 2.0, "validated": True})
        self.assertEqual([x for x in true["trace"] if x["op"]=="repeat-add"], [
            {"id":"compute", "type":"number", "value":4.0, "scope":"root/computed:profile_step", "op":"repeat-add"}
        ])
        reordered = {**definition, "nodes": list(reversed(definition["nodes"]))}
        self.assertEqual(evaluate(reordered, {"base":1,"enabled":True}), true)
        self.assertEqual(definition, before)

    def test_cycle_and_recursion_and_missing_edges(self):
        self.fault(graph([node("a","not",args=["a"])], {"x":"a"}), {}, "cycle")
        self.fault(graph([node("a","not",args=["lost"])], {"x":"a"}), {}, "missing")
        recursion = {"a":{"params":[], "nodes":[node("s","call",name="b",args=[])],"result":"s"},
                     "b":{"params":[], "nodes":[node("s","call",name="a",args=[])],"result":"s"}}
        self.fault(graph([node("unused","const",value=True)], {"x":"unused"}, subgraphs=recursion), {}, "cycle")

    def test_finite_and_type_proofs_even_if_inactive_branch(self):
        bad_input = graph([node("x","input",name="b")], {"x":"x"}, inputs={"b":"bool"})
        self.fault(bad_input, {"b": 1}, "Binding type")
        self.fault(bad_input, {}, "Bindings")
        def bin_op(op, a, b):
            return graph([node("one","const",value=a), node("two","const",value=b),
                          node("value",op,args=["one","two"])], {"x":"value"})
        self.fault(bin_op("mul", 1e308, 2), {}, "finite")
        self.fault(bin_op("add", True, 1), {}, "numeric")
        self.fault(bin_op("eq", True, 1), {}, "share")
        risky = bin_op("div", 1, 0)
        risky["nodes"].extend([node("decision","const",value=True),
                               node("select","select",args=["decision","one","value"])])
        risky["outputs"]["x"]="select"
        self.fault(risky, {}, "zero")

    def test_repeat_limits_and_global_call_budget(self):
        self.fault(graph([node("one","const",value=1),
                          node("repeat","repeat-add",args=["one","one"],count=33)], {"x":"repeat"}), {}, "0 to 32")
        scopes = {}
        for i in range(13):
            nodes = [node("a","const",value=1)] if i == 0 else [
                node("a","call",name=f"s{i-1}",args=[]), node("b","call",name=f"s{i-1}",args=[]),
                node("out","add",args=["a","b"])]
            scopes[f"s{i}"] = {"params":[], "nodes":nodes, "result":"a" if i == 0 else "out"}
        definition = graph([node("call","call",name="s12",args=[])], {"x":"call"}, subgraphs=scopes)
        self.fault(definition, {}, "work budget")


if __name__ == "__main__":
    unittest.main()
