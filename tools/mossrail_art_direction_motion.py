"""Apply a bounded art-direction preview to an already detached scene."""
from mossrail_document import Fault


LIMIT = 1_000_000_000
PIXELS = 4 * 1024 * 1024
PARTICLE_PREFIX = "mossrail-art-particle-"
EMITTER_LIMITS = {"count": (1, 16), "spread_px": (0, 256), "rise_px": (0, 256),
                  "life_ms": (100, 10_000), "scale_pct": (5, 100)}


def need(condition, text, code="MR_ART_DIRECTION_SCHEMA"):
    if not condition:
        raise Fault(code, text)


def object_value(value, text):
    need(type(value) is dict, text)
    return value


def integer(value, lower, upper):
    return type(value) is int and lower <= value <= upper


def pair(value, test):
    return type(value) is list and len(value) == 2 and all(
        type(number) in (int, float) and test(number) for number in value)


def local_with_scale(container, ratios):
    local = object_value(container.get("local", {}), "Expected a local transform object.")
    before = local.get("scale", [1, 1])
    need(pair(before, lambda value: -LIMIT <= value <= LIMIT), "Invalid existing local scale.")
    scaled = [value * ratio for value, ratio in zip(before, ratios)]
    need(pair(scaled, lambda value: -LIMIT <= value <= LIMIT),
         "The resulting local scale exceeds the scene transform bounds.")
    return {**local, "scale": scaled}


def apply(scene, preset):
    """Stage camera, sample time, local proportions and one authored effect layer."""
    object_value(scene, "Expected a scene object.")
    object_value(preset, "Expected an art-direction preset object.")
    camera = object_value(preset.get("camera"), "Expected camera coordinates and dimensions.")
    need(camera.keys() == {"x", "y", "width", "height"}
         and all(integer(camera[size], 1, 2048) for size in ("width", "height"))
         and all(integer(camera[axis], -LIMIT, LIMIT) for axis in ("x", "y"))
         and camera["width"] * camera["height"] <= PIXELS,
         "Invalid art-direction camera.")
    time = preset.get("time_ms")
    need(integer(time, 0, 120_000), "Preview time must be an integer in 0–120000 ms.")
    scales = object_value(preset.get("node_scales"), "Expected a node scale map.")
    layers = object_value(preset.get("particles"), "Expected particle preview settings.")
    need({"mode"} <= layers.keys() <= {"mode", "node", "emitter"}
         and layers["mode"] in ("off", "authored-sprite"),
         "Choose off or one authored-sprite layer.")
    chosen = layers.get("node")
    need(("node" not in layers or type(chosen) is str and bool(chosen))
         and (layers["mode"] == "off" or chosen is not None),
         "An authored-sprite layer requires one existing node reference.")

    emitter = layers.get("emitter")
    if "emitter" in layers:
        need(layers["mode"] == "authored-sprite" and type(emitter) is dict
             and emitter.keys() == EMITTER_LIMITS.keys()
             and all(integer(emitter[key], lo, hi) for key, (lo, hi) in EMITTER_LIMITS.items()),
             "Invalid authored-sprite emitter settings.")

    visual = object_value(scene.get("visual", {}), "Expected scene visual data.")
    sprites = object_value(visual.get("sprites", {}), "Expected existing visual sprites.")
    motion = object_value(visual.get("motion", {}), "Expected scene motion data.")
    tracks = object_value(motion.get("tracks", {}), "Expected scene motion tracks.")
    nodes = scene.get("nodes")
    need(type(nodes) is list, "Expected a list of scene nodes.")
    by_id = {}
    for node in nodes:
        need(type(node) is dict and type(node.get("id")) is str and node["id"] not in by_id,
             "Scene nodes require distinct existing identifiers.")
        by_id[node["id"]] = node
    need(chosen is None or chosen in by_id and chosen in sprites,
         "The particle layer must refer to an existing sprite node.", "MR_ART_DIRECTION_REFERENCE")

    instances = []
    if emitter is not None:
        count, lifetime = emitter["count"], emitter["life_ms"]
        need(len(nodes) + count <= 16_384 and len(sprites) + count <= 128,
             "Particle instances exceed the scene preview layer budget.")
        need(not any(identifier.startswith(PARTICLE_PREFIX)
                     for mapping in (by_id, sprites, tracks) for identifier in mapping
                     if type(identifier) is str),
             "The scene uses the reserved preview particle namespace.", "MR_ART_DIRECTION_REFERENCE")
        object_value(sprites[chosen], "Expected an authored sprite description.")
        scale = emitter["scale_pct"] / 100
        for index in range(count):
            phase = ((time + lifetime * index // count) % lifetime) / lifetime
            lane = (2 * index - (count - 1)) / max(1, count - 1)
            node_id = f"{PARTICLE_PREFIX}{index + 1:02}"
            instances.append({"id": node_id, "parent": chosen, "local": {
                "position": [lane * emitter["spread_px"] * phase, -emitter["rise_px"] * phase],
                "scale": [scale, scale],
            }})

    edits = []
    proportions = {}
    need(all(type(key) is str for key in scales), "Expected string identifiers in the node scale map.")
    for node_id, ratios in sorted(scales.items()):
        need(node_id in by_id, "The proportion preset refers to an unknown node.", "MR_ART_DIRECTION_REFERENCE")
        need(pair(ratios, lambda value: 0 < value <= 8), "Node scale ratios must be in (0, 8].")
        node = by_id[node_id]
        updated = local_with_scale(node, ratios)
        keys = tracks.get(node_id, [])
        need(type(keys) is list and all(type(key) is dict for key in keys),
             "Expected authored motion keyframe objects.")
        edits.append((node, updated))
        edits.extend((key, local_with_scale(key, ratios)) for key in keys)
        proportions[node_id] = {"ratio": list(ratios), "local_scale": updated["scale"][:],
                                "motion_keys_scaled": len(keys)}

    for dest, local in edits:
        dest["local"] = local
    scene["visual"] = visual
    visual["camera"] = dict(camera)
    if chosen is not None and layers["mode"] == "off":
        del sprites[chosen]
    if instances:
        nodes.extend(instances)
        for instance in instances:
            # Reuse the existing approved texture and sheet metadata. No new
            # visual asset or out-of-engine compositor is involved.
            sprites[instance["id"]] = dict(sprites[chosen])
    return {"camera": dict(camera), "time_ms": time, "node_scales": proportions,
            "particles": {"mode": layers["mode"], "node": chosen,
                          "visible": chosen is not None and layers["mode"] == "authored-sprite",
                          "instance_count": len(instances),
                          "instance_ids": [instance["id"] for instance in instances],
                          "flavor": ("authored-sprite-instances" if instances else
                                     "authored-sprite-layer" if layers["mode"] == "authored-sprite" else "off")}}
