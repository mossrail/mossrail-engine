"""Adapt validated numeric visual profiles to staged native scene inputs."""
from copy import deepcopy
import math

from mossrail_document import Fault

CODE = "MR_PROFILE_SCENE"
MAX_KEYS = 128
MAX_TOTAL_KEYS = 2048
MAX_DURATION_MS = 120_000
MIN_DURATION_MS = 50
LIMIT = 1_000_000_000
TRANSFORM = {"x", "y", "rotation", "scale_x", "scale_y"}
MATERIAL = {"strength_ppm", "saturation_pct", "contrast_pct", "r", "g", "b"}
LOCAL = {"position", "rotation_degrees", "scale"}


def need(ok, message):
    if not ok:
        raise Fault(CODE, message)


def numeric(value):
    return (type(value) in (float, int) and -LIMIT <= value <= LIMIT
            and (type(value) is int or math.isfinite(value)))


def integer(value, maximum):
    return type(value) in (int,float) and 0 <= value <= maximum and int(value)==value


def local(value):
    if type(value) is not dict or not value.keys() <= LOCAL:
        return False
    for name in ("position", "scale"):
        if name in value:
            pair = value[name]
            if type(pair) is not list or len(pair) != 2 or not all(numeric(v) for v in pair):
                return False
    return "rotation_degrees" not in value or numeric(value["rotation_degrees"])


def apply_animation(scene, target, samples):
    """Return a detached scene with one staged animation track in native units."""
    need(type(scene) is dict and type(scene.get("version")) is int and scene["version"] == 1
         and type(scene.get("nodes")) is list and len(scene["nodes"]) <= 16_384
         and type(scene.get("visual")) is dict and type(target) is str,
         "Animation profiles require a native v1 visual scene and target node.")
    nodes = set()
    for node in scene["nodes"]:
        name = node.get("id") if type(node) is dict else None
        need(type(name) is str and name and name not in nodes, "Invalid or repeated scene node ID.")
        nodes.add(name)
    need(target in nodes, "Animation profile target does not exist in the scene.")

    need(type(samples) is list and 2 <= len(samples) <= MAX_KEYS,
         "Animation profile requires 2–128 ordered samples.")
    keys = []
    prior = -1
    for index, sample in enumerate(samples):
        need(type(sample) is dict and sample.keys() == {"time_ms", "outputs"},
             "Animation samples require exact time_ms and outputs fields.")
        time, outputs = sample["time_ms"], sample["outputs"]
        need(integer(time, MAX_DURATION_MS) and time > prior and (index != 0 or time == 0),
             "Animation sample times must begin at zero and increase strictly within 120 seconds.")
        need(type(outputs) is dict and outputs.keys() == TRANSFORM and all(numeric(x) for x in outputs.values()),
             "Animation outputs require finite x, y, rotation, scale_x and scale_y values.")
        keys.append({"t":time / 1000, "local":{
            "position":[outputs["x"], outputs["y"]], "rotation_degrees":outputs["rotation"],
            "scale":[outputs["scale_x"], outputs["scale_y"]],
        }})
        prior = time
    need(prior >= MIN_DURATION_MS, "Animation duration must be at least 50 ms.")
    duration = keys[-1]["t"]

    motion = scene["visual"].get("motion", {"tracks":{}})
    need(type(motion) is dict and type(motion.get("tracks")) is dict,
         "Existing scene motion tracks must be a native track map.")
    track_count = len(keys)
    for name, track in motion["tracks"].items():
        if name == target:
            continue
        need(name in nodes and type(track) is list and len(track) <= MAX_KEYS,
             "Cannot preserve an invalid non-target animation track.")
        track_count += len(track)
        need(track_count <= MAX_TOTAL_KEYS, "Staged scene exceeds the native animation key budget.")
        old_time = -1
        for row in track:
            need(type(row) is dict and numeric(row.get("t")) and 0 <= row["t"] <= duration
                 and row["t"] > old_time and local(row.get("local")),
                 "An existing non-target track does not fit the staged animation duration.")
            old_time = row["t"]

    staged = deepcopy(scene)
    staged_motion = staged["visual"].setdefault("motion", {"tracks":{}})
    staged_motion["duration"] = duration
    staged_motion["tracks"][target] = keys
    return staged


def material_rules(outputs):
    """Map numeric material outputs to the staged frame grade contract."""
    need(type(outputs) is dict and outputs.keys() == MATERIAL,
         "Material outputs require exact light, saturation, contrast and RGB channels.")
    rgb = [outputs[ch] for ch in ("r", "g", "b")]
    strength, saturation, contrast = (outputs[k] for k in
                                        ("strength_ppm", "saturation_pct", "contrast_pct"))
    need(all(integer(v,255) for v in rgb) and integer(strength,1_000_000)
         and integer(saturation,200) and integer(contrast,200),
         "Material outputs must satisfy integer RGB, strength and grade limits.")
    return {"light_rgb":[int(v) for v in rgb], "light_strength_ppm":int(strength),
            "saturation_pct":int(saturation), "contrast_pct":int(contrast)}
