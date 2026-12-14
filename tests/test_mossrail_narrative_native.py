#!/usr/bin/env python3
"""Replay the same portable quest profile over actual native Scene events."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else ROOT / "build/engine"
TOOL = ROOT / "tools/mossrail_narrative_native.cjs"
PROFILE = ROOT / "fixtures/narrative-portable/ronda.json"
ACTIONS = ROOT / "fixtures/narrative-portable/actions.json"
PROJECT = ROOT / "demos/portable/ronda-neon"


class NarrativeNativeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scope = tempfile.TemporaryDirectory(prefix="mossrail-narrative-native-")
        cls.addClassCleanup(scope.cleanup)
        cls.work = Path(scope.name)
        step = subprocess.run([str(ENGINE), "--project", str(PROJECT), "--input", str(PROJECT / "input.json"),
                               "--headless", "1", "--frames", "200", "--out", str(cls.work / "replay")],
                              capture_output=True, timeout=25)
        if step.returncode != 0:
            raise AssertionError(step.stderr)
        cls.telemetry = cls.work / "replay" / "telemetry.json"

    def invoke(self, *args, failure=None):
        result = subprocess.run(["node", str(TOOL), *map(str, args)], capture_output=True, timeout=12)
        if failure:
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertFalse(result.stdout)
            self.assertEqual(json.loads(result.stderr)["diagnostics"][0]["code"], failure)
            return None
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(result.stderr)
        return json.loads(result.stdout)

    def write(self, filename, value):
        output = self.work / filename
        output.write_text(json.dumps(value), encoding="utf-8")
        return output

    def test_actual_native_events_finish_selected_main_side_and_optional_routes(self):
        self.assertEqual(self.invoke("validate", PROFILE),
                         {"schema": "mossrail.narrative-native-validation/v1", "valid": True})
        before = [source.read_bytes() for source in (PROFILE, ACTIONS, self.telemetry)]
        telemetry = json.loads(before[-1])
        self.assertIn({"type": "interact", "actor": "keeper"}, telemetry["frames"][19]["events"])
        self.assertIn({"type": "goal"}, telemetry["frames"][178]["events"])
        a = self.invoke("replay", PROFILE, self.telemetry, ACTIONS)
        self.assertEqual(self.invoke("replay", PROFILE, self.telemetry, ACTIONS), a)
        self.assertEqual((a["frames_observed"], a["actions_applied"]), (200, 4))
        self.assertEqual(a["inspection"]["state"]["variables"],
                         {"follow": True, "reputation": 3, "trust": 3, "marks": 12})
        self.assertEqual({key: value["status"] for key, value in a["inspection"]["state"]["quests"].items()},
                         {"patrol": "complete", "watch": "complete", "archive": "complete"})
        self.assertEqual({row["frame"] for row in a["inspection"]["receipts"] if row["source"] == "user"},
                         {19, 20, 21, 179})
        self.assertIsNone(a["inspection"]["fault"])
        self.assertEqual([source.read_bytes() for source in (PROFILE, ACTIONS, self.telemetry)], before)

    def test_declining_uses_same_native_goal_but_does_not_complete_authored_quest(self):
        alternate = self.write("decline.json", [
            {"frame": 19, "action": {"type": "choose", "choice": "decline"}},
            {"frame": 21, "action": {"type": "close_dialogue"}},
        ])
        result = self.invoke("replay", PROFILE, self.telemetry, alternate)
        state = result["inspection"]["state"]
        self.assertEqual(state["variables"], {"follow": False, "reputation": 0, "trust": -1, "marks": 0})
        self.assertNotEqual(state["quests"]["patrol"]["status"], "complete")
        self.assertNotIn("archive", state["quests"])
        self.assertEqual(result["actions_applied"], 2)

    def test_reject_wrong_action_wrong_frame_gap_links_and_duplicate_json(self):
        wrong_order = self.write("wrong-order.json", [
            {"frame": 19, "action": {"type": "choose", "choice": "follow-lights"}},
            {"frame": 18, "action": {"type": "close_dialogue"}},
        ])
        wrong_action = self.write("wrong-action.json", [
            {"frame": 18, "action": {"type": "choose", "choice": "follow-lights"}},
        ])
        extra = self.write("extra.json", [
            {"frame": 19, "action": {"type": "choose", "choice": "follow-lights", "command": "disallowed"}},
        ])
        for path in (wrong_order, wrong_action, extra):
            self.invoke("replay", PROFILE, self.telemetry, path, failure="MR_NARRATIVE_ACTION")
        telemetry = json.loads(self.telemetry.read_bytes())
        telemetry["frames"][21]["frame"] = 22
        gap = self.write("gap.json", telemetry)
        self.invoke("replay", PROFILE, gap, ACTIONS, failure="MR_NARRATIVE_TELEMETRY")
        alias = self.work / "linked-profile.json"
        alias.symlink_to(PROFILE)
        self.invoke("validate", alias, failure="MR_NARRATIVE_INPUT")
        local = self.work / "subdirectory"
        local.mkdir()
        (local / "profile.json").write_bytes(PROFILE.read_bytes())
        parent_alias = self.work / "linked-parent"
        parent_alias.symlink_to(local)
        self.invoke("validate", parent_alias / "profile.json", failure="MR_NARRATIVE_INPUT")
        duplicate = self.work / "duplicate.json"
        duplicate.write_text(r'{"version": 1, "versio\u006e": 1}')
        self.invoke("validate", duplicate, failure="MR_NARRATIVE_INPUT")


if __name__ == "__main__":
    unittest.main()
