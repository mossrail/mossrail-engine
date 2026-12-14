"""Pure deterministic input-buffer and action phase evidence for Studio Grade."""

import re

from mossrail_document import fail

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")


def _need(ok, message):
    if not ok:
        fail("MR_STUDIO_FEEL_ACTIONS", message)


def _int(value, low, high):
    return type(value) is int and low <= value <= high


def _action_id(value):
    return type(value) is str and _ID.fullmatch(value) is not None


def _action_table(actions):
    _need(type(actions) is dict and 1 <= len(actions) <= 32 and all(map(_action_id, actions)),
          "Expected a bounded table of named actions.")
    for row in actions.values():
        _need(type(row) is dict and row.keys() == {"windup", "active", "recovery", "cancel"}
              and _int(row["windup"], 0, 120) and _int(row["active"], 1, 120)
              and _int(row["recovery"], 0, 120), "Invalid action phase lengths.")
        window = row["cancel"]
        if window is not None:
            duration = row["windup"] + row["active"] + row["recovery"]
            _need(type(window) is dict and window.keys() == {"from", "to", "into"}
                  and _int(window["from"], 1, duration-1) and _int(window["to"], window["from"]+1, duration)
                  and type(window["into"]) is list and 1 <= len(window["into"]) <= len(actions)
                  and all(_action_id(x) and x in actions for x in window["into"])
                  and len(set(window["into"])) == len(window["into"]), "Invalid action cancel window.")


def simulate(ticks, actions, presses, *, buffer_ticks=4, assist=None):
    """Advance a bounded action clock. All reported delays are simulation ticks.

    Input expiry is inclusive: a press at t may start through t+buffer_ticks.
    The FIFO's oldest eligible command starts first, but an ineligible command
    does not prevent a later eligible cancellation. Window end is exclusive.
    Start and first-active latency are distinct, and interrupted windup does
    not fabricate an active event. Time zero is the first simulation tick.
    """
    _need(_int(ticks, 1, 1200) and _int(buffer_ticks, 0, 120), "Invalid simulation or input-buffer length.")
    _action_table(actions)
    if assist is None:
        assist = {"buffer_bonus_ticks": 0, "cancel_grace_ticks": 0}
    _need(type(assist) is dict and assist.keys() == {"buffer_bonus_ticks", "cancel_grace_ticks"}
          and _int(assist["buffer_bonus_ticks"], 0, 30) and _int(assist["cancel_grace_ticks"], 0, 30),
          "Invalid optional input-assist settings.")
    _need(type(presses) is list and len(presses) <= 512, "Expected at most 512 input presses.")
    scheduled = {}
    seen = set()
    for command, row in enumerate(presses):
        _need(type(row) is dict and row.keys() == {"tick","action"} and _int(row["tick"],0,ticks-1)
              and _action_id(row["action"]) and row["action"] in actions, "Invalid action input press.")
        identity = row["tick"], row["action"]
        _need(identity not in seen, "Repeated press identity in one simulation tick.")
        seen.add(identity)
        scheduled.setdefault(row["tick"], []).append((command, row["tick"], row["action"]))

    window_length = buffer_ticks + assist["buffer_bonus_ticks"]
    frames, events, waiting = [], [], []
    running, begun = None, None
    consumed = expired = 0

    def event(tick, label, entry, **extra):
        command, pressed, action = entry
        events.append({"tick":tick, "type":label, "action":action, "command":command,
                       "pressed_tick":pressed, "latency_ticks":tick-pressed, **extra})

    for tick in range(ticks):
        waiting.extend(scheduled.get(tick, ()))
        for item in scheduled.get(tick, ()):
            event(tick, "press", item)
        eligible = []
        for item in waiting:
            if tick-item[1] > window_length:
                expired += 1
                event(tick, "expired", item)
            else:
                eligible.append(item)
        waiting = eligible
        current = actions[running[2]] if running is not None else None
        elapsed = tick-begun if current is not None else None
        if current is not None and elapsed >= current["windup"]+current["active"]+current["recovery"]:
            event(tick, "end", running, started_tick=begun)
            running, current, elapsed = None, None, None

        choice = None
        if waiting:
            if current is None:
                choice = 0
            elif current["cancel"] is not None:
                cancel = current["cancel"]
                if cancel["from"] <= elapsed < cancel["to"]+assist["cancel_grace_ticks"]:
                    choice = next((i for i,row in enumerate(waiting) if row[2] in cancel["into"]),None)

        if choice is not None:
            candidate = waiting.pop(choice)
            if running is not None:
                event(tick,"cancel",running,started_tick=begun,successor=candidate[2],
                      successor_command=candidate[0],assisted=elapsed >= current["cancel"]["to"])
            running, begun = candidate, tick
            consumed += 1
            current = actions[running[2]]
            elapsed = 0
            event(tick,"start",running,started_tick=begun)

        if current is None:
            phase = "idle"
        elif elapsed < current["windup"]:
            phase = "windup"
        elif elapsed < current["windup"]+current["active"]:
            phase = "active"
            if elapsed == current["windup"]:
                event(tick,"active",running,started_tick=begun)
        else:
            phase = "recovery"
            if elapsed == current["windup"]+current["active"]:
                event(tick,"recovery",running,started_tick=begun)
        frames.append({"tick":tick,"action":None if running is None else running[2],"phase":phase,
                       "command":None if running is None else running[0], "elapsed":elapsed,
                       "queue":[{"command":row[0],"pressed_tick":row[1],"action":row[2]}
                                for row in waiting]})
    return {"frames":frames,"events":events,"consumed":consumed,"expired":expired,
            "pending":len(waiting),"buffer_ticks":window_length,
            "assist":{"buffer_bonus_ticks":assist["buffer_bonus_ticks"],
                      "cancel_grace_ticks":assist["cancel_grace_ticks"]}}
