"""Convert verified visual graph scalar outputs to typed Mossrail recipes."""
from mossrail_document import Fault


ERROR = "MR_PROFILE_EFFECTS"
EFFECT_FIELDS = {"x", "y", "light", "radius", "power", "r", "g", "b",
                 "particles", "rate", "audio", "midi", "level"}
INTENTS = ("idle", "patrol", "chase", "search", "cover", "flee", "rest", "forage")
BEHAVIOR_SCHEMA = "mossrail.visual-behavior-decision/v1"


def need(condition, message):
    if not condition:
        raise Fault(ERROR, message)


def shape(value, expected):
    need(type(value) is dict and value.keys() == expected, "Unexpected visual profile output fields.")


def number(values, key, lower, upper, *, whole=False):
    value = values[key]
    need(type(value) in (int, float) and lower <= value <= upper
         and (not whole or int(value) == value),
         f"Output {key} is outside its engine-supported numeric range.")
    return int(value) if whole else value


def flag(values, key):
    value = values[key]
    need(type(value) is bool, f"Output {key} must be boolean.")
    return value


def vfx(outputs):
    """Adapt output scalars to the native editor_effects v1 parser contract."""
    shape(outputs, EFFECT_FIELDS)
    channels = [number(outputs, key, 0, 255, whole=True) for key in ("r", "g", "b")]
    return {
        "version": 1,
        "anchor": [number(outputs, axis, -1_000_000, 1_000_000) for axis in ("x", "y")],
        "light": flag(outputs, "light"),
        "radius": number(outputs, "radius", 4, 512),
        "power": number(outputs, "power", 0, 1),
        "color": "#" + "".join(f"{channel:02x}" for channel in channels),
        "particles": flag(outputs, "particles"),
        "rate": number(outputs, "rate", 1, 48, whole=True),
        "audio": flag(outputs, "audio"),
        "midi": number(outputs, "midi", 24, 96, whole=True),
        "level": number(outputs, "level", 0, .5),
    }


def behavior(outputs):
    """Interpret a behavior leaf; the receipt itself never acts on a scene."""
    shape(outputs, {"enabled", "intent", "priority"})
    enabled = flag(outputs, "enabled")
    index = number(outputs, "intent", 0, len(INTENTS) - 1, whole=True)
    priority = number(outputs, "priority", 0, 100)
    return {"schema": BEHAVIOR_SCHEMA, "enabled": enabled,
            "intent": INTENTS[index if enabled else 0], "priority": priority}
