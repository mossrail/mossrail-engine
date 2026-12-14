"""Exercise approved graph lowering via real offline Mesa ES 300 compile/link."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
from mossrail_visual_profile_shader import compile_shader


def gradient():
    return {"inputs": {"uv_x": "number", "uv_y": "number"},
            "nodes": [{"id": "u", "op": "input", "name": "uv_x"},
                      {"id": "v", "op": "input", "name": "uv_y"},
                      {"id": "half", "op": "const", "value": 0.5},
                      {"id": "one", "op": "const", "value": 1},
                      {"id": "gain", "op": "call", "name": "scale", "args": ["u", "half"]},
                      {"id": "b", "op": "add", "args": ["gain", "v"]}],
            "outputs": {"r": "u", "g": "v", "b": "b", "a": "one"},
            "subgraphs": {"scale": {"params": ["a", "b"],
                                    "nodes": [{"id": "x", "op": "input", "name": "a"},
                                              {"id": "y", "op": "input", "name": "b"},
                                              {"id": "out", "op": "mul", "args": ["x", "y"]}],
                                    "result": "out"}}}


class Shader(unittest.TestCase):
    def test_dynamic_gradient_compiles_and_links(self):
        with tempfile.TemporaryDirectory() as folder:
            result = compile_shader(gradient(), folder)
            self.assertTrue(result["check"]["ok"])
            self.assertTrue(result["check"]["link"]["ok"])
            source = (Path(folder) / result["fragment"]).read_text()
            self.assertIn("mr_uv.x", source)
            self.assertIn("mr_uv.y", source)
            self.assertIn(" * ", source)
            self.assertIn(" + ", source)
            self.assertEqual(result["fragment_sha256"], result["check"]["sources"]["fragment"]["sha256"])

    def test_invalid_graphs_never_reach_stage_write(self):
        for change in ("recursive", "unapproved_input", "wrong_type", "foreign_field"):
            graph = gradient()
            if change == "recursive":
                graph["nodes"][-1]["args"] = ["b", "v"]
            elif change == "unapproved_input":
                graph["inputs"]["texture"] = "number"
            elif change == "wrong_type":
                graph["nodes"][2]["value"] = True
            else:
                graph["nodes"][0]["name"] = "uv_x\nextern"
            with self.subTest(change=change), tempfile.TemporaryDirectory() as folder:
                with self.assertRaises(Fault) as caught:
                    compile_shader(graph, folder)
                self.assertEqual(caught.exception.data["code"], "MR_PROFILE_SHADER")
                self.assertEqual(list(Path(folder).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
