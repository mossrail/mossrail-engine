#!/usr/bin/env python3
"""Black-box checks for the script CLI and an independent arithmetic oracle."""
import copy
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools/mossrail_visual_script.py"
FIXTURE = ROOT / "fixtures/visual-script"
SPEC = FIXTURE / "harvest.json"
INPUTS = FIXTURE / "harvest-inputs.json"

sys.path.insert(0, str(TOOL.parent))
from mossrail_visual_script import Graph, GraphError  # noqa: E402


class CliTest(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads(SPEC.read_text())
        self.inputs = json.loads(INPUTS.read_text())
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def write(self, name, value):
        path = Path(self.temp.name, name)
        path.write_text(json.dumps(value), encoding="utf-8")
        return path

    def call(self, *argv, status=0):
        proc = subprocess.run([sys.executable, str(TOOL), *map(str, argv)],
                              cwd=ROOT, text=True, capture_output=True, timeout=4)
        self.assertEqual(proc.returncode, status, proc.stdout + proc.stderr)
        self.assertEqual(proc.stderr, "")
        body = json.loads(proc.stdout)
        self.assertEqual(body["ok"], status == 0)
        return body.get("result", body.get("diagnostic"))

    def test_cli_loop_typed_output_and_exact_trace(self):
        seen = self.call("inspect", SPEC)
        self.assertEqual(seen["events"]["harvest"]["cycle_entries"], ["has_more"])
        value = self.call("run", SPEC, INPUTS, "--trace", 32)
        self.assertEqual(value, self.call("run", SPEC, INPUTS, "--trace", 32))
        self.assertEqual(value["state"], dict(left=0, opened=True, seeds=6))
        self.assertEqual(value["signals"], [dict(event_index=1, signal="door_opened",
                                                payload=dict(cause="ipê", total_seeds=5))])
        self.assertEqual(value["trace_omitted"], 0)
        self.assertEqual(value["steps"], 32)
        self.assertEqual([row["step"] for row in value["trace"]], list(range(1, 33)))
        self.assertEqual(value["trace"][0]["after"], 2)
        self.assertEqual(value["trace"][8]["next"], "done")

    def test_order_insensitive_revision_and_structural_diff(self):
        reorder = dict(reversed(list(self.spec.items())))
        self.assertEqual(self.call("diff", SPEC, self.write("reorder", reorder))["changes"], [])
        self.spec["variables"]["opened"]["initial"] = True
        changed = self.call("diff", SPEC, self.write("variant", self.spec))
        self.assertNotEqual(changed["before_revision"], changed["after_revision"])
        self.assertEqual(changed["changes"], [{"op": "replace", "location": "/variables/opened/initial",
                                               "before": False, "after": True}])

    def test_validation_diagnostics(self):
        for tweak, expected in [
            (lambda n: n["has_more"].update(condition={"const": 1}), "GRAPH_TYPE"),
            (lambda n: n["has_more"].update(then="unlisted"), "GRAPH_REFERENCE"),
            (lambda n: n.update(ghost={"op": "stop"}), "GRAPH_UNREACHABLE"),
            (lambda n: n["done"].update(op="exec"), "GRAPH_OPCODE"),
            (lambda n: n["done"].update(op="jump", next="done"), "GRAPH_NO_EXIT"),
            (lambda n: n["notify"].update(payload={"cause": {"arg": "plant"}}), "GRAPH_SCHEMA"),
        ]:
            spec = copy.deepcopy(self.spec)
            tweak(spec["events"]["harvest"]["nodes"])
            self.assertEqual(self.call("inspect", self.write("bad", spec), status=2)["code"], expected)

    def test_duplicate_keys_and_file_bounds(self):
        p = Path(self.temp.name, "duplicate")
        p.write_text('{"schema":1,"schema":1}')
        self.assertEqual(self.call("inspect", p, status=2)["code"], "GRAPH_INPUT")
        p.write_text(" " * (256*1024+1))
        self.assertEqual(self.call("inspect", p, status=2)["code"], "GRAPH_LIMIT")

    def test_transaction_budget_and_range(self):
        graph = Graph(self.spec)
        state = dict(left=0, opened=False, seeds=2**31-1)
        state_path = self.write("state", state)
        self.assertEqual(self.call("run", SPEC, INPUTS, "--state", state_path, status=2)["code"],
                         "GRAPH_RANGE")
        self.assertEqual(self.call("run", SPEC, INPUTS, "--max-steps", 4, status=2)["node"],
                         "has_more")
        with self.assertRaises(GraphError):
            graph.run(self.inputs, state=state)
        self.assertEqual(state, dict(left=0, opened=False, seeds=2**31-1))
        self.assertEqual(json.loads(state_path.read_text()), state)

    def test_input_types_and_trace_truncation(self):
        self.inputs[0]["args"]["count"] = True
        wrong = self.call("run", SPEC, self.write("wrong", self.inputs), status=2)
        self.assertEqual((wrong["code"], wrong["location"]), ("GRAPH_TYPE", "/inputs/0/args/count"))
        truncated = self.call("run", SPEC, INPUTS, "--trace", 3)
        self.assertEqual(len(truncated["trace"]), 3)
        self.assertEqual(truncated["trace_omitted"], 29)

    def test_random_campaign_against_independent_oracle(self):
        rng = random.Random(20261212)
        graph = Graph(self.spec)
        for _ in range(100):
            counts = rng.choices(range(9), k=12)
            seen = 0
            first = None
            for i, value in enumerate(counts):
                seen += value
                if seen >= 4 and first is None:
                    first = [dict(event_index=i, signal="door_opened",
                                  payload=dict(cause=f"plant{i}", total_seeds=seen))]
            batch = [dict(event="harvest", args=dict(count=c, plant=f"plant{i}"))
                     for i, c in enumerate(counts)]
            result = graph.run(batch)
            self.assertEqual(result["state"], dict(left=0, opened=first is not None, seeds=sum(counts)))
            self.assertEqual(result["signals"], first or [])


class PublicEntryPointTests(unittest.TestCase):
    def test_scoped_wrapper(self):
        root = Path(__file__).resolve().parents[1]
        args = [str(root / "mossrail"), "--workspace", str(root), "visual-script", "run",
                "fixtures/visual-script/harvest.json", "fixtures/visual-script/harvest-inputs.json",
                "--trace", "2"]
        result = subprocess.run(args, text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        trace = json.loads(result.stdout)["result"]
        self.assertEqual(trace["steps"], 32)
        self.assertEqual(len(trace["trace"]), 2)
        args[-4] = "../harvest.json"
        debug = subprocess.run(args, text=True, capture_output=True, timeout=10)
        self.assertEqual(debug.returncode, 2)
        self.assertEqual(json.loads(debug.stderr)["diagnostics"][0]["code"], "MR_PATH")


if __name__ == "__main__":
    unittest.main()
