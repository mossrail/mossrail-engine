"""Check explicit spatial invariants against ordered native telemetry frames."""
import math
import re

from mossrail_document import Fault

CODE = "MR_GAMEPLAY_SCHEMA"
MAX_FRAMES = 100_000
MAX_COORDINATE = 1_000_000_000
MAX_COLLISIONS = MAX_FRAMES * 1024
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")
REQUIRED = {"kind", "id", "entity", "bounds", "max_stationary_frames",
            "fall_velocity_threshold", "max_fall_frames"}


def need(ok, message):
    if not ok:
        raise Fault(CODE, message)


def identifier(value):
    return type(value) is str and ID.fullmatch(value) is not None


def number(value):
    return type(value) in (int, float) and -MAX_COORDINATE <= value <= MAX_COORDINATE and (
        type(value) is int or math.isfinite(value)
    )


def numeric_array(value, size):
    return type(value) is list and len(value) == size and all(number(x) for x in value)


def integer(value, maximum):
    return type(value) is int and 0 <= value <= maximum


def evaluate(frames, check):
    """Evaluate one authored spatial rule with the earliest frame-level failure."""
    need(type(check) is dict and check.keys() in (REQUIRED, REQUIRED | {"max_collisions"})
         and check["kind"] == "spatial" and identifier(check["id"]) and identifier(check["entity"]),
         "Invalid spatial gameplay check fields.")
    bounds = check["bounds"]
    stationary_cap, fall_cap = check["max_stationary_frames"], check["max_fall_frames"]
    threshold, collision_cap = check["fall_velocity_threshold"], check.get("max_collisions")
    need(numeric_array(bounds, 4) and bounds[0] < bounds[2] and bounds[1] < bounds[3]
         and integer(stationary_cap, MAX_FRAMES) and integer(fall_cap, MAX_FRAMES)
         and number(threshold) and threshold > 0
         and ("max_collisions" not in check or integer(collision_cap, MAX_COLLISIONS)),
         "Invalid spatial gameplay thresholds or coordinate bounds.")
    need(type(frames) is list and 1 <= len(frames) <= MAX_FRAMES, "Expected a nonempty bounded frame list.")

    first_failure = None
    missing_frames = out_of_bounds_frames = missing_velocity_frames = 0
    stationary = falling = longest_stationary = longest_fall = 0
    previous_frame = previous_pivot = None
    collisions = 0
    collision_frames = 0

    def fail(frame, reason, **detail):
        nonlocal first_failure
        if first_failure is None:
            first_failure = {"frame": frame, "reason": reason, **detail}

    for index, record in enumerate(frames):
        need(type(record) is dict and type(record.get("entities")) is list,
             "Invalid spatial gameplay frame.")
        frame = record.get("frame", index)
        need(integer(frame, MAX_FRAMES - 1) and (previous_frame is None or frame == previous_frame + 1),
             "Spatial gameplay frames must be consecutive.")
        previous_frame = frame
        matches = [item for item in record["entities"]
                   if type(item) is dict and item.get("id") == check["entity"]]
        need(len(matches) <= 1, "Ambiguous spatial gameplay entity.")
        if not matches:
            missing_frames += 1
            previous_pivot = None
            stationary = falling = 0
            fail(frame, "missing_entity")
        else:
            entity = matches[0]
            pivot, aabb = entity.get("pivot"), entity.get("aabb")
            velocity = entity.get("velocity")
            need(numeric_array(pivot, 2) and numeric_array(aabb, 4) and aabb[2] >= 0 and aabb[3] >= 0
                 and ("velocity" not in entity or numeric_array(velocity, 2)),
                 "Invalid spatial entity pivot, AABB or velocity.")
            x, y, w, h = aabb
            min_x, min_y, max_x, max_y = bounds
            if not (min_x <= x and min_y <= y and x + w <= max_x and y + h <= max_y):
                out_of_bounds_frames += 1
                fail(frame, "out_of_bounds", aabb=list(aabb))
            stationary = stationary + 1 if pivot == previous_pivot else 1
            longest_stationary = max(longest_stationary, stationary)
            previous_pivot = pivot
            if stationary_cap and stationary > stationary_cap:
                fail(frame, "stationary_streak", frames=stationary)
            if velocity is None:
                missing_velocity_frames += 1
                falling = 0
                if fall_cap:
                    fail(frame, "missing_velocity")
            else:
                falling = falling + 1 if velocity[1] >= threshold else 0
                longest_fall = max(longest_fall, falling)
                if fall_cap and falling > fall_cap:
                    fail(frame, "fall_streak", frames=falling, velocity_y=velocity[1])

        contacts = record.get("collisions")
        need(("collisions" not in record and collision_cap is None) or type(contacts) is list,
             "Expected frame collision observations for the spatial collision bound.")
        if contacts is not None:
            collision_frames += 1
            collisions += len(contacts)
            if collision_cap is not None and collisions > collision_cap:
                fail(frame, "collision_budget", collisions=collisions)

    return {
        "passed": first_failure is None,
        "evidence": {
            "frame_count": len(frames),
            "missing_frames": missing_frames,
            "out_of_bounds_frames": out_of_bounds_frames,
            "missing_velocity_frames": missing_velocity_frames,
            "longest_stationary_frames": longest_stationary,
            "longest_fall_frames": longest_fall,
            "collisions": collisions if collision_frames == len(frames) else None,
            "first_failure": first_failure,
        },
    }
