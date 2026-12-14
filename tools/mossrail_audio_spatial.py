"""Offline direct-path sound gain, pan and Doppler in bounded score geometry."""
import math

from mossrail_document import fail

MAX_COORDINATE = 1_000_000
MAX_OBSTACLES = 128
REFERENCE_DISTANCE = 12.0
SPEED_OF_SOUND = 343.0
MAX_RADIAL_SPEED = 100.0
CLEAR_CUTOFF = 24_000
FILTERS = {"occlusion": (0.35, 1200), "obstruction": (0.72, 4200)}


def require(ok, message):
    if not ok:
        fail("MR_AUDIO_SPATIAL", message)


def finite(value, maximum=MAX_COORDINATE):
    return type(value) in (float, int) and -maximum <= value <= maximum


def vector(value):
    require(type(value) in (list, tuple) and len(value) == 3 and all(finite(axis) for axis in value),
            "Expected three finite coordinates inside the spatial range.")
    return tuple(float(axis) for axis in value)


def segment_box(start, delta, lo, hi):
    """Intersect the finite center ray with a closed axis-aligned box."""
    enter, leave = 0., 1.
    for origin, move, minimum, maximum in zip(start, delta, lo, hi):
        if move == 0:
            if not minimum <= origin <= maximum:
                return False
            continue
        a, b = (minimum - origin) / move, (maximum - origin) / move
        enter, leave = max(enter, min(a, b)), min(leave, max(a, b))
        if enter > leave:
            return False
    return True


def spatial(listener, source, obstacles):
    """Return direct-path parameters; no room reflections or HRTF are inferred."""
    require(type(listener) is dict and listener.keys() == {"position", "velocity", "yaw"}
            and type(source) is dict and type(obstacles) in (list, tuple)
            and len(obstacles) <= MAX_OBSTACLES and finite(listener["yaw"], 360.0),
            "Invalid spatial listener, source or obstacle listing.")
    orient = math.radians(listener["yaw"])
    origin, listener_velocity = vector(listener["position"]), vector(listener["velocity"])
    source_velocity = vector(source.get("velocity", [0, 0, 0]))
    pan = source.get("pan", 0)
    require(finite(pan, 1), "Authored stereo pan must be between minus one and one.")
    geometry = []
    for row in obstacles:
        require(type(row) is dict and row.keys() == {"min", "max", "kind"}
                and type(row["kind"]) is str and row["kind"] in FILTERS,
                "Expected an occlusion or obstruction box.")
        lo, hi = vector(row["min"]), vector(row["max"])
        require(all(a < b for a, b in zip(lo, hi)), "Acoustic boxes require positive bounds.")
        geometry.append((lo, hi, row["kind"]))
    result = {"gain": 1.0, "pan": float(pan), "doppler": 1.0, "lowpass_hz": CLEAR_CUTOFF,
              "occluded": False, "obstructed": False}
    if "position" not in source:
        return result
    wanted = vector(source["position"])
    delta = tuple(b - a for a, b in zip(origin, wanted))
    length = math.hypot(*delta)
    result["pan"] = 0.0
    if length == 0:
        return result

    horizontal = math.hypot(delta[0], delta[2])
    if horizontal:
        # Native convention yaw=0 looks along +Z, with right along +X.
        center = (math.cos(orient) * delta[0] - math.sin(orient) * delta[2]) / horizontal
        result["pan"] = max(-1.0, min(1.0, center))

    def radial(velocity):
        v = sum(axis * distance / length for axis, distance in zip(velocity, delta))
        return max(-MAX_RADIAL_SPEED, min(MAX_RADIAL_SPEED, v))

    # For the listener→source ray, positive source speed recedes; positive
    # listener speed moves toward the sound. Clamp before dividing.
    ratio = (SPEED_OF_SOUND + radial(listener_velocity)) / (SPEED_OF_SOUND + radial(source_velocity))
    result["doppler"] = max(0.5, min(2.0, ratio))
    result["gain"] = 1.0 / (1.0 + (length / REFERENCE_DISTANCE) ** 2)
    hits = {kind for lo, hi, kind in geometry if segment_box(origin, delta, lo, hi)}
    for kind, (gain, cutoff) in FILTERS.items():
        if kind in hits:
            result["gain"] *= gain
            result["lowpass_hz"] = min(result["lowpass_hz"], cutoff)
    result["occluded"] = "occlusion" in hits
    result["obstructed"] = "obstruction" in hits
    return result
