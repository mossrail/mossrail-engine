"""Pure authored face, corrective morph and attachment evaluation for Studio Grade."""

import math
import re

from mossrail_document import fail

PPM = 1_000_000
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
CATEGORIES = frozenset(("eyes", "hair", "clothes", "accessory"))


def _need(ok, message):
    if not ok:
        fail("MR_STUDIO_RIG_FACE", message)


def _id(item):
    return type(item) is str and ID.fullmatch(item) is not None


def _num(item, limit=PPM):
    return type(item) in (int, float) and -limit <= item <= limit


def _weight(item):
    return type(item) is int and 0 <= item <= PPM


def _vector(raw, size):
    return type(raw) is list and len(raw) == size and all(map(_num, raw))


def _mapping(raw, maximum=64):
    return type(raw) is dict and len(raw) <= maximum and all(map(_id, raw))


def evaluate(expressions, corrective, attachments, *, expression_weights,
             joint_angles, joint_matrices, variants):
    """Compose named expressions and signed-angle correctives as unsigned ppm.

    Corrective thresholds can be ascending or descending. Selection leaves
    untagged attachments always present and activates only the matching tagged
    variants. Offsets are joint-local and inherit the entire native affine
    basis (including scale); returned matrices are flat and column-major.
    """
    _need(_mapping(expressions) and _mapping(expression_weights)
          and expression_weights.keys() <= expressions.keys()
          and all(map(_weight, expression_weights.values())),
          "Invalid expressions or active expression weights.")
    _need(_mapping(joint_angles) and all(_num(v, 360) for v in joint_angles.values()),
          "Invalid supplied signed joint angles.")
    _need(_mapping(joint_matrices), "Invalid supplied joint matrix mapping.")
    for matrix in joint_matrices.values():
        _need(_vector(matrix, 16) and [matrix[j] for j in (3, 7, 11, 15)] == [0, 0, 0, 1],
              "Expected flat column-major affine joint matrices.")
    _need(type(variants) is dict and variants.keys() <= CATEGORIES
          and all(map(_id, variants.values())), "Invalid attachment variant selection.")

    # Products stay exact as integer ppm²; round only after composing all
    # expression contributions so splitting one expression doesn't change rounding.
    accumulated = {}
    for name, row in expressions.items():
        _need(_mapping(row) and all(map(_weight, row.values())), "Invalid named expression morph weights.")
        value = expression_weights.get(name, 0)
        for morph, amount in row.items():
            accumulated[morph] = accumulated.get(morph, 0) + value * amount
    _need(len(accumulated) <= 64, "Too many distinct morph targets in expressions.")

    _need(type(corrective) is list and len(corrective) <= 64, "Invalid corrective list.")
    receipts = []
    seen = set()
    for row in corrective:
        _need(type(row) is dict and row.keys() == {"morph", "joint", "start_deg", "end_deg"}
              and _id(row["morph"]) and _id(row["joint"]) and row["joint"] in joint_angles
              and _num(row["start_deg"], 360) and _num(row["end_deg"], 360)
              and row["start_deg"] != row["end_deg"], "Invalid corrective or missing joint angle.")
        morph, joint = row["morph"], row["joint"]
        _need((morph, joint) not in seen, "Duplicate corrective target and joint.")
        seen.add((morph, joint))
        angle, start, end = (joint_angles[joint], row["start_deg"], row["end_deg"])
        # Compare endpoints first so subnormal angle ranges cannot overflow
        # division outside the interpolation interval.
        if (end > start and angle >= end) or (end < start and angle <= end):
            value = PPM
        elif (end > start and angle <= start) or (end < start and angle >= start):
            value = 0
        else:
            value = math.floor((angle - start) / (end - start) * PPM + 0.5)
        accumulated[morph] = accumulated.get(morph, 0) + value * PPM
        receipts.append({"morph": morph, "joint": joint, "angle_deg": angle, "weight_ppm": value})
    _need(len(accumulated) <= 64, "Too many distinct morph targets after correctives.")

    _need(type(attachments) is list and len(attachments) <= 128, "Invalid attachment list.")
    rendered = []
    seen = set()
    known_variants = {}
    required = {"id", "category", "joint", "offset"}
    for row in attachments:
        _need(type(row) is dict and required <= row.keys() <= required | {"variant"}
              and _id(row["id"]) and row["id"] not in seen and type(row["category"]) is str
              and row["category"] in CATEGORIES and _id(row["joint"]) and row["joint"] in joint_matrices
              and _vector(row["offset"], 3) and ("variant" not in row or _id(row["variant"])),
              "Invalid attachment or unresolved joint.")
        name, category, joint, offset = (row[k] for k in ("id", "category", "joint", "offset"))
        seen.add(name)
        variant = row.get("variant")
        if variant is not None:
            known_variants.setdefault(category, set()).add(variant)
            if variants.get(category) != variant:
                continue
        matrix = list(joint_matrices[joint])
        position = [
            matrix[i] * offset[0] + matrix[i + 4] * offset[1] + matrix[i + 8] * offset[2] + matrix[i + 12]
            for i in range(3)
        ]
        matrix[12:15] = position
        rendered.append({"id": name, "category": category, "joint": joint, "matrix": matrix,
                         "position": position, "variant": variant})
    _need(all(value in known_variants.get(category, ()) for category, value in variants.items()),
          "Selected attachment variant is not authored.")
    return {"weights": {key: min(PPM, (value + PPM // 2) // PPM)
                        for key, value in sorted(accumulated.items())},
            "correctives": receipts, "attachments": rendered}
