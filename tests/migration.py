"""Migration gate regression; no source/assets from an existing game."""
import copy
from pathlib import Path
import json
import subprocess
import sys
from tempfile import TemporaryDirectory

TOOL=Path(__file__).resolve().parents[1]/"tools/migration_gate.py"
with TemporaryDirectory() as directory:
    root=Path(directory)
    base=[{"t":5,"playing":{"cell":[2,0],"token":False}},{"t":12,"playing":{"cell":[2,1],"token":True}}]
    new=[{"tick":5,"pos":[2,0],"bag":[False]},{"tick":12,"pos":[2,1],"bag":[True]}]
    def dump(name,rows): (root/name).write_text("".join(json.dumps(row)+"\n" for row in rows))
    dump("before.jsonl",base);dump("after.jsonl",new)
    plan={"version":1,"cases":[{"id":"branch",
        "baseline":{"path":"before.jsonl","tick":"/t"},"candidate":{"path":"after.jsonl","tick":"/tick"},
        "fields":{"position":["/playing/cell","/pos"],"token":["/playing/token","/bag/0"]},
        "coverage":[{"field":"token","equals":True,"min":1}]}]}
    def check(status):
        (root/"plan.json").write_text(json.dumps(plan))
        r=subprocess.run([sys.executable,str(TOOL),str(root/"plan.json")],text=True,capture_output=True)
        assert r.returncode==status,(r.stdout,r.stderr)
        return json.loads(r.stdout)
    assert check(0)["cases"][0]["matched_prefix_ticks"]==2
    changed=copy.deepcopy(new);changed[1]["bag"]=[1];dump("after.jsonl",changed)
    assert check(1)["cases"][0]["first_difference"]=={"reason":"value","tick":12,"field":"token","baseline":True,"candidate":1}
    dump("after.jsonl",new[:1])
    assert check(1)["cases"][0]["first_difference"]["first_unpaired_tick"]==12
    dump("after.jsonl",new);plan["cases"][0]["coverage"][0]["min"]=2
    assert not check(1)["cases"][0]["coverage"][0]["ok"]
    dump("after.jsonl",list(reversed(new)))
    assert "increasing" in check(2)["invalid_plan_or_input"]
    dump("after.jsonl",new)
    plan["cases"][0]["fields"]["token"][1]="/bag/9"
    assert "after.jsonl:1" in check(2)["invalid_plan_or_input"]
print("Migration gate: matched projections, strict types, first divergence, input validation and mandatory scenario coverage.")
