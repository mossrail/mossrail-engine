"""Small deterministic-by-stream turn-based combat model for design metrics."""
from mossrail_document import Fault


LIMITS = {
    "player_hp": (1, 100_000),
    "enemy_hp": (1, 100_000),
    "player_damage": (1, 100_000),
    "enemy_damage": (1, 100_000),
    "player_hit_ppm": (0, 1_000_000),
    "enemy_hit_ppm": (0, 1_000_000),
    "turn_limit": (1, 128),
    "seconds_per_turn": (1, 3600),
}


def validate(raw):
    """Validate exactly the supported battle parameters; return a detached dict."""
    if type(raw) is not dict or raw.keys() != LIMITS.keys():
        raise Fault("MR_DESIGN_SCHEMA", "Expected all and only the supported combat fields.")
    for field, (minimum, maximum) in LIMITS.items():
        value = raw[field]
        if type(value) is not int or not minimum <= value <= maximum:
            raise Fault("MR_DESIGN_SCHEMA",
                        f"Combat {field} must be an integer from {minimum} through {maximum}.")
    return {key: raw[key] for key in LIMITS}


def sample(combat, rng, combat_pct):
    """Resolve one battle from a validated model and validated difficulty percent.

    Time is simulated, not measured. Turns always start with the player.
    Defeating the enemy ends the turn before a counterattack; surviving
    beyond the turn limit without a win is a failed attempt.
    """
    player_hp = combat["player_hp"]
    enemy_hp = max(1, combat["enemy_hp"] * combat_pct // 100)
    enemy_damage = max(1, combat["enemy_damage"] * combat_pct // 100)
    for turn in range(1, combat["turn_limit"] + 1):
        elapsed = turn * combat["seconds_per_turn"]
        if rng.randrange(1_000_000) < combat["player_hit_ppm"]:
            enemy_hp -= combat["player_damage"]
            if enemy_hp <= 0:
                return True, turn, elapsed
        if rng.randrange(1_000_000) < combat["enemy_hit_ppm"]:
            player_hp -= enemy_damage
            if player_hp <= 0:
                return False, turn, elapsed
    return False, combat["turn_limit"], combat["turn_limit"] * combat["seconds_per_turn"]
