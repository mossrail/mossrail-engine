"""Deterministic checks for weighted rewards, affordability and schema."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_design_economy import sample, validate
from mossrail_document import Fault


class Draws:
    def __init__(self, *draws):
        self.draws = list(draws)

    def randrange(self, stop):
        expected, value = self.draws.pop(0)
        assert stop == expected
        assert 0 <= value < stop
        return value


def economy():
    return {"starting_money": 10,
            "purchases": [{"id": "gear", "price": 12, "probability_ppm": 500_000},
                          {"id": "food", "price": 6, "probability_ppm": 1_000_000}],
            "rewards": [{"id": "small", "amount": 5, "weight": 1},
                        {"id": "large", "amount": 15, "weight": 2}]}


class TestEconomy(unittest.TestCase):
    def test_victory_weight_scaled_and_purchased_in_order(self):
        rng = Draws((3, 1), (1_000_000, 499_999))
        self.assertEqual(sample(validate(economy()), rng, 50, True), (5, 7))
        self.assertEqual(rng.draws, [])

    def test_affordability_and_no_reward_on_loss(self):
        rng = Draws((1_000_000, 999_999))
        self.assertEqual(sample(validate(economy()), rng, 100, False), (4, 0))
        self.assertEqual(rng.draws, [])

    def test_probability_boundary_and_reward_first_bucket(self):
        rng = Draws((3, 0), (1_000_000, 500_000), (1_000_000, 0))
        self.assertEqual(sample(validate(economy()), rng, 100, True), (9, 5))
        self.assertEqual(rng.draws, [])

    def test_schema_rejects_wrong_shape_duplicate_and_bad_bounds(self):
        doc = economy()
        bad = [{"starting_money": 1}, {**doc, "starting_money": True},
               {**doc, "rewards": []}, {**doc, "purchases": doc["purchases"] * 17}]
        for key, field, value in (("rewards", "weight", 0),
                                  ("rewards", "amount", -1),
                                  ("purchases", "probability_ppm", 1_000_001),
                                  ("purchases", "price", 1.5),
                                  ("purchases", "id", doc["purchases"][1]["id"])):
            changed = copy.deepcopy(doc)
            changed[key][0][field] = value
            bad.append(changed)
        for row in bad:
            with self.subTest(row=row), self.assertRaises(Fault) as caught:
                validate(row)
            self.assertEqual(caught.exception.data["code"], "MR_DESIGN_SCHEMA")
        valid = validate({**doc, "purchases": []})
        valid["rewards"][0]["weight"] += 1
        self.assertEqual(doc["rewards"][0]["weight"], 1)


if __name__ == "__main__":
    unittest.main()
