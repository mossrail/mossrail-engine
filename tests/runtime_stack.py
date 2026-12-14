"""A single native engine process composes animation + scene + overlaps."""
from pathlib import Path
import json, math, os, shutil, subprocess, sys, tempfile

binary = Path(sys.argv[1]).resolve()
cmd = [str(binary), "runtime-check"]
a = subprocess.check_output(cmd)
assert a == subprocess.check_output(cmd)
rows = json.loads(a)
expected_contact = [False,False,False,True,True,True,True,False,False]
assert len(rows) == len(expected_contact)
for i, row in enumerate(rows):
    assert math.isclose(row["world"][0],20,abs_tol=1e-9)
    assert math.isclose(row["world"][1],10+i,abs_tol=1e-9)
    assert row["overlap"] is expected_contact[i]
    assert row["enter"] is (i==3) and row["exit"] is (i==7)
    assert row["markers"] == (["footfall"] if i==4 else [])
print("Runtime stack: 9 deterministic frames; world transform, query, enter/exit and animation marker")
if "--godot" in sys.argv[2:]:
    godot = os.getenv("GODOT") or shutil.which("godot") or shutil.which("godot4")
    assert godot, "Configure GODOT"
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        p = root/"project"
        shutil.copytree(Path(__file__).resolve().parent/"godot-runtime",p,ignore=shutil.ignore_patterns(".godot"))
        e = dict(os.environ,XDG_DATA_HOME=d,XDG_CACHE_HOME=d,XDG_CONFIG_HOME=d)
        output = subprocess.run([godot,"--headless","--path",str(p),"--script","oracle.gd"],
                                check=True,capture_output=True,text=True,timeout=60,env=e)
        ref = json.loads(next(s[7:] for s in output.stdout.splitlines() if s.startswith("ORACLE:")))
    assert len(ref) == len(rows)
    for (x,y,hit),row in zip(ref,rows):
        assert math.dist((x,y),row["world"]) < 1e-5 and hit == row["overlap"]
    print("Godot: 9/9 matching positions and AABB overlaps (Node2D, Animation, Rect2)")
