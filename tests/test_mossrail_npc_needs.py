#!/usr/bin/env python3
"""Verify GOAP predictions against explicit game movement and need updates."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
import mossrail_npc_needs as needs
from mossrail_document import Fault


def actor(at=(0, 0), hunger=0, fatigue=0, schedule=None):
    return {"at": list(at), "hunger": hunger, "fatigue": fatigue,
            "schedule": [] if schedule is None else schedule}


def board(*supplies):
    return {"supply_positions": list(supplies)}


class Needs(unittest.TestCase):
    def test_goap_plan_does_not_commit_predicted_supply(self):
        with patch.object(needs.game_goap, "execute", wraps=needs.game_goap.execute) as planner:
            step = needs.prepare(actor(hunger=80), 0, None, board([4, 0]))
            self.assertEqual(planner.call_args.args[0], "plan")
        self.assertEqual(step["activity"], "forage")
        self.assertEqual(step["goap"]["actions"], ["reach_supply", "consume_supply"])
        self.assertFalse(step["goap"]["initial"]["has_supply"])
        self.assertTrue(step["goap"]["final"]["fed"])
        near = needs.commit(step, "forage", [3, 0], [4, 0])
        spoof = needs.commit(step, "forage", [3, 0], [3, 0])
        self.assertEqual((near["hunger"], spoof["hunger"]), (80, 80))
        self.assertIsNone(near["performed"])
        there = needs.commit(step, "forage", [4, 0], [4, 0])
        self.assertEqual((there["hunger"], there["cooldown"], there["performed"]), (35, 4, "consume_supply"))

        next_step = needs.prepare(actor(at=(4, 0), hunger=80), 1, there, board([4, 0]))
        self.assertEqual((next_step["hunger"], next_step["cooldown"]), (38, 3))
        self.assertEqual(needs.commit(next_step, "forage", [4, 0], [4, 0])["hunger"], 38)

    def test_recovery_needs_actual_rest_and_elapsed_time(self):
        tired = actor(hunger=22, fatigue=97)
        step = needs.prepare(tired, 3, None, board())
        self.assertEqual(step["goap"]["actions"], ["rest"])
        self.assertEqual(step["activity"], "rest")
        fake = needs.commit(step, "rest", [1,0], [1,0])
        self.assertEqual((fake["fatigue"], fake["performed"]), (97, None))
        rested = needs.commit(step, "rest", [0,0], None)
        self.assertEqual((rested["fatigue"], rested["performed"]), (75, "rest"))
        after = needs.prepare(tired, 7, rested, board())
        self.assertEqual((after["hunger"], after["fatigue"]), (34, 83))
        self.assertEqual(after["activity_reason"], "fatigue")

    def test_recurring_schedule_and_unavailable_source(self):
        slots = [{"period": 10, "start": 2, "end": 4, "intent": "rest"},
                 {"period": 10, "start": 4, "end": 5, "intent": "patrol"},
                 {"period": 10, "start": 5, "end": 6, "intent": "forage"}]
        for tick, expected in ((2, "rest"), (3, "rest"), (4, "patrol"), (12, "rest"), (14, "patrol")):
            prepared = needs.prepare(actor(schedule=slots), tick, None, board())
            self.assertEqual(prepared["activity"], expected)
            self.assertEqual(prepared["schedule"]["phase"], tick % 10)
        self.assertIsNone(needs.prepare(actor(schedule=slots), 16, None, board())["schedule"])
        unavailable = needs.prepare(actor(hunger=85), 15, None, board())
        self.assertEqual(unavailable["goap"]["status"], "unreachable")
        self.assertEqual(unavailable["goap"]["actions"], [])
        self.assertIsNone(unavailable["activity"])
        scheduled = needs.prepare(actor(schedule=slots), 15, None, board([1,0]))
        self.assertEqual(scheduled["goap"]["actions"], ["reach_supply"])

    def test_invalid_context_does_not_change_carry_state(self):
        for who, tick, prior, world in (
            (actor(schedule=[{"period":2,"start":1,"end":1,"intent":"rest"}]),0,None,board()),
            (actor(),1,{"tick":1,"hunger":5,"fatigue":1,"cooldown":0},board()),
            (actor(),0,None,board([False,0])),
        ):
            with self.subTest(tick=tick), self.assertRaises(Fault) as problem:
                needs.prepare(who,tick,prior,world)
            self.assertEqual(problem.exception.data["code"], "MR_NPC_SIM_SCHEMA")


if __name__ == "__main__":
    unittest.main()
