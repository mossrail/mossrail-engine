"""Strong invariants for deterministic market/crafting transactions."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_balance_market import cycle, make_state, validate
from mossrail_document import Fault


def market():
    return {"starting_money": 10, "win_reward": 3, "loss_reward": 1,
            "prices": [{"id": "ore", "buy": 5, "sell": 2}, {"id": "bar", "buy": 20, "sell": 9}],
            "recipes": [{"id": "smelt", "price": 3, "inputs": {"ore": 2}, "output": {"bar": 1}}]}


class Market(unittest.TestCase):
    def test_shortfalls_and_recipe_fee_are_one_affordable_decision(self):
        model = validate(market())
        state = make_state(model)
        # With insufficient funds, no partial purchases or fee are charged.
        state["wallet"] = 2
        self.assertIs(cycle(model, state, "ore", {"craft": "smelt", "auto_buy": True}, None, False), state)
        self.assertEqual(state, {"wallet": 3, "items": {"ore": 1}, "crafted": 0, "spend": 0})
        self.assertEqual(cycle(model, state, "ore", {"craft": "smelt", "auto_buy": True}, None, False),
                         {"wallet": 1, "items": {"bar": 1}, "crafted": 1, "spend": 3})
        state = make_state(model)
        cycle(model, state, "ore", {"craft": "smelt", "auto_buy": True}, None, True)
        self.assertEqual(state, {"wallet": 5, "items": {"bar": 1}, "crafted": 1, "spend": 8})

    def test_opt_in_sale_only_current_received_unit(self):
        model = validate(market())
        state = make_state(model)
        no_sale = {"craft": None, "auto_buy": False}
        sell = {**no_sale, "sell_loot": True}
        cycle(model, state, "ore", no_sale, None, False)
        cycle(model, state, "ore", sell, None, False)
        cycle(model, state, None, sell, None, False)
        self.assertEqual(state, {"wallet": 15, "items": {"ore": 1}, "crafted": 0, "spend": 0})

    def test_crafting_once_and_no_implicit_buy(self):
        model = validate(market())
        state = make_state(model)
        cycle(model, state, "ore", {"craft": "smelt", "auto_buy": False}, None, True)
        self.assertEqual(state["spend"], 0)
        state["items"]["ore"] = 9
        cycle(model, state, None, {"craft": "smelt", "auto_buy": False}, None, True)
        self.assertEqual(state["items"], {"ore": 7, "bar": 1})
        self.assertEqual(state["crafted"], 1)

    def test_rejects_invalid_prices_references_and_indirect_cycles(self):
        base = market()
        self.assertEqual(validate(base), base)
        wrong_price = deepcopy(base)
        wrong_price["prices"][0]["sell"] = 6
        duplicate = deepcopy(base)
        duplicate["prices"].append(duplicate["prices"][0])
        unknown = deepcopy(base)
        unknown["recipes"][0]["inputs"] = {"wire": 1}
        indirect = deepcopy(base)
        indirect["recipes"].append({"id": "break", "price": 0, "inputs": {"bar": 1}, "output": {"ore": 2}})
        direct = deepcopy(base)
        direct["recipes"][0]["output"] = {"ore": 2}
        for value in (wrong_price, duplicate, unknown, indirect, direct, {**base, "starting_money": -1}):
            with self.assertRaises(Fault) as caught:
                validate(value)
            self.assertEqual(caught.exception.data["code"], "MR_BALANCE_MARKET")


if __name__ == "__main__":
    unittest.main()
