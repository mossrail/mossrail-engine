"""Compare track interpolation and hierarchical world poses in an equivalent Godot fixture."""
import json,math,os,shutil,subprocess,sys,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
engine=Path(sys.argv[1]).resolve()
godot=os.getenv("GODOT") or shutil.which("godot")
assert godot
times=["0","0.125","0.25","0.5","0.875","1","1.25","1.5","1.99","2","2.25"]
args=[str(engine),"pose3d","sample","--in",str(root/"demos/pose3d/arm.json"),"--json"]
for t in times:args+=["--time",t]
poses=json.loads(subprocess.check_output(args))["samples"]
with tempfile.TemporaryDirectory() as d:
    project=Path(d)/"project"
    shutil.copytree(root/"tests/godot-pose3d",project)
    e=dict(os.environ,XDG_DATA_HOME=d,XDG_CACHE_HOME=d,XDG_CONFIG_HOME=d)
    p=subprocess.run([godot,"--headless","--path",str(project),"--script","oracle.gd","--",*times],
                     check=True,capture_output=True,text=True,timeout=45,env=e)
    wanted=json.loads(next(x[6:] for x in p.stdout.splitlines() if x.startswith("POSES:")))
assert len(wanted)==len(poses)
for s,w in zip(poses,wanted):
    for a,b in zip(s["world"],w):
        assert all(math.isclose(x,y,abs_tol=1e-5) for x,y in zip(a,b)),(a,b,s["time"])
print(f"Godot pose: {len(times)} samples × 3 joint matrices match within 1e-5 (not skeletal deformation)")
