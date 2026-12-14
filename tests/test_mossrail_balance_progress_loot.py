#!/usr/bin/env python3
"""Deterministic rank and weighted design-loot experiment checks."""
from pathlib import Path
from random import Random
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import mossrail_balance_loot as loot
import mossrail_balance_progress as progress
from mossrail_document import Fault


RANKS = {"rank_xp": [0, 10, 25], "win_xp": [10, 5], "loss_xp": [0, 2], "round_limit": 4}
DROPS = {"entries": [{"id": "common", "weight": 3}, {"id": "rare", "weight": 2},
                     {"id": "cache", "weight": 5}]}


class Draw:
    def __init__(self, value):
        self.value = value

    def randrange(self, total):
        assert total == 10
        return self.value


class BalanceDataTest(unittest.TestCase):
    def test_exact_rank_thresholds_rewards_and_censored_failure(self):
        model = progress.validate(RANKS)
        self.assertEqual([progress.rank(model, xp) for xp in (0, 9, 10, 24, 25, 100)], [1, 1, 2, 2, 3, 3])
        self.assertEqual(progress.award(model, 1, False), 0)
        self.assertEqual(progress.award(model, 2, False), 2)
        self.assertEqual(progress.award(model, 2, True), 15)
        self.assertEqual(progress.award(model, 3, True), 20)
        xp = 0
        for _ in range(model["round_limit"]):
            xp += progress.award(model, progress.rank(model, xp), False)
        self.assertFalse(progress.goal(model, xp), "Do not invent a completion at the round limit.")
        self.assertTrue(progress.goal(model, 25))
        self.assertTrue(progress.goal(progress.validate({**RANKS, "rank_xp": [0]}), 0))
        model["rank_xp"].append(50)
        self.assertEqual(RANKS["rank_xp"], [0, 10, 25])

    def test_progression_rejects_invalid_shape_threshold_award_and_cap(self):
        for patch in ({"rank_xp": [1]}, {"rank_xp": [0, 0]}, {"rank_xp": [0, 10, 9]},
                      {"rank_xp": [0, 1_000_001]}, {"rank_xp": list(range(33))},
                      {"win_xp": [True, 1]}, {"loss_xp": [0, 1_000_000]},
                      {"round_limit": 0}, {"round_limit": 65}, {"extra": "invalid"}):
            with self.assertRaises(Fault) as err:
                progress.validate({**RANKS, **patch})
            self.assertEqual(err.exception.data["code"], "MR_BALANCE_PROGRESS")
        model = progress.validate(RANKS)
        for rank, won in ((0, True), (4, True), (1, 1)):
            with self.assertRaises(Fault):
                progress.award(model, rank, won)
        with self.assertRaises(Fault):
            progress.rank(model, True)

    def test_weighted_half_open_bins_theoretical_rationals_and_replay(self):
        model = loot.validate(DROPS)
        self.assertEqual(loot.expected(model), {
            "common": {"numerator": 3, "denominator": 10},
            "rare": {"numerator": 1, "denominator": 5},
            "cache": {"numerator": 1, "denominator": 2},
        })
        counts = [loot.sample(model, Draw(value)) for value in range(10)]
        self.assertEqual(counts, ["common"] * 3 + ["rare"] * 2 + ["cache"] * 5)
        left = Random(391)
        right = Random(391)
        self.assertEqual([loot.sample(model, left) for _ in range(30)],
                         [loot.sample(model, right) for _ in range(30)])
        model["entries"][0]["weight"] = 700
        self.assertEqual(DROPS["entries"][0]["weight"], 3)

    def test_invalid_loot_controls_and_bad_draw_rejected(self):
        cases = [{}, {"entries": []}, {"entries": DROPS["entries"] * 2},
                 {"entries": [{"id": "a", "weight": False}]}, {"entries": [{"id": "a", "weight": 0}]},
                 {"entries": [{"id": "a", "weight": 1_000_001}]}, {"entries": [{"id": "a", "weight": 1, "color": 2}]}]
        for value in cases:
            with self.assertRaises(Fault) as denied:
                loot.validate(value)
            self.assertEqual(denied.exception.data["code"], "MR_BALANCE_LOOT")
        for value in (-1, 10, False):
            with self.assertRaises(Fault):
                loot.sample(loot.validate(DROPS), Draw(value))


if __name__ == "__main__":
    unittest.main()
