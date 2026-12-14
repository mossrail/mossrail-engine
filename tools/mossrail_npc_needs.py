"""Dynamic needs and real bounded GOAP plans for a fictional game NPC."""
import game_goap
from mossrail_document import Fault

SCHEMA = "MR_NPC_SIM_SCHEMA"
ACTIVITIES = ("rest", "patrol", "forage")
HUNGER_RATE, FATIGUE_RATE = 3, 2
HUNGER_TRIGGER, REST_TRIGGER = 65, 80
REST_RECOVERY, SUPPLY_RECOVERY = 22, 45
SUPPLY_COOLDOWN = 4
MAX_SCHEDULE = 32
MAX_TICK = 1_000_000_000
MAX_PERIOD = 1_000_000

DOMAIN = {
    "version": 1, "facts": ["supply_available", "has_supply", "fed", "rested"],
    "actions": [
        {"id": "reach_supply", "cost": 2, "requires": {"supply_available": True, "has_supply": False},
         "effects": {"has_supply": True}},
        {"id": "consume_supply", "cost": 1, "requires": {"has_supply": True},
         "effects": {"fed": True, "has_supply": False}},
        {"id": "rest", "cost": 1, "requires": {}, "effects": {"rested": True}},
    ],
}


def need(condition, message):
    if not condition:
        raise Fault(SCHEMA, message)


def whole(value, low, high):
    return type(value) is int and low <= value <= high


def meter(value):
    return type(value) in (int, float) and 0 <= value <= 100


def point(value):
    return (type(value) in (list, tuple) and len(value) == 2
            and all(whole(coord, 0, 65535) for coord in value))


def schedule_at(slots, tick):
    """Return the first authored recurring slot matching a half-open window."""
    need(type(slots) is list and len(slots) <= MAX_SCHEDULE, "Expected at most 32 NPC schedule slots.")
    active = None
    for index, slot in enumerate(slots):
        need(type(slot) is dict and slot.keys() == {"period", "start", "end", "intent"}
             and type(slot["intent"]) is str and slot["intent"] in ACTIVITIES
             and whole(slot["period"], 1, MAX_PERIOD)
             and whole(slot["start"], 0, slot["period"]-1)
             and whole(slot["end"], slot["start"]+1, slot["period"]),
             "Invalid NPC schedule slot or recurring window.")
        phase = tick % slot["period"]
        if active is None and slot["start"] <= phase < slot["end"]:
            active = {"index": index, "phase": phase, **slot}
    return active


def prepare(actor, tick, previous, board):
    """Project needs for this tick and call the existing Boolean GOAP planner."""
    need(type(actor) is dict and point(actor.get("at")) and meter(actor.get("hunger"))
         and meter(actor.get("fatigue")) and whole(tick, 0, MAX_TICK),
         "Invalid NPC need baseline or tick.")
    need(type(board) is dict and type(board.get("supply_positions")) is list
         and len(board["supply_positions"]) <= 128 and all(point(at) for at in board["supply_positions"]),
         "Expected bounded observed supply positions.")
    if previous is None:
        hunger, fatigue, cooldown = actor["hunger"], actor["fatigue"], 0
    else:
        need(type(previous) is dict and whole(previous.get("tick"), 0, tick-1)
             and meter(previous.get("hunger")) and meter(previous.get("fatigue"))
             and whole(previous.get("cooldown"), 0, SUPPLY_COOLDOWN),
             "Invalid carried NPC needs or non-increasing tick.")
        elapsed = tick - previous["tick"]
        hunger = min(100, previous["hunger"] + elapsed * HUNGER_RATE)
        fatigue = min(100, previous["fatigue"] + elapsed * FATIGUE_RATE)
        cooldown = max(0, previous["cooldown"] - elapsed)
    schedule = schedule_at(actor.get("schedule", []), tick)
    planned = schedule["intent"] if schedule else None
    origin = tuple(actor["at"])
    supply = sorted({tuple(at) for at in board["supply_positions"]},
                    key=lambda at: (abs(at[0]-origin[0])+abs(at[1]-origin[1]), at))
    can_supply = bool(supply) and cooldown == 0
    initial = {"supply_available": can_supply, "has_supply": can_supply and origin in supply,
               "fed": hunger < HUNGER_TRIGGER, "rested": fatigue < REST_TRIGGER}
    if fatigue >= REST_TRIGGER or planned == "rest":
        goal = {"rested": True}
        activity = "rest"
        why = "fatigue" if fatigue >= REST_TRIGGER else "schedule"
    elif hunger >= HUNGER_TRIGGER or planned == "forage":
        # A scheduled forage with a fed NPC requests reaching a source, while
        # actual hunger asks the planner to satisfy fed through consumption.
        goal = {"fed": True} if hunger >= HUNGER_TRIGGER else {"has_supply": True}
        activity = "forage"
        why = "hunger" if hunger >= HUNGER_TRIGGER else "schedule"
    else:
        goal = {}
        activity = "patrol" if planned == "patrol" else None
        why = "schedule" if activity else None
    outcome = game_goap.execute("plan", {"domain": DOMAIN, "initial": initial, "goal": goal,
        "limits": {"max_expansions": 16, "max_states": 16, "max_cost": 16}})
    if outcome["status"] != "ok":
        activity = None
        why = "unavailable_plan"
    return {"tick": tick, "origin": list(origin), "hunger": hunger, "fatigue": fatigue,
            "cooldown": cooldown, "schedule": schedule, "activity": activity,
            "activity_reason": why, "supply_positions": [list(at) for at in supply],
            "goap": {"initial": initial, "goal": goal, **outcome, "actions": outcome.get("actions", [])}}


def commit(needs, intent, at, target):
    """Apply only a stationary rest or arrival at an observed supply cell."""
    need(type(needs) is dict and point(needs.get("origin"))
         and whole(needs.get("tick"), 0, MAX_TICK) and meter(needs.get("hunger"))
         and meter(needs.get("fatigue")) and whole(needs.get("cooldown"), 0, SUPPLY_COOLDOWN)
         and type(needs.get("supply_positions")) is list and len(needs["supply_positions"]) <= 128
         and all(point(cell) for cell in needs["supply_positions"])
         and type(intent) is str and point(at) and (target is None or point(target)),
         "Invalid NPC movement or needs receipt.")
    hunger, fatigue, cooldown = (needs[key] for key in ("hunger", "fatigue", "cooldown"))
    performed = None
    if intent == "rest" and tuple(at) == tuple(needs["origin"]):
        fatigue = max(0, fatigue - REST_RECOVERY)
        performed = "rest"
    if (intent == "forage" and cooldown == 0 and target is not None
            and tuple(at) == tuple(target) and any(tuple(cell) == tuple(at) for cell in needs["supply_positions"])):
        hunger = max(0, hunger - SUPPLY_RECOVERY)
        cooldown = SUPPLY_COOLDOWN
        performed = "consume_supply"
    return {"tick": needs["tick"], "hunger": hunger, "fatigue": fatigue,
            "cooldown": cooldown, "performed": performed}
