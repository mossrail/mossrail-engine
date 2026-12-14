#!/usr/bin/env python3
"""Bounded design rules and fail-closed checks of observed outcomes."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_design_rules import evaluate, validate
from mossrail_document import Fault


def fixture():
    return {
        "mechanics":[{"id":"battle", "summary":"Turnos de combate"}],
        "rules":[{"id":"evasion", "mechanic":"battle", "summary":"A defesa reduz dano"}],
        "objectives":[{"id":"start", "rule":"evasion", "summary":"Primeira vitória"},
                      {"id":"finish", "rule":"evasion", "summary":"Vitória final"}],
        "progression":[{"objective":"start","rank":1,"unlock_xp":0},
                       {"objective":"finish","rank":3,"unlock_xp":0}],
        "difficulty":[{"id":"normal","combat_pct":100,"reward_pct":100}],
        "restrictions":[{"id":"wins","metric":"win_ppm","min":100000,"max":800000},
                        {"id":"time","metric":"seconds_p95","min":0,"max":4}],
    }


class DesignRules(unittest.TestCase):
    def reject(self, edit, code):
        raw = fixture()
        edit(raw)
        with self.assertRaises(Fault) as caught:
            validate(raw)
        self.assertEqual(caught.exception.data["code"], code)

    def test_valid_design_preserves_order_values_and_optional_empty_restrictions(self):
        design = fixture()
        before = deepcopy(design)
        self.assertEqual(validate(design), before)
        self.assertEqual(design, before)
        design["restrictions"] = []
        self.assertEqual(validate(design)["restrictions"], [])

    def test_bad_references_duplicates_and_incomplete_progression(self):
        bad = (
            lambda d: d["rules"][0].update(mechanic="undefined"),
            lambda d: d["objectives"][0].update(rule="undefined"),
            lambda d: d["progression"][0].update(objective="undefined"),
            lambda d: d["objectives"][1].update(id="start"),
            lambda d: d["progression"][1].update(objective="start"),
            lambda d: d["progression"].pop(),
        )
        for edit in bad:
            self.reject(edit, "MR_DESIGN_REFERENCE")

    def test_bad_shapes_domains_and_bounds(self):
        bad = (
            lambda d: d.update(unknown=[]),
            lambda d: d.update(rules=[]),
            lambda d: d.update(difficulty=d["difficulty"] * 129),
            lambda d: d["rules"][0].update(summary="x" * 513),
            lambda d: d["progression"][1].update(rank=1),
            lambda d: d["progression"][0].update(unlock_xp=1),
            lambda d: d["difficulty"][0].update(combat_pct=True),
            lambda d: d["restrictions"][0].update(metric="unknown"),
            lambda d: d["restrictions"][0].update(max=1_000_001),
            lambda d: d["restrictions"][0].update(min=900_000),
        )
        for edit in bad:
            self.reject(edit, "MR_DESIGN_SCHEMA")

    def test_restrictions_are_inclusive_and_never_make_up_missing_observations(self):
        restrictions = validate(fixture())["restrictions"]
        minimum, above = evaluate(restrictions, {"win_ppm":100000, "seconds_p95":4.25})
        self.assertEqual(minimum, {**restrictions[0],"actual":100000,"passed":True})
        self.assertEqual(above, {**restrictions[1],"actual":4.25,"passed":False})
        top, zero = evaluate(restrictions, {"win_ppm":800000, "seconds_p95":0})
        self.assertTrue(top["passed"] and zero["passed"])
        for missing in ({}, {"win_ppm":None}, {"win_ppm":True}, {"win_ppm":float("nan")}):
            self.assertEqual(evaluate(restrictions, missing), [
                {**row,"actual":None,"passed":False} for row in restrictions
            ])


if __name__ == "__main__":
    unittest.main()
