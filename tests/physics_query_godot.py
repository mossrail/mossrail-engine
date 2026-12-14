"""Compare only common AABB query semantics with the local Godot 2D server."""
import json
import math
import pathlib
import shutil
import subprocess
import sys
import tempfile

engine = str(pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "build/engine").resolve())
godot = sys.argv[2] if len(sys.argv)>2 else "godot"
oracle = pathlib.Path(__file__).parent / "godot-physics-query"
ray = {"type": "raycast", "from":[0,2], "to":[15,2]}
overlap = {"type": "overlap", "box":[2,1.75,8,3]}
fixture = {
    "colliders": [
        {"id":1,"box":[9,1,2,3],"layer":4,"mask":2},
        {"id":2,"box":[3,1,2,3],"layer":1,"mask":2},
        {"id":3,"box":[1,1,4,3],"layer":2,"mask":1 | 4,"area":True},
    ],
    "queries": [
        ray, {**ray,"mask":4}, {**ray,"exclude":[2]}, {**ray,"mask":0},
        {**ray,"bodies":False,"areas":True}, {**ray,"from":[14,2],"to":[0,2]},
        {**ray,"mask":1,"from":[4,2],"to":[8,2]},
        {**ray,"mask":1,"from":[4,2],"to":[8,2],"hit_from_inside":True},
        {**ray,"from":[4,0],"to":[4,5]}, {**ray,"from":[8,0],"to":[8,5]},
        overlap,{**overlap,"mask":4},{**overlap,"exclude":[2]},
        {**overlap,"areas":True},{**overlap,"bodies":False,"areas":True},
    ]
}

with tempfile.TemporaryDirectory() as d:
    d = pathlib.Path(d)
    shutil.copytree(oracle, d/"project")
    scene = d/"fixture.json"
    scene.write_text(json.dumps(fixture))
    a = subprocess.run([engine,"physics-query",str(scene)],capture_output=True,text=True,timeout=15,check=True)
    b = subprocess.run([godot,"--headless","--path",str(d/"project"),"--script","oracle.gd","--",str(scene)],capture_output=True,text=True,timeout=25)
    if b.returncode:
        raise RuntimeError(b.stdout+"\n"+b.stderr)
    encoded = [line for line in b.stdout.splitlines() if line.startswith('{"results":')]
    assert len(encoded) == 1, b.stdout+"\n"+b.stderr
    a, b = json.loads(a.stdout)["results"], json.loads(encoded[0])["results"]
assert len(a) == len(b) == len(fixture["queries"])
for i, (aa,bb) in enumerate(zip(a,b)):
    if isinstance(aa,dict):
        assert isinstance(bb,dict) and aa["id"]==bb["id"] and aa["area"]==bb["area"], (i,aa,bb)
        for field in ("point","normal"):
            assert all(math.isclose(u,v,abs_tol=1e-4) for u,v in zip(aa[field],bb[field])), (i,aa,bb)
    else:
        assert aa==bb,(i,aa,bb)
version = subprocess.run([godot,"--version"],capture_output=True,text=True,timeout=10,check=True).stdout.strip()
print(f"physics-query: {len(a)} scenarios agree with Godot {version}, common AABB queries only")
