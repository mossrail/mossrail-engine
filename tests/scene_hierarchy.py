"""CLI proof for invalid graph handling and affine composition."""
from pathlib import Path
import json, math, subprocess, sys, tempfile

engine = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as tmp:
    file = Path(tmp) / "scene.json"
    def run(nodes):
        file.write_text(json.dumps({"version":1,"nodes":nodes}))
        return subprocess.run([engine,"scene-graph","resolve",file],capture_output=True,text=True)

    parent = {"id":"parent","local":{"position":[2,3],"rotation_degrees":90,"scale":[2,3]}}
    child = {"id":"child","parent":"parent","local":{"position":[4,5]}}
    output = run([child,parent])
    assert output.returncode == 0, output.stderr
    w = json.loads(output.stdout)["nodes"][0]["world"]
    assert len(w) == 6 and all(math.isclose(a,b,abs_tol=1e-9) for a,b in zip(w,[0,2,-3,0,-13,11]))
    for n,needle in [([parent,parent],"duplicate"),([child],"missing parent"),
                     ([{"id":"a","parent":"b"},{"id":"b","parent":"a"}],"cycle")]:
        p=run(n)
        assert p.returncode == 1 and not p.stdout and needle in p.stderr.lower(),p
print("Scene graph CLI: hierarchy transform, duplicates, missing parents and cycles")
