#!/usr/bin/env python3
"""Known-path and seeded replay checks for the local battle design model."""
from pathlib import Path
from random import Random
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_design_combat import LIMITS, sample, validate
from mossrail_document import Fault


BATTLE = {"player_hp": 4, "enemy_hp": 4, "player_damage": 2, "enemy_damage": 2,
          "player_hit_ppm": 1_000_000, "enemy_hit_ppm": 1_000_000, "turn_limit": 5,
          "seconds_per_turn": 3}


class Draws:
    def __init__(self, *values):
        self.values = list(values)

    def randrange(self, top):
        assert top == 1_000_000
        return self.values.pop(0)


class BattleTest(unittest.TestCase):
    def test_exact_field_ranges(self):
        self.assertEqual(validate(BATTLE), BATTLE)
        self.assertIsNot(validate(BATTLE), BATTLE)
        for key, (minimum, maximum) in LIMITS.items():
            for value in (minimum, maximum):
                self.assertEqual(validate({**BATTLE, key: value})[key], value)
            for value in (minimum - 1, maximum + 1, True, float(minimum)):
                with self.subTest(key=key, value=value), self.assertRaises(Fault) as err:
                    validate({**BATTLE, key: value})
                self.assertEqual(err.exception.data["code"], "MR_DESIGN_SCHEMA")
        for invalid in ([], None, {**BATTLE, "extra": 1},
                        {key: value for key, value in BATTLE.items() if key != "enemy_hp"}):
            with self.assertRaises(Fault):
                validate(invalid)

    def test_first_attack_wins_without_retaliation(self):
        draws = Draws(0, 0, 0)
        self.assertEqual(sample(validate(BATTLE), draws, 100), (True, 2, 6))
        self.assertEqual(draws.values, [])

    def test_difficulty_scales_enemy_and_minimums(self):
        self.assertEqual(sample(validate(BATTLE), Draws(0, 0), 200), (False, 1, 3))
        self.assertEqual(sample(validate(BATTLE), Draws(0), 50), (True, 1, 3))
        weak = {**BATTLE, "player_hp": 1, "enemy_damage": 1, "player_hit_ppm": 0}
        self.assertEqual(sample(validate(weak), Draws(0, 0), 25), (False, 1, 3))
        weak = {**BATTLE, "enemy_hp": 1, "enemy_hit_ppm": 0}
        self.assertEqual(sample(validate(weak), Draws(0), 25), (True, 1, 3))

    def test_ppm_threshold_and_timeout(self):
        exact = {**BATTLE, "player_hit_ppm": 10, "enemy_hit_ppm": 0, "turn_limit": 2}
        draws = Draws(10, 0, 9, 0)
        self.assertEqual(sample(validate(exact), draws, 100), (False, 2, 6))
        self.assertEqual(draws.values, [])
        draws = Draws(9, 0, 9)
        self.assertEqual(sample(validate(exact), draws, 100), (True, 2, 6))

    def test_seed_repeats_a_series_with_wins_and_losses(self):
        mixed = validate({**BATTLE, "player_hit_ppm": 650_000, "enemy_hit_ppm": 600_000})

        def run():
            random = Random(118)
            return [sample(mixed, random, 100) for _ in range(60)]

        results = run()
        self.assertEqual(run(), results)
        self.assertEqual({won for won, _, _ in results}, {True, False})


if __name__ == "__main__":
    unittest.main()
