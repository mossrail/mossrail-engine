"""Bounded deterministic market and crafting for game-balance simulations."""
from mossrail_access_policy import identifier
from mossrail_document import fail

MAX_ROWS = 32
MAX_COINS = 1_000_000_000
MAX_QUANTITY = 1_000_000


def need(ok, message):
    if not ok:
        fail("MR_BALANCE_MARKET", message)


def integer(value, low=0, high=MAX_COINS):
    return type(value) is int and low <= value <= high


def indexed(rows, required, minimum):
    need(type(rows) is list and minimum <= len(rows) <= MAX_ROWS, "Invalid bounded market list.")
    values = {}
    for row in rows:
        need(type(row) is dict and row.keys() == required and identifier(row["id"])
             and row["id"] not in values, "Malformed or duplicate market ID.")
        values[row["id"]] = row
    return values


def validate(raw):
    """Normalize exact economy prices and check the full crafting dependency DAG."""
    need(type(raw) is dict and raw.keys() == {"starting_money", "win_reward", "loss_reward", "prices", "recipes"}
         and all(integer(raw[key]) for key in ("starting_money", "win_reward", "loss_reward")),
         "Invalid starting money or cycle reward.")
    prices = indexed(raw["prices"], {"id", "buy", "sell"}, 1)
    recipes = indexed(raw["recipes"], {"id", "price", "inputs", "output"}, 0)
    edges = {key: set() for key in prices}
    for item in prices.values():
        need(integer(item["buy"]) and integer(item["sell"], 0, item["buy"]),
             "Market prices must satisfy buy >= sell >= zero.")
    for recipe in recipes.values():
        need(integer(recipe["price"]), "Invalid recipe fee.")
        for field in ("inputs", "output"):
            counts = recipe[field]
            need(type(counts) is dict and 1 <= len(counts) <= MAX_ROWS
                 and all(key in prices and integer(value, 1, MAX_QUANTITY) for key, value in counts.items()),
                 "Recipe quantities must be positive and reference registered items.")
        for ingredient in recipe["inputs"]:
            edges[ingredient].update(recipe["output"])

    done, active = set(), set()

    def visit(item):
        if item in done:
            return
        need(item not in active, "Crafting dependencies contain a direct or indirect cycle.")
        active.add(item)
        for produced in sorted(edges[item]):
            visit(produced)
        active.remove(item)
        done.add(item)

    for key in sorted(edges):
        visit(key)
    return {
        "starting_money": raw["starting_money"], "win_reward": raw["win_reward"],
        "loss_reward": raw["loss_reward"], "prices": [dict(item) for item in prices.values()],
        "recipes": [{**row, "inputs": dict(row["inputs"]), "output": dict(row["output"])}
                    for row in recipes.values()],
    }


def make_state(model):
    return {"wallet": model["starting_money"], "items": {}, "crafted": 0, "spend": 0}


def cycle(model, state, loot_id, strategy, rng, won):
    """Credit this cycle, optionally sell this loot, and attempt at most one craft.

    Shortfall purchases and the recipe fee are one decision: if the full
    cost cannot be covered, neither inventory nor wallet pay for the craft.
    The simulation RNG belongs to upstream loot/combat, not fixed prices.
    """
    prices = {row["id"]: row for row in model["prices"]}
    recipes = {row["id"]: row for row in model["recipes"]}
    need(type(strategy) is dict and "craft" in strategy and type(strategy.get("auto_buy")) is bool
         and type(strategy.get("sell_loot", False)) is bool and type(won) is bool
         and (loot_id is None or type(loot_id) is str and loot_id in prices),
         "Invalid cycle loot, result or market strategy.")
    craft = strategy["craft"]
    need(craft is None or type(craft) is str and craft in recipes, "Craft strategy refers to an unknown recipe.")

    wallet = state["wallet"] + model["win_reward" if won else "loss_reward"]
    items = state["items"]
    if loot_id is not None:
        if strategy.get("sell_loot", False):
            # Only the received unit; never debit or liquidate a stored item.
            wallet += prices[loot_id]["sell"]
        else:
            items[loot_id] = items.get(loot_id, 0) + 1
    if craft is not None:
        recipe = recipes[craft]
        shortfalls = {key: n - items.get(key, 0) for key, n in recipe["inputs"].items()
                      if items.get(key, 0) < n}
        fee = recipe["price"] + sum(n * prices[key]["buy"] for key, n in shortfalls.items())
        if (not shortfalls or strategy["auto_buy"]) and wallet >= fee:
            for key, n in recipe["inputs"].items():
                remaining = items.get(key, 0) + shortfalls.get(key, 0) - n
                if remaining:
                    items[key] = remaining
                else:
                    items.pop(key, None)
            for key, n in recipe["output"].items():
                items[key] = items.get(key, 0) + n
            wallet -= fee
            state["crafted"] += 1
            state["spend"] += fee
    state["wallet"] = wallet
    return state
