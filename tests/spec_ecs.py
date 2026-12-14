"""Mossrail reflected ECS CLI contract and generational-ID regressions."""
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile

ENGINE = Path(sys.argv[1]).resolve()


def define(type_, **schema):
    return {"op": "define", "type": type_, "fields": schema}


def spawn(alias):
    return {"op": "spawn", "as": alias}


def store(entity, type_, **data):
    return {"op": "set", "entity": entity, "type": type_, "data": data}


def entity_op(verb, entity, **args):
    return {"op": verb, "entity": entity, **args}


def batch(ops, world=None):
    return {"version": 1, "ops": ops} | ({"world": world} if world is not None else {})


def call(doc, *, summary=False, expected_code=None):
    with tempfile.TemporaryDirectory() as tmp:
        input_ = Path(tmp) / "batch.json"
        input_.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")
        args = [str(ENGINE), "ecs", "apply", str(input_)]
        if summary:
            args.append("--summary")
        process = subprocess.run(args, text=True, capture_output=True, timeout=15)
    assert not process.stderr, process.stderr
    response = json.loads(process.stdout)
    if expected_code:
        assert process.returncode == 2 and not response["ok"], response
        assert response["code"] == expected_code, response
        assert "results" not in response and "world" not in response, response
    else:
        assert process.returncode == 0 and response["ok"], response
        assert ("world" in response) != summary
    return response


r = call(batch([
    define("Transform", x="number", y="number"), define("hidden"), define("Label", title="string"),
    spawn("tree"), spawn("player"), store("tree", "Transform", x=20, y=80),
    store("player", "Transform", x=0, y=0),
    store("player", "Label", title="Onça"), store("tree", "hidden"),
    {"op": "query", "all": ["Transform"], "none": ["hidden"], "select": ["Label"]},
    {"op": "query", "all": ["Transform"], "offset": 1, "limit": 1},
    entity_op("destroy", "tree"), entity_op("alive", "tree"),
    spawn("new"), entity_op("alive", "new"),
]))
results = r["results"]
assert results[9]["rows"] == [
    {"entity": {"slot": 1, "generation": 1}, "components": {"Label": {"title": "Onça"}}}
]
assert results[10]["total"] == 2 and results[10]["rows"][0]["entity"]["slot"] == 1
assert not results[12]["alive"] and results[14]["alive"]
assert results[13]["entity"] == {"slot": 0, "generation": 2}
assert call(batch([], r["world"]))["world"] == r["world"]
assert call(batch([{"op": "query", "limit": 0}], r["world"]), summary=True)["results"][0]["total"] == 2
old_tree = results[3]["entity"]
assert call(batch([
    spawn("first"),
    store(old_tree, "Transform", x=0, y=0),
], r["world"]), expected_code="MR_ECS_STALE_ENTITY")["operation_index"] == 1
assert call(batch([entity_op("get", results[13]["entity"], type="Transform")], r["world"]))["results"][0]["data"] is None
call(batch([{"op": "query", "select": ["unknown"]}], r["world"]), expected_code="MR_ECS_UNKNOWN_TYPE")
call(batch([define("Transform", x="number")], r["world"]), expected_code="MR_ECS_DUPLICATE_TYPE")
call(batch([spawn("b"), store("b", "Transform", x=True, y=1)], r["world"]), expected_code="MR_ECS_COMPONENT_SCHEMA")
call(batch([define("a", n="integer"), spawn("b"), store("b", "a", n=1 << 63)], r["world"]),
     expected_code="MR_ECS_COMPONENT_SCHEMA")
call(batch([], {"version": 1, "slots": [[1, False]],
               "types": {"Ghost": {"fields": {}, "rows": [[0, {}]]}}}), expected_code="MR_ECS_INPUT")
call(batch([{"op": "query", "limit": 251}]), expected_code="MR_ECS_INPUT")
call(batch([spawn("test"), spawn("test")]), expected_code="MR_ECS_INPUT")
call("[" * 1200 + "]" * 1200, expected_code="MR_ECS_INPUT")
call('{"version":1,"ops":[}', expected_code="MR_ECS_JSON")
# Generation exhaustion retires the slot rather than wrapping to a stale handle.
edge = {"slot": 0, "generation": (1 << 32) - 1}
rr = call(batch([entity_op("destroy", edge), spawn("replacement")],
                {"version": 1, "slots": [[edge["generation"], True]], "types": {}}))
assert rr["results"][1]["entity"] == {"slot": 1, "generation": 1}
assert rr["world"]["slots"][0] == [0, False]
assert call(batch([], rr["world"]))["world"] == rr["world"]

# Compare many pages and include/exclude permutations against a separate Python oracle.
rng = random.Random(28)
types = ["A", "B", "C", "D", "E"]
requested = [define(t) for t in types]
populations = []
for i in range(120):
    alias = f"entity{i}"
    requested.append(spawn(alias))
    generated = {t for t in types if rng.random() > .46}
    populations.append(generated)
    requested += [store(alias, t) for t in sorted(generated)]
expected = []
for _ in range(100):
    include = rng.sample(types, rng.randrange(3))
    exclude = rng.sample(types, rng.randrange(3))
    offset, limit = rng.randrange(4), rng.randrange(1, 12)
    slots = [i for i, t in enumerate(populations)
             if set(include) <= t and not set(exclude) & t]
    expected.append((len(slots), slots[offset:offset+limit]))
    requested.append({"op": "query", "all": include, "none": exclude,
                      "offset": offset, "limit": limit})
found = call(batch(requested), summary=True)["results"][-100:]
assert [(row["total"], [v["entity"]["slot"] for v in row["rows"]])
        for row in found] == expected
scene = {"version": 1, "nodes": [
    {"id": "Onça", "parent": "Clareira", "local": {"position": [25, 5]}},
    {"id": "Clareira", "local": {"position": [12, 7]}},
]}
scene_query = {"op": "query", "all": ["Parent"], "select": ["SceneNode", "Parent", "WorldAffine2D"]}
view = call(batch([scene_query]) | {"scene": scene}, summary=True)["results"][0]["rows"]
assert len(view) == 1 and view[0]["components"] == {
    "SceneNode": {"id": "Onça"}, "Parent": {"slot": 1, "generation": 1},
    "WorldAffine2D": {"a": 1, "b": 0, "c": 0, "d": 1, "tx": 37, "ty": 12},
}
scene["nodes"][1]["parent"] = "Onça"
call(batch([]) | {"scene": scene}, expected_code="MR_ECS_SCENE_INVALID")
scene["nodes"][1].pop("parent")
call(batch([], r["world"]) | {"scene": scene}, expected_code="MR_ECS_INPUT")
demo = Path(__file__).resolve().parents[1] / "demos/scene-visual/clareira.json"
if demo.is_file():
    original = json.loads(demo.read_text(encoding="utf-8"))
    view = call(batch([{"op": "query", "all": ["SceneNode"], "select": ["SceneNode"]}])
                | {"scene": original}, summary=True)["results"][0]["rows"]
    assert [row["components"]["SceneNode"]["id"] for row in view] == [n["id"] for n in original["nodes"]]
print("ECS: snapshots, stale generations, atomic response, native scene import, and 100 query oracle cases passed")
