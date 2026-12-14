"""Scene graph CLI contract, including numerical composition and malformed graphs."""
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

engine = Path(sys.argv[1]).resolve()

def close(actual, expected):
    assert len(actual) == 6
    assert all(math.isclose(a, b, rel_tol=1e-10, abs_tol=1e-9) for a,b in zip(actual,expected)), (actual,expected)

with tempfile.TemporaryDirectory() as tmp:
    file = Path(tmp) / "graph.json"
    def cli(doc, error=None):
        file.write_text(json.dumps(doc), encoding="utf-8")
        result = subprocess.run([engine,"scene-graph","resolve",file],text=True,capture_output=True,timeout=12)
        if error:
            assert result.returncode != 0 and error.lower() in result.stderr.lower() and not result.stdout, result
            return None
        assert result.returncode == 0, result
        return json.loads(result.stdout)["nodes"]

    nodes = cli({"version":1,"nodes":[
        {"id":"ponta","parent":"gancho","local":{"position":[1,2]}},
        {"id":"gancho","parent":"viga","local":{"position":[4,5],"scale":[-2,1],"rotation_degrees":-90}},
        {"id":"isolado","parent":None},
        {"id":"viga","local":{"position":[10,20],"rotation_degrees":90,"scale":[2,3]}},
        {"id":"reflexo","parent":"viga","local":{"rotation_degrees":45,"scale":[1,2]}}
    ]})
    assert [n["id"] for n in nodes]==["ponta","gancho","isolado","viga","reflexo"]
    assert [n["parent"] for n in nodes]==["gancho","viga",None,None,"viga"]
    close(nodes[0]["world"],[-6,0,0,2,-11,32])
    close(nodes[1]["world"],[-6,0,0,2,-5,28])
    close(nodes[2]["world"],[1,0,0,1,0,0])
    close(nodes[3]["world"],[0,2,-3,0,10,20])
    q=math.sqrt(.5)
    close(nodes[4]["world"],[-3*q,2*q,-6*q,-4*q,10,20])

    close(cli({"version":1,"nodes":[{"id":"achatado","local":{"scale":[0,1],"rotation_degrees":360}}]})[0]["world"],
          [0,0,0,1,0,0])
    assert not cli({"version":1,"nodes":[]})
    for bad, err in [
        ([{"id":"a"},{"id":"a"}], "duplicate"),
        ([{"id":"a","parent":"um nó ausente"}], "missing parent"),
        ([{"id":"a","parent":"a"}], "cycle"),
        ([{"id":"ok"},{"id":"a","parent":"b"},{"id":"b","parent":"c"},{"id":"c","parent":"a"}],"cycle"),
        ([{"id":""}],"1–128"),
        ([{"id":"\n"}],"non-control"),
        ([{"id":"x","parent":4}],"parent must be a string"),
        ([{"id":"x","local":[]}],"local must be an object"),
        ([{"id":"x","local":{"position":[1]}}],"two numbers"),
        ([{"id":"x","local":{"position":[1,True]}}],"must be numeric"),
        ([{"id":"x","local":{"scale":[1e20,1]}}],"local transform range"),
        ([{"id":"x","local":{"rotation":45}}],"unknown local"),
    ]:
        cli({"version":1,"nodes":bad},err)

    # Child-first chain; detects the dependency walk and its depth behavior.
    chain=[{"id":str(i),"parent":str(i-1) if i else None,"local":{"position":[1,2]}}
           for i in range(9000)]
    close(cli({"version":1,"nodes":chain[::-1]})[0]["world"],[1,0,0,1,9000,18000])
    for n in chain[:40]:
        n["local"]={"scale":[1e9,2]}
    cli({"version":1,"nodes":chain[:40]},"overflow")
    cli({"version":1,"nodes":chain+chain},"16384")
    cli({"version":0,"nodes":[]},"version 1")
    cli({"version":1},"missing scene graph field")
print("scene graph: composition, order, deep chain, duplicate/missing/cyclic IDs, data bounds")
