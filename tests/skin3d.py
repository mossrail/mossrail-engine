#!/usr/bin/env python3
"""CLI contracts and analytic oracles for linear blend skinning."""
import copy
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

engine = Path(sys.argv[1]).resolve()
sqrt = math.sqrt(0.5)
clip = {
    "version": 1, "duration": 2, "loop": True,
    "joints": [{"id": "elbow", "parent": "root", "rest": {"translation": [2, 0, 0]}},
               {"id": "root", "rest": {"translation": [3, 0, 0]}}],
    "tracks": [
        {"joint": "root", "translation": {"keys": [[0, [3, 0, 0]], [1, [4, 0, 0]]]}},
        {"joint": "elbow", "rotation": {"keys": [[0, [0, 0, 0, 1]], [1, [0, 0, sqrt, sqrt]]]}}
    ],
}
doc = {
    "version": 1, "clip": clip,
    "vertices": [
        {"position": [6, 0, 0], "weights": [["root", 1]]},
        {"position": [6, 1, 0], "weights": [["elbow", 1]]},
        {"position": [6, 0, 1], "weights": [["root", .4], ["elbow", .4]]}
    ],
    "triangles": [[0, 1, 2]],
}

def compare(actual, expected):
    assert len(actual) == len(expected), actual
    for row, target in zip(actual, expected):
        assert all(math.isclose(x, y, abs_tol=1e-10, rel_tol=1e-10) for x, y in zip(row, target)), (row, target)

with tempfile.TemporaryDirectory() as temp:
    path = Path(temp) / "skin.json"

    def execute(spec, times):
        path.write_text(json.dumps(spec))
        return subprocess.run([str(engine), "pose3d", "skin", "--in", str(path),
                               *[a for t in times for a in ("--time", str(t))]],
                              capture_output=True, text=True)

    proc = execute(doc, [0, 1, -1, 3, 2, .5])
    assert proc.returncode == 0, proc.stderr
    obj = json.loads(proc.stdout)
    assert obj["triangles"] == doc["triangles"]
    bind = [v["position"] for v in doc["vertices"]]
    exact = [[7, 0, 0], [5, 1, 0], [6.5, .5, 1]]
    for i in (0, 4):
        compare(obj["samples"][i]["vertices"], bind)
    for i in (1, 2, 3):
        compare(obj["samples"][i]["vertices"], exact)
    compare(obj["samples"][5]["vertices"], [
        [6.5, 0, 0], [5.5, 2*sqrt, 0], [6+.5*sqrt, .5*sqrt, 1]])
    assert execute(doc, [0, 1, -1, 3, 2, .5]).stdout == proc.stdout

    # Rest matrices are derived without animation, and apply no extra transform.
    # This bind contains shear (non-uniform parent scale * rotated child).
    sheared = copy.deepcopy(doc)
    sheared["clip"]["tracks"] = []
    sheared["clip"]["joints"][1]["rest"]["scale"] = [2., .25, -3.]
    theta = math.pi/8
    sheared["clip"]["joints"][0]["rest"]["rotation"] = [0, 0, math.sin(theta), math.cos(theta)]
    sheared["clip"]["joints"][0]["rest"]["scale"] = [1., 3., 2.]
    s = execute(sheared, [0])
    assert s.returncode == 0, s.stderr
    compare(json.loads(s.stdout)["samples"][0]["vertices"], bind)

    cases = [
        ("version", lambda d: d.update(version=2)),
        ("unknown joint", lambda d: d["vertices"][0].update(weights=[["missing", 1]])),
        ("Duplicate", lambda d: d["vertices"][0].update(weights=[["root", 1], ["root", .1]])),
        ("weight must", lambda d: d["vertices"][0].update(weights=[["root", 0]])),
        ("weight must", lambda d: d["vertices"][0].update(weights=[["root", 2]])),
        ("array size", lambda d: d["vertices"][0].update(weights=[])),
        ("array size", lambda d: d["vertices"][0].update(weights=[["root", 1]]*5)),
        ("triangle", lambda d: d.update(triangles=[[0, 4]])),
        ("out of range", lambda d: d.update(triangles=[[0, 2, -1]])),
        ("out of range", lambda d: d.update(triangles=[[0, 2, 12345678901234567890]])),
        ("out of range", lambda d: d.update(triangles=[[0, 1, 1.5]])),
        ("repeats", lambda d: d.update(triangles=[[0, 1, 1]])),
        ("Singular", lambda d: d["clip"]["joints"][1]["rest"].update(scale=[0, 1, 2])),
    ]
    for error, mutate in cases:
        case = copy.deepcopy(doc)
        mutate(case)
        bad = execute(case, [0])
        assert bad.returncode and not bad.stdout and error in bad.stderr, bad
    bad = execute(doc, [0]*257)
    assert bad.returncode and not bad.stdout and "Too many" in bad.stderr
    unused_singular = copy.deepcopy(doc)
    unused_singular["clip"]["joints"].append({"id": "unused", "rest": {"scale": [0, 1, 1]}})
    assert execute(unused_singular, [0]).returncode == 0
    shifted_first_key=copy.deepcopy(doc)
    shifted_first_key["clip"]["tracks"][0]["translation"]["keys"]=[[0,[5,0,0]]]
    s=execute(shifted_first_key,[0])
    assert s.returncode==0, s.stderr
    compare(json.loads(s.stdout)["samples"][0]["vertices"], [[x+2,y,z] for x,y,z in bind])
print("Skin3D: bind, weighted poses, parent shear, loops, determinism, 14 rejected inputs")
