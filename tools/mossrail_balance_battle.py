"""Finite rank-scaled alternating fights for offline balancing."""
from mossrail_access_policy import identifier
from mossrail_design_combat import validate as validate_base
from mossrail_document import Fault

PPM = 1_000_000
MAX_RANK = 32
MAX_STAT = 100_000

def need(condition, message):
    if not condition:
        raise Fault("MR_BALANCE_BATTLE", message)

def integer(n, lo, hi):
    return type(n) is int and lo <= n <= hi

def exact(row, names):
    return type(row) is dict and row.keys() == names

def formula(value):
    need(type(value) is list and len(value) == 2 and integer(value[0], 0, MAX_STAT)
         and integer(value[1], -MAX_STAT, MAX_STAT), "Expected [base, per_rank] with bounded integers.")
    return list(value)

def validate(raw):
    """Validate legacy battle times and detach the authored power rows."""
    need(exact(raw, {"base", "arena_ticks_per_turn", "powers"})
         and integer(raw["arena_ticks_per_turn"], 1, 3600)
         and type(raw["powers"]) is list and 1 <= len(raw["powers"]) <= 8,
         "Expected battle base, bounded arena ticks and one to eight powers.")
    try:
        base = validate_base(raw["base"])
    except Fault:
        raise Fault("MR_BALANCE_BATTLE", "Invalid legacy combat baseline.") from None
    powers = []
    ids = set()
    for row in raw["powers"]:
        need(exact(row, {"id", "damage_formula", "hit_curve", "guard_formula"})
             and identifier(row["id"]) and row["id"] not in ids,
             "Expected a unique bounded power identifier and exact fields.")
        curve = row["hit_curve"]
        need(type(curve) is list and 1 <= len(curve) <= MAX_RANK, "Expected one to 32 hit-curve knots.")
        previous = 0
        for knot in curve:
            need(type(knot) is list and len(knot) == 2 and integer(knot[0], previous+1, MAX_RANK)
                 and integer(knot[1], 0, PPM), "Hit-curve ranks increase; hit chance uses integer ppm.")
            previous = knot[0]
        ids.add(row["id"])
        powers.append({"id": row["id"], "damage_formula": formula(row["damage_formula"]),
                       "guard_formula": formula(row["guard_formula"]), "hit_curve": [list(knot) for knot in curve]})
    return {"base": base, "arena_ticks_per_turn": raw["arena_ticks_per_turn"], "powers": powers}

def curve_ppm(knots, rank):
    if rank <= knots[0][0]:
        return knots[0][1]
    for (left, a), (right, b) in zip(knots, knots[1:]):
        if rank <= right:
            return ((right-rank)*a + (rank-left)*b) // (right-left)
    return knots[-1][1]

def stat(coeffs, rank, minimum):
    return min(MAX_STAT, max(minimum, coeffs[0] + coeffs[1] * (rank-1)))

def sample(model, strategy_id, rank, rng):
    """Consume two fixed rolls per elapsed turn, including a lethal player turn."""
    need(integer(rank, 1, MAX_RANK) and identifier(strategy_id), "Choose a valid power ID and rank.")
    power = next((p for p in model["powers"] if p["id"] == strategy_id), None)
    need(power is not None, "Unknown battle power.")
    base = model["base"]
    damage = stat(power["damage_formula"], rank, 1)
    incoming = max(0, base["enemy_damage"] - stat(power["guard_formula"], rank, 0))
    accuracy = curve_ppm(power["hit_curve"], rank)
    player_hp, enemy_hp = base["player_hp"], base["enemy_hp"]
    won = False
    for turn in range(1, base["turn_limit"]+1):
        player_roll, enemy_roll = rng.randrange(PPM), rng.randrange(PPM)
        if player_roll < accuracy:
            enemy_hp -= damage
            if enemy_hp <= 0:
                won = True
                break
        if enemy_roll < base["enemy_hit_ppm"]:
            player_hp -= incoming
            if player_hp <= 0:
                break
    return {"won": won, "turns": turn, "ticks": turn * model["arena_ticks_per_turn"]}
