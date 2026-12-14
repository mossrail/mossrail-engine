"""Typed structural deltas for native Mossrail ECS snapshots."""
import hashlib
import json
import math
import re

from mossrail_document import Fault, fail

SCHEMA = "mossrail.ecs-delta/v1"
NAME = re.compile(r"[A-Za-z0-9_.-]{1,64}\Z")
SHA = re.compile(r"[0-9a-f]{64}\Z")
FIELD_KINDS = {"boolean", "integer", "number", "string"}
MAX_SLOTS = 100_000
MAX_ROWS = 400_000
MAX_TYPES = 256
MAX_BYTES = 8 * 1024 * 1024
MAX_PATCH = MAX_BYTES * 2
U32 = 2**32 - 1


def need(ok, kind, message):
    if not ok:
        fail("MR_ECS_DELTA_" + kind, message)


def integer(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def name(value):
    return type(value) is str and NAME.fullmatch(value) is not None


def canonical(value):
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False,
                          separators=(",", ":")).encode("ascii")
    except (TypeError, ValueError, RecursionError) as exc:
        raise Fault("MR_ECS_DELTA_SCHEMA", "ECS data is not representable as bounded finite JSON.") from exc


def sha(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def fields(value):
    need(type(value) is dict and len(value) <= 32 and all(name(key) and type(kind) is str
         and kind in FIELD_KINDS for key, kind in value.items()), "SCHEMA", "Invalid ECS field schema.")
    return dict(sorted(value.items()))


def field_value(value, kind):
    if kind == "boolean":
        return type(value) is bool
    if kind == "integer":
        return integer(value, -2**63, 2**63 - 1)
    if kind == "number":
        return integer(value, -2**63, 2**64 - 1) or type(value) is float and math.isfinite(value)
    if type(value) is not str or len(value) > 1024:
        return False
    try:
        return len(value.encode("utf-8")) <= 1024
    except UnicodeError:
        return False


def payload(value, schema):
    need(type(value) is dict and value.keys() == schema.keys()
         and all(field_value(value[key], kind) for key, kind in schema.items()), "SCHEMA",
         "Component row does not match its exact scalar field schema.")
    return {key: value[key] for key in schema}


def slot(value):
    need(type(value) is list and len(value) == 2 and integer(value[0], 0, U32)
         and type(value[1]) is bool and (value[0] or not value[1]),
         "SCHEMA", "Invalid native generation/alive slot row.")
    return list(value)


def world(value):
    need(type(value) is dict and value.keys() == {"version", "slots", "types"}
         and type(value["version"]) is int and value["version"] == 1
         and type(value["slots"]) is list and len(value["slots"]) <= MAX_SLOTS
         and type(value["types"]) is dict and len(value["types"]) <= MAX_TYPES
         and all(name(key) for key in value["types"]), "SCHEMA", "Invalid native ECS snapshot shape.")
    source_slots = [slot(row) for row in value["slots"]]
    source_types = {}
    total = 0
    for key, component in sorted(value["types"].items()):
        need(type(component) is dict and component.keys() == {"fields", "rows"}
             and type(component["rows"]) is list, "SCHEMA", "Invalid native component type record.")
        schema = fields(component["fields"])
        total += len(component["rows"])
        need(total <= MAX_ROWS, "LIMIT", "ECS component row budget exceeded.")
        after = -1
        rows = []
        for record in component["rows"]:
            need(type(record) is list and len(record) == 2
                 and integer(record[0], after + 1, len(source_slots) - 1)
                 and source_slots[record[0]][1], "SCHEMA",
                 "ECS component rows must be ordered, unique and on live slots.")
            after = record[0]
            rows.append([after, payload(record[1], schema)])
        source_types[key] = {"fields": schema, "rows": rows}
    result = {"version": 1, "slots": source_slots, "types": source_types}
    need(len(canonical(result)) <= MAX_BYTES, "LIMIT", "ECS snapshot exceeds its byte budget.")
    return result


def transition(old, new):
    before, alive = old
    after, now_alive = new
    if before == 0:
        return after == 0 and not now_alive
    if after == 0:
        return not now_alive
    if after == before:
        return not alive or now_alive
    return after > before


def delta(base, current):
    """Return a minimal generation-aware patch, not a replacement snapshot."""
    base, current = world(base), world(current)
    older, newer = base["slots"], current["slots"]
    need(len(newer) >= len(older), "TRANSITION", "A live ECS world cannot truncate its slot table.")
    slots = []
    for index, new in enumerate(newer):
        if index < len(older):
            old = older[index]
            need(transition(old, new), "TRANSITION", "Unsupported ECS slot generation transition.")
            if old == new:
                continue
        slots.append([index, *new])

    source_types, target_types = base["types"], current["types"]
    need(source_types.keys() <= target_types.keys(), "TRANSITION", "Native component definitions cannot be removed.")
    types = {}
    for typename, record in target_types.items():
        source = source_types.get(typename)
        schema = record["fields"]
        if source is not None:
            need(source["fields"] == schema, "TRANSITION", "Native component definitions cannot change.")
        prior = {} if source is None else dict(source["rows"])
        after = dict(record["rows"])
        deletes = [[index, older[index][0]] for index in prior if index not in after]
        upserts = []
        for index, value in after.items():
            if index not in prior or older[index][0] != newer[index][0] or canonical(prior[index]) != canonical(value):
                upserts.append([index, newer[index][0], value])
        if source is None or deletes or upserts:
            types[typename] = {"deletes": deletes, "upserts": upserts}
            if source is None:
                types[typename]["fields"] = schema

    receipt = {"schema": SCHEMA, "base_sha256": sha(base), "result_sha256": sha(current),
               "slots": slots, "types": types}
    need(len(canonical(receipt)) <= MAX_PATCH, "LIMIT", "ECS delta exceeds its byte budget.")
    return receipt


def apply(base, receipt):
    """Validate a pinned patch and reproduce exactly its canonical world."""
    original = world(base)
    need(type(receipt) is dict and receipt.keys() == {"schema", "base_sha256", "result_sha256", "slots", "types"}
         and receipt["schema"] == SCHEMA and all(type(receipt[key]) is str and SHA.fullmatch(receipt[key])
         for key in ("base_sha256", "result_sha256"))
         and type(receipt["slots"]) is list and len(receipt["slots"]) <= MAX_SLOTS
         and type(receipt["types"]) is dict and len(receipt["types"]) <= MAX_TYPES
         and all(name(key) for key in receipt["types"]), "SCHEMA", "Invalid ECS delta envelope.")
    need(sha(original) == receipt["base_sha256"], "BASE", "ECS delta does not match the exact base snapshot.")

    source = original["slots"]
    slots = [row[:] for row in source]
    previous = -1
    for update in receipt["slots"]:
        need(type(update) is list and len(update) == 3 and integer(update[0], previous + 1, MAX_SLOTS - 1),
             "SCHEMA", "Slot updates must be ordered and unique.")
        index = previous = update[0]
        new = slot(update[1:])
        if index < len(source):
            need(source[index] != new and transition(source[index], new), "TRANSITION",
                 "Invalid or redundant generation change.")
            slots[index] = new
        else:
            need(index == len(slots), "TRANSITION", "New slots must be appended without gaps.")
            slots.append(new)

    origin_types = original["types"]
    need(len(origin_types.keys() | receipt["types"].keys()) <= MAX_TYPES, "LIMIT",
         "Replicated component type budget exceeded.")
    result_types = {}
    total_ops = 0
    for typename in sorted(origin_types.keys() | receipt["types"].keys()):
        old = origin_types.get(typename)
        patch = receipt["types"].get(typename)
        change = typename in receipt["types"]
        schema = old["fields"] if old is not None else None
        rows = dict(old["rows"]) if old is not None else {}
        replaced = set()
        if change:
            exact = {"deletes", "upserts"} | ({"fields"} if old is None else set())
            need(type(patch) is dict and patch.keys() == exact and
                 all(type(patch[key]) is list for key in ("deletes", "upserts")), "SCHEMA",
                 "Invalid component delta operation lists or type definition.")
            total_ops += len(patch["deletes"]) + len(patch["upserts"])
            need(total_ops <= MAX_ROWS * 2, "LIMIT", "ECS delta operation budget exceeded.")
            if old is None:
                schema = fields(patch["fields"])
            else:
                need(bool(patch["deletes"] or patch["upserts"]), "SCHEMA", "Redundant unchanged component delta.")
            deleted = set()
            before = -1
            for row in patch["deletes"]:
                need(type(row) is list and len(row) == 2 and integer(row[0], before + 1, len(source) - 1)
                     and row[0] in rows and integer(row[1], 1, U32) and source[row[0]][0] == row[1],
                     "TRANSITION", "Component delete does not name the exact live base generation.")
                before = row[0]
                deleted.add(before)
                del rows[before]
            before = -1
            for row in patch["upserts"]:
                need(type(row) is list and len(row) == 3 and integer(row[0], before + 1, len(slots) - 1)
                     and row[0] not in deleted and integer(row[1], 1, U32) and slots[row[0]] == [row[1], True],
                     "TRANSITION", "Component upsert does not name the exact live result generation.")
                before = row[0]
                value = payload(row[2], schema)
                need(before not in rows or source[before][0] != row[1]
                     or canonical(value) != canonical(rows[before]), "SCHEMA", "Redundant component replacement.")
                rows[before] = value
                replaced.add(before)
        for index in rows:
            if index not in replaced:
                need(slots[index] == source[index], "TRANSITION",
                     "A component row cannot be carried into another slot generation.")
        result_types[typename] = {"fields": schema, "rows": [[index, value] for index, value in sorted(rows.items())]}

    result = world({"version": 1, "slots": slots, "types": result_types})
    need(len(canonical(receipt)) <= MAX_PATCH, "LIMIT", "ECS delta exceeds its byte budget.")
    need(sha(result) == receipt["result_sha256"], "CHECKSUM", "Replicated state does not match its expected SHA-256.")
    return result


def select(world_value, types):
    """Project named types only; keep all entity slots and generations."""
    result = world(world_value)
    need(type(types) in (tuple, list) and len(types) <= MAX_TYPES and
         all(name(key) and key in result["types"] for key in types) and len(set(types)) == len(types),
         "SCHEMA", "Expected distinct known types in the ECS projection.")
    result["types"] = {key: result["types"][key] for key in sorted(types)}
    return result
