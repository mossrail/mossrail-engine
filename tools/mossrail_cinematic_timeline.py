"""Deterministic, bounded shot-graph scheduling with explicit branch replay."""
from mossrail_access_policy import identifier
from mossrail_document import fail

MAX_FRAMES = 48
MAX_SHOTS = 128
MAX_SHOT_MS = 120_000


def require(ok, message):
    if not ok:
        fail("MR_CINEMATIC_TIMELINE", message)


def schedule(shots, entry, choices, fps):
    """Validate the whole DAG, then sample the selected route on one frame clock."""
    require(type(shots) is dict and 1 <= len(shots) <= MAX_SHOTS
            and all(identifier(key) for key in shots) and identifier(entry) and entry in shots
            and type(choices) is dict and len(choices) <= MAX_SHOTS
            and all(identifier(key) and identifier(value) for key, value in choices.items())
            and type(fps) is int and 1 <= fps <= 24,
            "Invalid cinematic shot graph, branch selections or frame rate.")
    edges = {}
    for key, shot in shots.items():
        require(type(shot) is dict and {"duration_ms", "next", "choices"} <= shot.keys(),
                "Each shot requires duration, successor and choices.")
        duration, nxt, branches = shot["duration_ms"], shot["next"], shot["choices"]
        require(type(duration) is int and 1 <= duration <= MAX_SHOT_MS
                and (nxt is None or identifier(nxt) and nxt in shots)
                and type(branches) is dict and len(branches) <= 32
                and all(identifier(name) and identifier(target) and target in shots
                        for name, target in branches.items()),
                "Invalid shot duration, successor or branch target.")
        edges[key] = (*branches.values(), *((nxt,) if nxt is not None else ()))

    # Check cycles even in alternate branches and currently unreachable shots.
    done, visiting = set(), set()

    def verify(key):
        if key in done:
            return
        require(key not in visiting, "Cinematic shot graph contains a directed cycle.")
        visiting.add(key)
        for target in edges[key]:
            verify(target)
        visiting.remove(key)
        done.add(key)

    for key in shots:
        verify(key)

    selected, frames, used = [], [], {}
    key, start = entry, 0
    while key is not None:
        shot = shots[key]
        end = start + shot["duration_ms"]
        shot_frames = []
        while (len(frames) * 1000) // fps < end:
            i = len(frames)
            require(i < MAX_FRAMES, "The selected cinematic exceeds the 48-frame sample budget.")
            tick = i * 1000 // fps
            shot_frames.append(i)
            frames.append({"index": i, "shot": key, "time_ms": tick, "local_ms": tick - start})
        selected.append({"id": key, "start_ms": start, "frames": shot_frames})
        if shot["choices"]:
            chosen = choices.get(key)
            require(chosen in shot["choices"], "A reached branch requires an exact replay choice.")
            used[key] = chosen
            key = shot["choices"][chosen]
        else:
            key = shot["next"]
        start = end
    require(used == choices, "Replay contains an unused or unknown branch choice.")
    return {"shots": selected, "frames": frames, "duration_ms": start, "choices": used}
