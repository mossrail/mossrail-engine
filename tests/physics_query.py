"""End-to-end masks, nearest-hit and area semantics of 'engine physics-query'."""
import json
import pathlib
import subprocess
import sys
import tempfile

engine = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "build/engine").resolve()

def run(scene, ok=True):
    with tempfile.TemporaryDirectory() as d:
        source = pathlib.Path(d, "scene.json")
        source.write_text(json.dumps(scene))
        p = subprocess.run([str(engine), "physics-query", str(source)], capture_output=True, text=True)
    if ok:
        assert p.returncode == 0, p.stderr
        return json.loads(p.stdout)["results"]
    assert p.returncode == 2 and "physics-query:" in p.stderr and not p.stdout, p
    return p.stderr

colliders = [
    {"id": 9, "box": [9, 1, 2, 3], "layer": 4, "mask": 2},
    {"id": 3, "box": [3, 1, 2, 3], "layer": 1, "mask": 2},
    {"id": 2, "box": [3, 1, 2, 3], "layer": 1, "mask": 8},
    {"id": 5, "box": [1, 1, 4, 3], "layer": 2, "mask": 1 | 4, "area": True},
    {"id": 1, "box": [3, 1, 2, 3], "layer": 0},
    {"id": 7, "box": [4, 2, 2, 3], "layer": 1, "mask": 2, "area": True},
]
ray = {"type": "raycast", "from": [0, 2], "to": [12, 2]}
ov = {"type": "overlap", "box": [1, 1, 4, 4]}
res = run({"colliders": colliders, "queries": [
    ray,
    {**ray, "mask": 4},
    {**ray, "exclude": [2, 3]},
    {**ray, "source_layer": 2},
    {**ray, "mask": 0},
    {**ray, "bodies": False, "areas": True},
    {**ray, "mask": 1, "from": [6, 2], "to": [1, 2]},
    {**ray, "mask": 1, "from": [4, 2], "to": [8, 2]},
    {**ray, "mask": 1, "from": [4, 2], "to": [8, 2], "hit_from_inside": True},
    {**ray, "mask": 1, "from": [4, 2], "to": [4, 2], "hit_from_inside": True},
    {**ray, "mask": 1, "from": [2, 0], "to": [3, 1]},
    {**ray, "mask": 1, "from": [3, 2], "to": [1, 2]},
    {**ray, "mask": 1, "from": [3, 2], "to": [6, 2]},
    {**ray, "mask": 1, "from": [4, 0], "to": [4, 5]},
    {**ray, "mask": 1, "from": [6, 0], "to": [6, 5]},
    ov,
    {**ov, "areas": True},
    {**ov, "box": [5, 1, 1, 1]},  # boundary contact alone is not overlap
    {"type": "areas", "previous": [[5, 2], [5, 2], [5, 9]]},
    {"type": "areas", "monitor_areas": True},
]})
assert res[0] == {"id": 2, "fraction": .25, "point": [3, 2], "normal": [-1, 0], "area": False}
assert [v["id"] if v else None for v in res[:7]] == [2, 9, 9, 3, None, 5, 2]
assert res[6]["point"] == [5, 2] and res[6]["normal"] == [1, 0]
assert res[7] is None and res[8]["fraction"] == 0 and res[8]["normal"] == [0, 0]
assert res[9] == res[8]
assert res[10]["fraction"] == 1 and res[10]["normal"] == [-1, 0] and res[10]["point"] == [3, 1]
assert res[11] is None and res[12]["fraction"] == 0 and res[12]["normal"] == [-1, 0]
assert res[13]["normal"] == [0, -1] and res[14] is None
assert res[15:18] == [[2, 3], [2, 3, 5, 7], []]
assert res[18] == {"current": [[5, 2], [5, 3]], "entered": [[5, 3]], "exited": [[5, 9]]}
assert res[19] == {"current": [[5, 2], [5, 3], [5, 7], [7, 5]],
                   "entered": [[5, 2], [5, 3], [5, 7], [7, 5]], "exited": []}

for bad in [
    {"colliders": colliders + [colliders[0]], "queries": [ray]},
    {"colliders": [{"id": 0, "box": [0, 0, 1, 1]}], "queries": [ray]},
    {"colliders": [{"id": 1, "box": [0, 0, -1, 1]}], "queries": [ray]},
    {"colliders": [{"id": 1, "box": [1e20, 0, 1, 1]}], "queries": [ray]},
    {"colliders": colliders, "queries": [{**ray, "mask": 2**32}]},
    {"colliders": colliders, "queries": [{**ray, "mask": -1}]},
    {"colliders": colliders, "queries": [{**ray, "from": [0]}]},
    {"colliders": colliders, "queries": [{"type": "polygon"}]},
    {"colliders": {}, "queries": []},
]:
    run(bad, ok=False)

heavy_shapes = [{"id": i+1, "box": [0, 0, 1, 1], "area": True} for i in range(1001)]
assert "work budget" in run({"colliders": heavy_shapes, "queries": [{"type": "areas"}]}, ok=False)
print("physics-query: 20 queries, 9 malformed inputs, and work-budget limit pass")
