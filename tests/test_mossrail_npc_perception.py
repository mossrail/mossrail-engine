#!/usr/bin/env python3
"""Native-aligned LOS, bounded hearing, deterministic relations and memory."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
from mossrail_npc_perception import los, observe


def stim(identifier, x, y, *, kind="neutral", noise=0):
    return {"id":identifier,"at":[x,y],"kind":kind,"noise":noise}


def run(rows, stimuli, *, at=None, tick=0, memory=None, relations=None, vision=9, hearing=9, ttl=2):
    return observe(rows, [0,0] if at is None else at, stimuli, {} if memory is None else memory,
                   tick, vision=vision, hearing=hearing, ttl=ttl,
                   relations={} if relations is None else relations)


class Perception(unittest.TestCase):
    def test_diagonal_pinch_matches_native_rule_and_hearing_ignores_los(self):
        rows = [".#","#."]
        contact = stim("rival",1,1,noise=2)
        self.assertFalse(los(rows,[0,0],[1,1]))
        result = run(rows,[contact])
        self.assertEqual(result["visible"], [])
        self.assertEqual(result["heard"], ["rival"])
        self.assertEqual(result["memory"]["rival"]["sense"], "hearing")
        self.assertTrue(los([".#",".."],[0,0],[1,1]))
        self.assertTrue(los([".#."],[0,0],[1,0]), "destination wall itself is visible")
        self.assertFalse(los([".#."],[0,0],[2,0]), "intermediate wall blocks vision")
        self.assertEqual(run(rows,[contact],hearing=1)["heard"], [])
        self.assertEqual(run(rows,[{**contact,"noise":1}])["heard"], [])

    def test_bias_identifies_hostility_and_ties_do_not_depend_on_input_order(self):
        rows = [".....","....."]
        items = [stim("mild",1,0,kind="threat"), stim("zeta",2,0), stim("alpha",2,0),
                 stim("supply",0,1,kind="supply"), stim("ally",0,1,kind="ally")]
        relations = {"zeta":-20,"alpha":-20,"ally":100}
        result = run(rows, items, relations=relations)
        self.assertEqual(result, run(rows, list(reversed(items)), relations=relations))
        self.assertEqual(result["visible"], ["ally","alpha","mild","supply","zeta"])
        self.assertEqual(result["target"], items[2])
        self.assertEqual(result["threat"], items[2])
        no_hostile = run(rows, items[3:], relations={"ally":100})
        self.assertEqual(no_hostile["target"]["id"], "supply")
        self.assertIsNone(no_hostile["threat"])

    def test_memory_preserves_last_seen_and_expires_without_leaking_current_position(self):
        rows = ["......"]
        first = run(rows,[stim("mover",1,0,noise=1)],tick=10,vision=1,hearing=1)
        self.assertEqual(first["memory"]["mover"], {"id":"mover","at":[1,0],"tick":10,"sense":"both"})
        original = deepcopy(first["memory"])
        far = stim("mover",5,0)
        retained = run(rows,[far],tick=12,memory=first["memory"],vision=1,hearing=1)
        self.assertEqual(retained["memory"], original)
        self.assertIsNone(retained["target"])
        self.assertEqual(first["memory"], original)
        expired = run(rows,[far],tick=13,memory=retained["memory"],vision=1,hearing=1)
        self.assertEqual(expired["memory"], {})

    def test_manhattan_radius_and_negative_or_future_observations(self):
        rows = ["...","...","..."]
        self.assertEqual(run(rows,[stim("far",1,1)],vision=1)["visible"], [])
        self.assertEqual(run(rows,[stim("near",1,1)],vision=2)["visible"], ["near"])
        for call in (
            lambda:run(["..","."], []),
            lambda:run(rows,[stim("item",0,0,noise=True)]),
            lambda:run(rows,[stim("item",0,0),stim("item",1,0)]),
            lambda:run(rows,[],relations={"item":-101}),
            lambda:run(rows,[],tick=1,memory={"item":{"id":"item","at":[0,0],"tick":2,"sense":"vision"}}),
        ):
            with self.assertRaises(Fault) as got:
                call()
            self.assertEqual(got.exception.data["code"], "MR_NPC_SIM_SCHEMA")


if __name__ == "__main__":
    unittest.main()
