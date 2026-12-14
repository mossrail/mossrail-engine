"""Bounded integer economy for the game-design simulation."""
from mossrail_access_policy import identifier
from mossrail_document import fail

PPM = 1_000_000
MAX_MONEY = 1_000_000_000
MAX_ROWS = 32


def require(condition):
    if not condition:
        fail("MR_DESIGN_SCHEMA", "Invalid economy: expected bounded amounts, weights and unique IDs.")


def integer(value, minimum, maximum):
    return type(value) is int and minimum <= value <= maximum


def validate(raw):
    """Return a detached economy preserving the declared purchase order."""
    require(type(raw) is dict and raw.keys() == {"starting_money", "purchases", "rewards"})
    require(integer(raw["starting_money"], 0, MAX_MONEY))
    for name, fields, limits in (
        ("purchases", {"id", "price", "probability_ppm"},
         {"price": (0, MAX_MONEY), "probability_ppm": (0, PPM)}),
        ("rewards", {"id", "amount", "weight"},
         {"amount": (0, MAX_MONEY), "weight": (1, PPM)}),
    ):
        rows = raw[name]
        require(type(rows) is list and int(name == "rewards") <= len(rows) <= MAX_ROWS)
        ids = set()
        for row in rows:
            require(type(row) is dict and row.keys() == fields and identifier(row["id"]))
            require(row["id"] not in ids and all(integer(row[k], *bounds)
                                                 for k, bounds in limits.items()))
            ids.add(row["id"])
    return {"starting_money": raw["starting_money"],
            "purchases": [dict(row) for row in raw["purchases"]],
            "rewards": [dict(row) for row in raw["rewards"]]}


def sample(economy, rng, reward_pct, won):
    """Resolve one run: roll the gross reward on victory, then shop in order."""
    money = economy["starting_money"]
    reward = 0
    if won:
        rewards = economy["rewards"]
        ticket = rng.randrange(sum(row["weight"] for row in rewards))
        for row in rewards:
            if ticket < row["weight"]:
                reward = row["amount"] * reward_pct // 100
                break
            ticket -= row["weight"]
        money += reward
    for row in economy["purchases"]:
        price = row["price"]
        if price <= money and rng.randrange(PPM) < row["probability_ppm"]:
            money -= price
    return money, reward
