"""Exact additive 3D translations for bounded, locally rebased scene fragments."""
from decimal import Decimal, localcontext
import heapq
import re

from mossrail_document import Fault


SCHEMA = "MR_ANCHORED_SCHEMA"
REFERENCE = "MR_ANCHORED_REFERENCE"
BOUNDS = "MR_ANCHORED_BOUNDS"
MAX_ORIGIN = 10**16
MAX_LOCAL = 10**6
MAX_INSTANCES = 64
MAX_ROWS = 4096
MAX_GROUPS = 32
MICRO = Decimal("0.000001")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
QUALIFIED = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\.[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
EXACT = re.compile(r"[+-]?(?:0|[1-9][0-9]{0,16})(?:\.[0-9]{1,6})?\Z")


def need(condition, explanation, code=SCHEMA):
    if not condition:
        raise Fault(code, explanation)


def identifier(value, pattern=NAME):
    return type(value) is str and pattern.fullmatch(value) is not None


def vector(value, *, anchored):
    need(type(value) is list and len(value) == 3, "Expected a three-axis translation vector.")
    out = []
    for item in value:
        if anchored:
            need(type(item) is int or type(item) is str and EXACT.fullmatch(item) is not None,
                 "Instance and snapshot origins require exact integer or plain decimal axes.")
            if type(item) is int:
                need(-MAX_ORIGIN <= item <= MAX_ORIGIN, "Exact origin is outside its bound.", BOUNDS)
            number = Decimal(item)
            need(abs(number) <= MAX_ORIGIN, "Exact origin is outside its bound.", BOUNDS)
        else:
            need(type(item) in (float, int), "Authored local axes must be numeric.")
            need(-MAX_LOCAL <= item <= MAX_LOCAL, "Authored local axis is non-finite or outside its bound.", BOUNDS)
            number = Decimal(str(item))
        need(number == number.quantize(MICRO), "Coordinates must fit the authored six-decimal grid.", BOUNDS)
        out.append(number)
    return tuple(out)


def plus(a, b):
    return tuple(x + y for x, y in zip(a, b))


def subtract(a, b):
    return tuple(x - y for x, y in zip(a, b))


def spelling(number):
    if not number:
        return "0"
    value = format(number, "f")
    return value.rstrip("0").rstrip(".") if "." in value else value


def numeric(values):
    need(all(abs(value) <= MAX_LOCAL for value in values),
         "Rebased geometry exceeds the local numeric projection bound.", BOUNDS)
    return [int(value) if value == value.to_integral_value() else float(value) for value in values]


def compose(documents, origin):
    """Compose selected instances using exact decimal translation, then rebase."""
    need(type(documents) is list and len(documents) <= MAX_INSTANCES,
         "Expected a bounded list of selected scene instances.")
    with localcontext() as context:
        context.prec = 40
        target_origin = vector(origin, anchored=True)
        return _compose(documents, target_origin)


def _compose(documents, target_origin):
    instance_ids, used = set(), set()
    nodes, bounds = {}, {"boxes": {}, "volumes": {}}
    row_count = 0

    def use(instance, row):
        need(identifier(row.get("id")), "Invalid authored spatial ID.")
        qualified = instance + "." + row["id"]
        need(qualified not in used, "Spatial IDs must be unique within each instance namespace.")
        used.add(qualified)
        return qualified

    for document in documents:
        need(type(document) is dict and document.keys() == {"instance", "origin", "fragment"}
             and identifier(document["instance"]) and document["instance"] not in instance_ids,
             "Expected distinct selected instance descriptors.")
        instance = document["instance"]
        instance_ids.add(instance)
        anchor = vector(document["origin"], anchored=True)
        fragment = document["fragment"]
        need(type(fragment) is dict and fragment.keys() == {"version", "nodes", "boxes", "volumes"}
             and type(fragment["version"]) is int and fragment["version"] == 1
             and all(type(fragment[key]) is list for key in ("nodes", "boxes", "volumes")),
             "Expected an exact authored v1 scene fragment.")
        row_count += sum(len(fragment[key]) for key in ("nodes", "boxes", "volumes"))
        need(row_count <= MAX_ROWS, "Selected spatial records exceed the composition budget.")

        for raw in fragment["nodes"]:
            need(type(raw) is dict and raw.keys() == {"id", "kind", "at", "parent", "persistent", "layer", "groups"}
                 and raw["kind"] in ("2d", "3d") and type(raw["persistent"]) is bool
                 and identifier(raw["layer"]) and type(raw["groups"]) is list and len(raw["groups"]) <= MAX_GROUPS
                 and all(identifier(group) for group in raw["groups"])
                 and len(set(raw["groups"])) == len(raw["groups"]), "Invalid authored node metadata.")
            key = use(instance, raw)
            parent = raw["parent"]
            if parent is not None:
                need(identifier(parent) or identifier(parent, QUALIFIED), "Invalid parent reference.", REFERENCE)
                if "." not in parent:
                    parent = instance + "." + parent
            nodes[key] = {"kind": raw["kind"], "parent": parent, "offset": vector(raw["at"], anchored=False),
                          "persistent": raw["persistent"], "layer": raw["layer"],
                          "groups": list(raw["groups"]), "anchor": anchor}

        for kind, table in bounds.items():
            for raw in fragment[kind]:
                need(type(raw) is dict and raw.keys() == {"id", "min", "max"}, "Invalid authored world bounds.")
                key = use(instance, raw)
                lower, upper = (vector(raw[name], anchored=False) for name in ("min", "max"))
                need(all(lo < hi for lo, hi in zip(lower, upper)), "World bounds must have positive extent.", BOUNDS)
                table[key] = {
                    "id": key, "min": numeric(subtract(plus(anchor, lower), target_origin)),
                    "max": numeric(subtract(plus(anchor, upper), target_origin)),
                }

    children = {key: [] for key in nodes}
    ready = []
    for key, node in nodes.items():
        parent = node["parent"]
        if parent is None:
            heapq.heappush(ready, key)
        else:
            need(parent in nodes, "A selected node references a missing parent.", REFERENCE)
            children[parent].append(key)

    exact_world, rebased = {}, {}
    while ready:
        key = heapq.heappop(ready)
        node = nodes[key]
        parent, offset = node["parent"], node["offset"]
        world = plus(node["anchor"] if parent is None else exact_world[parent], offset)
        exact_world[key] = world
        rebased[key] = {"kind": node["kind"], "position": numeric(subtract(world, target_origin)),
                        "parent": parent, "local": numeric(offset), "persistent": node["persistent"],
                        "layer": node["layer"], "groups": node["groups"]}
        for child in children[key]:
            heapq.heappush(ready, child)
    need(len(rebased) == len(nodes), "Selected node hierarchy contains a directed cycle.", REFERENCE)
    return {"origin": [spelling(number) for number in target_origin],
            "nodes": dict(sorted(rebased.items())),
            **{kind: [table[key] for key in sorted(table)] for kind, table in bounds.items()}}
