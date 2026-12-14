"""Native cycle regression against two real Ronda Neon projects."""

import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demos/portable/ronda-neon"
ENGINE = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else ROOT / "build/engine"
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_cycle_runtime import Fault, verify


class NativeCycle(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.root = Path(home.name)
        self.before, self.after = self.root / "before", self.root / "after"
        for target in (self.before, self.after):
            shutil.copytree(DEMO, target)
        for target in (self.before, self.after):
            file = target / "project.json"
            doc = json.loads(file.read_bytes())
            if target == self.before:
                doc["goal"] = [24, 216]
            else:
                doc["actors"][0]["dialogue"] = "THE EAST EXIT IS CLEAR. FOLLOW THE NEON LIGHTS TO THE GATE."
            file.write_text(json.dumps(doc))
        self.recipe = dict(frames=200, visual_frame=60, expected_before_goal=False, expected_after_goal=True)

    def test_measures_goal_and_ui_change_from_native_output(self):
        result = verify(ENGINE, self.before, self.after, self.root, self.recipe)
        self.assertTrue(result["passed"])
        self.assertEqual((False, None), (result["before"]["goal"], result["before"]["first_goal_frame"]))
        self.assertEqual((True, 178), (result["after"]["goal"], result["after"]["first_goal_frame"]))
        self.assertEqual(200, result["after"]["frames"])
        self.assertTrue(result["visual"]["changed"])
        self.assertEqual([320, 180], result["visual"]["resolution"])
        self.assertEqual(60, result["visual"]["frame"])
        with self.assertRaises(Fault):  # No reuse or replacement of an existing output.
            verify(ENGINE, self.before, self.after, self.root, self.recipe)

    def test_expectations_are_not_reported_as_actual_results(self):
        actual = verify(ENGINE, self.before, self.after, self.root, {**self.recipe, "expected_after_goal": False})
        self.assertFalse(actual["passed"])
        self.assertTrue(actual["after"]["goal"])

    def test_linked_inputs_fail_before_output(self):
        source = self.before / "input.json"
        source.unlink()
        source.symlink_to(self.after / "input.json")
        with self.assertRaises(Fault):
            verify(ENGINE, self.before, self.after, self.root, self.recipe)
        self.assertFalse((self.root / "runtime").exists())


if __name__ == "__main__":
    unittest.main()
