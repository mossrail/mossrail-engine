"""Stage a native visual scene with camera-rail and optional mouth motion."""
from bisect import bisect_right
from copy import deepcopy
import math

from mossrail_document import Fault

CODE = "MR_CINEMA_SCHEMA"
MAX_NATIVE_TIME = 86_400_000
MAX_COORD = 1_000_000_000
MAX_RAIL_KEYS = 16
MAX_CAMERA_PIXELS = 8_000_000


def need(ok, message):
    if not ok:
        raise Fault(CODE, message)


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def coordinate(value):
    return (type(value) in (int, float) and -MAX_COORD <= value <= MAX_COORD
            and (type(value) is int or math.isfinite(value)))


def identifier(value):
    try:
        return (type(value) is str and 1 <= len(value.encode("utf-8")) <= 128
                and value.isprintable())
    except UnicodeError:
        return False


def sample_camera(rail, local_ms):
    times = [key["at_ms"] for key in rail]
    if local_ms >= times[-1]:
        return rail[-1]["x"], rail[-1]["y"]
    leg = bisect_right(times, local_ms) - 1
    anchors = [rail[max(0, leg-1)], rail[leg],
               rail[leg+1], rail[min(leg+2, len(rail)-1)]]
    t = (local_ms-times[leg]) / (times[leg+1]-times[leg])

    def axis(name):
        a, b, c, d = (key[name] for key in anchors)
        v = 0.5 * ((2*b) + (-a+c)*t + (2*a-5*b+4*c-d)*t*t + (-a+3*b-3*c+d)*t*t*t)
        # Prevent endpoint overshoot while retaining the cubic interpolation.
        return min(max(b,c), max(min(b,c),v))

    return axis("x"), axis("y")


def stage(scene, shot, local_ms, cue=None):
    """Return independent staged scene and the exact native shot sample time."""
    need(type(scene) is dict and type(scene.get("version")) is int and scene["version"] == 1
         and type(scene.get("visual")) is dict and type(scene.get("nodes")) is list,
         "Expected a native version-1 visual scene.")
    camera = scene["visual"].get("camera")
    need(type(camera) is dict and coordinate(camera.get("x")) and coordinate(camera.get("y"))
         and integer(camera.get("width"),1,4096) and integer(camera.get("height"),1,4096)
         and camera["width"] * camera["height"] <= MAX_CAMERA_PIXELS,
         "Expected a bounded native visual camera.")
    need(type(shot) is dict and {"source_ms","duration_ms","rail"} <= shot.keys(),
         "Shot requires source_ms, duration_ms and camera rail.")
    start, duration, rail = (shot[key] for key in ("source_ms","duration_ms","rail"))
    need(integer(start,0,MAX_NATIVE_TIME) and integer(duration,1,MAX_NATIVE_TIME)
         and start + duration <= MAX_NATIVE_TIME and integer(local_ms,0,duration),
         "Shot time is outside native render limits.")
    need(type(rail) is list and 2 <= len(rail) <= MAX_RAIL_KEYS, "Expected 2–16 camera rail keys.")
    previous = -1
    for i, key in enumerate(rail):
        need(type(key) is dict and key.keys() == {"at_ms","x","y"}
             and integer(key["at_ms"],0,duration) and key["at_ms"] > previous
             and (i != 0 or key["at_ms"] == 0) and coordinate(key["x"]) and coordinate(key["y"]),
             "Camera rail needs finite positions and strictly increasing local keys starting at zero.")
        previous = key["at_ms"]

    need(cue is None or integer(cue,0,1000), "Mouth cue amplitude must be 0–1000.")
    mouth_index = None
    if "lip_node" in shot:
        name = shot["lip_node"]
        need(identifier(name), "A mouth cue requires a valid existing node identity.")
        matches = [i for i, node in enumerate(scene["nodes"])
                   if type(node) is dict and node.get("id") == name]
        need(len(matches) == 1, "Mouth cue must designate exactly one existing node.")
        mouth_index = matches[0]

    staged = deepcopy(scene)
    x, y = sample_camera(rail, local_ms)
    staged_camera = staged["visual"]["camera"]
    staged_camera.update(x=x,y=y)
    applied = False
    if mouth_index is not None and cue:
        amplitude = (1000 + cue) / 1000

        def apply_to(node, *, required=False):
            nonlocal applied
            need(type(node) is dict and (not required or "local" in node),
                 "Invalid localized mouth track key.")
            local = node.setdefault("local", {})
            need(type(local) is dict, "Invalid localized mouth transform.")
            scale = local.get("scale", [1,1])
            need(type(scale) is list and len(scale) == 2 and all(coordinate(v) for v in scale),
                 "Invalid localized mouth scale.")
            scaled = scale[1] * amplitude
            need(coordinate(scaled), "Mouth cue would exceed native scale bounds.")
            if scaled != scale[1]:
                local["scale"] = [scale[0], scaled]
                applied = True

        apply_to(staged["nodes"][mouth_index])
        motion = staged["visual"].get("motion")
        if motion is not None:
            need(type(motion) is dict and type(motion.get("tracks")) is dict,
                 "Invalid native scene motion track map.")
            poses = motion["tracks"].get(shot["lip_node"], [])
            need(type(poses) is list and len(poses) <= 128, "Invalid localized mouth track.")
            for pose in poses:
                apply_to(pose, required=True)
    return {"scene":staged, "source_ms":start+local_ms, "camera":staged_camera, "lip_applied":applied}
