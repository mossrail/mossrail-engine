#!/usr/bin/env python3
"""Exercise four independently selected read-only NPC decision strategies."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
from mossrail_npc_decision import FLAGS, MODES, choose


BASE = {**dict.fromkeys(FLAGS, False), "hunger": 0, "fatigue": 0}


def run(mode, previous=None, **flags):
    return choose({**BASE, **flags}, previous, {"mode": mode})


class DecisionTest(unittest.TestCase):
    def test_hfsm_makes_real_stateful_transitions_and_recovery_hysteresis(self):
        active = run("hfsm", visible_target=True)
        self.assertEqual(active["state"], "engagement.chase")
        lost = run("hfsm", active["state"])
        self.assertEqual(lost["intent"], "search")
        self.assertEqual(run("hfsm", lost["state"])["intent"], "patrol")
        cover = run("hfsm", threat=True, fatigue=80)
        self.assertEqual(cover["state"], "survival.cover")
        retained = run("hfsm", cover["state"], threat=True, fatigue=65)
        self.assertEqual(retained["intent"], "cover")
        self.assertFalse(retained["debug"]["transition"])
        self.assertEqual(run("hfsm", threat=True, fatigue=65)["intent"], "flee")

    def test_behavior_runs_ordered_sequences_and_short_circuits_guards(self):
        result = run("behavior-tree", scheduled_rest=True, visible_target=True)
        self.assertEqual(result["intent"], "rest")
        self.assertEqual(result["debug"]["tried"], [
            {"sequence": "cover", "failed_guard": "threat"},
            {"sequence": "flee", "failed_guard": "threat"},
            {"sequence": "rest", "failed_guard": None},
        ])
        self.assertEqual(run("behavior-tree", threat=True, visible_target=True)["intent"], "cover")

    def test_utility_competes_on_scores_and_safely_breaks_ties(self):
        result = run("utility", scheduled_rest=True, visible_target=True,
                     need_food=True, hunger=100, fatigue=20)
        self.assertEqual(result["intent"], "forage")
        self.assertEqual(result["debug"]["scores"]["chase"], 90)
        self.assertEqual(result["debug"]["scores"]["forage"], 120)
        self.assertIsNone(result["debug"]["scores"]["flee"])
        self.assertEqual(run("utility", fatigue=25)["intent"], "rest")

    def test_decision_tree_records_bool_branch_path_and_differs_from_other_modes(self):
        result = run("decision-tree", threat=True, heard_target=True)
        self.assertEqual(result["intent"], "form")
        self.assertEqual(result["debug"]["path"], [
            {"flag": "threat", "value": True}, {"flag": "heard_target", "value": True},
        ])
        self.assertEqual(run("hfsm", threat=True, heard_target=True)["intent"], "flee")
        for mode in MODES:
            choice = run(mode)
            self.assertEqual(choice["mode"], mode)
            self.assertEqual(choice["intent"], "patrol")
            self.assertEqual(set(choice), {"state", "mode", "intent", "reason", "debug"})

    def test_strict_policy_state_and_board_fields(self):
        for board, state, policy in (
            ({**BASE, "threat": 0}, None, {"mode": "hfsm"}),
            ({**BASE, "fatigue": float("nan")}, None, {"mode": "utility"}),
            (BASE, "not-a-state", {"mode": "hfsm"}),
            (BASE, None, {"mode": "script"}),
            (BASE, None, {"mode": "hfsm", "command": "extra"}),
        ):
            with self.assertRaises(Fault) as denied:
                choose(board, state, policy)
            self.assertEqual(denied.exception.data["code"], "MR_NPC_SIM_SCHEMA")


if __name__ == "__main__":
    unittest.main()
