"""Pure integer damage, guard windows and resource costs for a fantasy game."""
from mossrail_document import fail

PPM = 1_000_000
MAX_VALUE = 1_000_000_000
RESOURCES = {"energy", "stamina", "mana"}
GUARD = {"block": (8, 4), "parry": (12, 2), "dodge": (16, 3)}


def uint(value, limit=MAX_VALUE):
    return type(value) is int and 0 <= value <= limit


def require(ok, message):
    if not ok:
        fail("MR_ARENA_RULES", message)


def pay(actor, cost, amount):
    """Pay an exact resource cost atomically, never overdrafting."""
    if not uint(amount):
        return False
    if cost is None or cost == "none":
        return amount == 0
    if type(cost) is not str or cost not in RESOURCES:
        return False
    balance = actor.get(cost)
    if not uint(balance) or balance < amount:
        return False
    actor[cost] = balance - amount
    return True


def guard(actor, mode, tick):
    """Pay stamina and set a guard window [tick, until), or leave state intact."""
    if type(mode) is not str or mode not in GUARD or not uint(tick, MAX_VALUE - 4):
        return False
    cost, duration = GUARD[mode]
    if not pay(actor, "stamina", cost):
        return False
    actor["guard"] = {"kind": mode, "until": tick + duration}
    return True


def damage(target, attack, tick, roll):
    """Apply one fantasy-game hit, reporting pre-pool damage and actual depletion.

    Order: active dodge, existing invulnerability, active parry, block (25%),
    typed resistance, physical armor, then critical multiplier. All fractional
    stages round down. Shield absorbs first, then life. Stagger requires life
    damage; a shield hit can still set an invulnerability window.
    """
    require(uint(tick) and uint(roll, PPM - 1)
            and type(attack["kind"]) is str and uint(attack["damage"])
            and uint(attack["critical_ppm"], PPM) and uint(attack["critical_multiplier_ppm"], PPM * 16)
            and uint(attack["stagger"]) and uint(attack["invulnerability"]),
            "Invalid combat tick, critical roll or attack values.")
    require(all(uint(target[key]) for key in ("life", "shield", "armor"))
            and all(uint(target[key], MAX_VALUE * 2) for key in ("stagger_until", "invulnerable_until"))
            and type(target["resist"]) is dict,
            "Invalid combat target pools, armor or timings.")
    resistance = target["resist"].get(attack["kind"], 0)
    require(uint(resistance, PPM), "Typed resistance must be zero to one million ppm.")
    protection = target["guard"]
    require(protection is None or type(protection) is dict
            and type(protection.get("kind")) is str and protection["kind"] in GUARD
            and uint(protection.get("until"), MAX_VALUE * 2), "Invalid guard protection window.")
    active = protection["kind"] if protection is not None and tick < protection["until"] else None

    def report(status, amount=0, life_damage=0, shield_damage=0, critical=False):
        return {"status": status, "life_damage": life_damage, "shield_damage": shield_damage,
                "critical": critical, "amount": amount, "defeated": target["life"] == 0}

    if active == "dodge":
        return report("dodge")
    if tick < target["invulnerable_until"]:
        return report("invulnerable")
    if active == "parry":
        return report("parry")

    base = attack["damage"] // 4 if active == "block" else attack["damage"]
    effective = base * (PPM - resistance) // PPM
    if attack["kind"] == "physical":
        effective = max(0, effective - target["armor"])
    critical = effective > 0 and roll < attack["critical_ppm"]
    amount = effective * attack["critical_multiplier_ppm"] // PPM if critical else effective
    shield_damage = min(amount, target["shield"])
    life_damage = min(amount - shield_damage, target["life"])
    target["shield"] -= shield_damage
    target["life"] -= life_damage
    if shield_damage or life_damage:
        target["invulnerable_until"] = max(target["invulnerable_until"], tick + attack["invulnerability"])
    if life_damage:
        target["stagger_until"] = max(target["stagger_until"], tick + attack["stagger"])
    return report("block" if active == "block" else "hit", amount, life_damage, shield_damage, critical)
