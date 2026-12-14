#!/usr/bin/env python3
"""Synthetic native replay frames for lifecycle assertions."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
from mossrail_gameplay_lifecycle import evaluate


CHECK = {"kind": "lifecycle", "id": "quest-story", "minimum_goal_frame": 3, "terminal": "victory",
         "defeat_event": "defeat", "progress_events": ["brief", "checkpoint", "reward"],
         "transitions": [{"from": "brief", "to": "checkpoint"}, {"from": "checkpoint", "to": "reward"}],
         "max_event_repeats": [{"type": "reward", "max": 1}], "max_cycle_repeats": 1}


def frame(number, *events, goal=False):
    return {"frame": number, "goal": goal, "events": [{"type": event, "actor": "private-fixture"} for event in events]}


GOOD = (frame(0, "brief"), frame(1, "step"), frame(2, "checkpoint"), frame(3, "reward", goal=True),
        frame(4, goal=True))


class LifecycleTest(unittest.TestCase):
    def test_normal_victory_with_ordered_transitions_and_latched_goal(self):
        result = evaluate(GOOD, CHECK)
        self.assertTrue(result["passed"])
        proof = result["evidence"]
        self.assertEqual(proof["terminal"], "victory")
        self.assertEqual(proof["goal_frame"], 3)
        self.assertEqual(proof["progress_frames"], [0, 2, 3])
        self.assertEqual(proof["transition_frames"], [{"from_frame": 0, "to_frame": 2},
                                                      {"from_frame": 2, "to_frame": 3}])
        self.assertEqual(proof["max_consecutive_progress_cycles"], 1)
        self.assertNotIn("private-fixture", str(proof))

    def test_early_goal_wrong_order_and_conflicting_terminal(self):
        early = evaluate((frame(0, "brief", goal=True), *GOOD[1:]), CHECK)
        self.assertEqual(early["evidence"]["issues"], ["early_goal"])
        bad_order = evaluate((frame(0, "checkpoint"), frame(1, "brief"), *GOOD[3:]), CHECK)
        self.assertEqual(bad_order["evidence"]["issues"], ["progress_order", "transition_order"])
        conflict = evaluate((*GOOD, frame(5, "defeat")), {**CHECK, "terminal": "either"})
        self.assertFalse(conflict["passed"])
        self.assertEqual(conflict["evidence"]["terminal"], "conflict")

    def test_explicit_defeat_and_absent_terminal(self):
        check = {**CHECK, "terminal": "defeat", "progress_events": [], "transitions": [],
                 "max_event_repeats": [], "max_cycle_repeats": 0}
        self.assertTrue(evaluate([frame(0, "defeat")], check)["passed"])
        result = evaluate([frame(0, "step")], {**check, "terminal": "either"})
        self.assertFalse(result["passed"])
        self.assertEqual(result["evidence"]["terminal"], "none")
        self.assertIsNone(result["evidence"]["max_consecutive_progress_cycles"])

    def test_reward_caps_and_full_word_cycle(self):
        twice = [*GOOD, frame(5, "brief", "step", "checkpoint", "reward")]
        evidence = evaluate(twice, CHECK)["evidence"]
        self.assertEqual(evidence["issues"], ["event_repeats", "progress_cycle"])
        self.assertEqual(evidence["max_consecutive_progress_cycles"], 2)
        duplicate_only = [*GOOD, frame(5, "reward")]
        self.assertEqual(evaluate(duplicate_only, CHECK)["evidence"]["issues"], ["event_repeats"])
        separated = [*GOOD, frame(5, "reward", "brief", "checkpoint", "reward")]
        self.assertEqual(evaluate(separated, CHECK)["evidence"]["max_consecutive_progress_cycles"], 1)

    def test_strict_schema(self):
        for patch in ({"minimum_goal_frame": True}, {"max_cycle_repeats": -1},
                      {"defeat_event": []}, {"unknown": 1}, {"transitions": [{"from": "brief"}]},
                      {"max_event_repeats": CHECK["max_event_repeats"] * 2}):
            with self.assertRaises(Fault) as rejected:
                evaluate(GOOD, {**CHECK, **patch})
            self.assertEqual(rejected.exception.data["code"], "MR_GAMEPLAY_SCHEMA")


if __name__ == "__main__":
    unittest.main()
