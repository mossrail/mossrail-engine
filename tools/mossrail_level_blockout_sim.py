"""Deterministic execution of a technical grid-level playtest."""
from mossrail_level_blockout_features import validate
from mossrail_level_blockout_grid import MAX_SIDE, GEOMETRY, integer, need

LIMIT = "MR_BLOCKOUT_LIMIT"
MAX_ACTIONS = 512
MAX_EVENTS = 4096
DELTAS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}


def _grid(raw):
    need(type(raw) is dict, "Expected an assembled blockout grid.")
    rows = raw.get("rows")
    need(type(rows) is list and 1 <= len(rows) <= MAX_SIDE and type(rows[0]) is str
         and 1 <= len(rows[0]) <= MAX_SIDE and integer(raw.get("tile_px"), 4, 64),
         "Invalid blockout grid dimensions or tile size.")
    width, height = len(rows[0]), len(rows)
    need(("width" not in raw or type(raw["width"]) is int and raw["width"] == width)
         and ("height" not in raw or type(raw["height"]) is int and raw["height"] == height)
         and all(type(row) is str and len(row) == width and set(row) <= {".", "#"} for row in rows),
         "Blockout rows must be rectangular and use '.' or '#'.")
    return rows, width, height


def simulate(grid, features, actions, clearance=1):
    """Trace cardinal steps, explicit portals and checkpoint-based respawn.

    Positions are top-left cell coordinates; clearance is a square footprint.
    Volume entry uses rectangle overlap, while goals require exact positions.
    Initial contacts are step zero. Actions are indexed from one. An enemy
    contact is an observation, not combat, damage or a runtime callback.
    """
    rows, width, height = _grid(grid)
    need(integer(clearance, 1, 3), "Clearance must be an integer from one to three.")
    need(type(actions) is list and len(actions) <= MAX_ACTIONS, "Expected at most 512 blockout actions.")
    features = validate(rows, features)

    def group(name, convert):
        return {row["id"]: convert(row) for row in sorted(features[name], key=lambda row: row["id"])}

    spawn = tuple(features["spawn"])
    goals = group("goals", lambda row: tuple(row["at"]))
    volumes = group("volumes", lambda row: (row["kind"], tuple(row["rect"])))
    portals = group("portals", lambda row: (tuple(row["from"]), tuple(row["to"])))
    actors = group("actors", lambda row: (row["kind"], tuple(row["at"])))
    for action in actions:
        need(type(action) is str and (action in DELTAS or action == "respawn"
             or action.startswith("portal:") and action[7:] in portals), "Unknown blockout action or portal.")

    def fits(at):
        x, y = at
        return (0 <= x <= width-clearance and 0 <= y <= height-clearance
                and all("#" not in row[x:x+clearance] for row in rows[y:y+clearance]))

    def overlaps(at, bounds):
        x, y = at
        bx, by, w, h = bounds
        return x < bx + w and bx < x + clearance and y < by + h and by < y + clearance

    need(fits(spawn), "Spawn cannot accommodate the requested footprint.", GEOMETRY)
    position = respawn = spawn
    checkpoint = None
    previous_volume, previous_enemy = set(), set()
    reached, gathered = {}, {}
    events, trace = [], []
    blocked_attempts = 0

    def event(step, kind, name):
        need(len(events) < MAX_EVENTS, "Blockout contact event budget exceeded.", LIMIT)
        events.append({"step": step, "kind": kind, "id": name, "at": list(position)})

    def observe(step):
        nonlocal previous_volume, previous_enemy, respawn, checkpoint
        active_volumes, active_enemies = set(), set()
        for name, (kind, bounds) in volumes.items():
            if not overlaps(position, bounds):
                continue
            active_volumes.add(name)
            if name not in previous_volume:
                event(step, kind, name)
                if kind == "checkpoint":
                    respawn, checkpoint = position, name
        for name, (kind, at) in actors.items():
            if not overlaps(position, (*at, 1, 1)):
                continue
            if kind == "resource" and name not in gathered:
                event(step, kind, name)
                gathered[name] = None
            elif kind == "enemy":
                active_enemies.add(name)
                if name not in previous_enemy:
                    event(step, kind, name)
        for name, at in goals.items():
            if position == at and name not in reached:
                event(step, "goal", name)
                reached[name] = None
        previous_volume, previous_enemy = active_volumes, active_enemies

    observe(0)
    for step, action in enumerate(actions, 1):
        before = position
        reason = None
        if action in DELTAS:
            dx, dy = DELTAS[action]
            target = (before[0] + dx, before[1] + dy)
            if fits(target):
                position = target
            else:
                reason = "collision"
        elif action == "respawn":
            position = respawn
            event(step, "respawn", checkpoint)
        else:
            name = action[7:]
            origin, target = portals[name]
            if position != origin:
                reason = "portal_origin"
            elif not fits(target):
                reason = "portal_clearance"
            else:
                position = target
                event(step, "portal", name)
        if reason is None:
            observe(step)
        else:
            blocked_attempts += 1
        trace.append({"step": step, "action": action, "before": list(before), "after": list(position),
                      "blocked": reason is not None, "reason": reason})

    return {"spawn": list(spawn), "final_position": list(position), "respawn_position": list(respawn),
            "trace": trace, "events": events, "goals_reached": list(reached),
            "resources_collected": list(gathered), "blocked_attempts": blocked_attempts}
