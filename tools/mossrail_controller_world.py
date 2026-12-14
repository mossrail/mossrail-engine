"""Strict integer technical geometry for the native-style controller harness."""
from mossrail_access_policy import identifier
from mossrail_document import fail

COORDINATE = 1_000_000
VELOCITY = 1000
MAX_ITEMS = 64
MAX_TICK = 1_000_000
KINDS = {"water", "ladder", "grapple"}


def require(ok, message):
    if not ok:
        fail("MR_CONTROLLER_WORLD", message)


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def vec(value, bound):
    return type(value) in (list, tuple) and len(value) == 3 and all(
        integer(item, -bound, bound) for item in value)


def validate(raw):
    """Return detached normalized geometry, with globally unique IDs."""
    require(type(raw) is dict and raw.keys() == {"solids", "ramps", "zones"},
            "Expected exact solids, ramps and zones lists.")
    known, result = set(), {}
    for name, extras in (
        ("solids", {"velocity"}),
        ("ramps", {"axis", "rise"}),
        ("zones", {"kind"}),
    ):
        rows = raw[name]
        require(type(rows) is list and len(rows) <= MAX_ITEMS, "World list exceeds its geometry budget.")
        checked = []
        for row in rows:
            require(type(row) is dict and row.keys() == {"id", "lo", "hi"} | extras
                    and identifier(row["id"]) and row["id"] not in known,
                    "Malformed world record or duplicate world ID.")
            require(vec(row["lo"], COORDINATE) and vec(row["hi"], COORDINATE)
                    and all(low < high for low, high in zip(row["lo"], row["hi"])),
                    "World bounds must have positive integer extents.")
            copy = {**row, "lo": list(row["lo"]), "hi": list(row["hi"])}
            if name == "solids":
                require(vec(row["velocity"], VELOCITY), "Platform velocity exceeds its integer bounds.")
                copy["velocity"] = list(row["velocity"])
            elif name == "ramps":
                require(row["axis"] in ("x", "z") and row["rise"] in ("positive", "negative"),
                        "Ramps must specify x/z axis and positive/negative rise.")
            else:
                require(type(row["kind"]) is str and row["kind"] in KINDS, "Unknown controller zone kind.")
            known.add(row["id"])
            checked.append(copy)
        result[name] = sorted(checked, key=lambda row: row["id"])
    return result


def boxes(world, tick):
    """Sample authored AABBs at their current absolute integer tick."""
    require(integer(tick, 0, MAX_TICK), "World tick is outside its supported range.")
    result = []
    for row in world["solids"]:
        velocity = row["velocity"]
        offset = tuple(v * tick for v in velocity)
        result.append({**row, "lo": [a + b for a, b in zip(row["lo"], offset)],
                       "hi": [a + b for a, b in zip(row["hi"], offset)],
                       "velocity": list(velocity)})
    return result


def zone(world, pos, kind):
    """Report the first canonical matching half-open volume at the feet."""
    require(vec(pos, COORDINATE + VELOCITY * MAX_TICK) and type(kind) is str and kind in KINDS,
            "Expected an integer feet position and a supported zone type.")
    for row in world["zones"]:
        if row["kind"] == kind and all(lo <= p < hi for p, lo, hi in zip(pos, row["lo"], row["hi"])):
            return {**row, "lo": list(row["lo"]), "hi": list(row["hi"])}
    return None


def ramp_floor(world, pos, max_step):
    """Find the highest nearby ramp height, with exact floor-rounded lerp.

    Horizontal limits are half-open. The upper or lower endpoint at the
    inclusive boundary depends on the ramp's signed direction of rise.
    """
    require(vec(pos, COORDINATE + VELOCITY * MAX_TICK) and integer(max_step, 0, COORDINATE),
            "Expected an integer feet position and nonnegative step limit.")
    best = None
    for row in world["ramps"]:
        lo, hi = row["lo"], row["hi"]
        if not (lo[0] <= pos[0] < hi[0] and lo[2] <= pos[2] < hi[2]):
            continue
        axis = 0 if row["axis"] == "x" else 2
        span = hi[axis] - lo[axis]
        travelled = pos[axis] - lo[axis]
        ratio = travelled if row["rise"] == "positive" else span - travelled
        y = lo[1] + ratio * (hi[1] - lo[1]) // span
        candidate = (-y, row["id"])
        if abs(y - pos[1]) <= max_step and (best is None or candidate < best):
            best = candidate
    return None if best is None else (-best[0], best[1])
