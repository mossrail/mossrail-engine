"""One reproducible benchmark run, separating local runtime results from agent comparison."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from mossrail_agent_benchmark import plan
from mossrail_agent_benchmark_compare import compare
from mossrail_agent_benchmark_budget import verify
from mossrail_document import Fault,Workspace


def main():
    command=[str(ROOT/"mossrail"),"agent-benchmark","baseline"]
    observed=json.loads(subprocess.check_output(command,cwd=ROOT,timeout=125))
    if os.environ.get("MOSSRAIL_BENCHMARK_TRACE"):
        Path(os.environ["MOSSRAIL_BENCHMARK_TRACE"]).write_text(json.dumps(observed,ensure_ascii=False))
    lanes=observed["observed"]
    assert len(observed["cases"])==9 and lanes["gameplay"]["passed"],lanes
    assert lanes["portable-polish"]["status"]=="passed",lanes["portable-polish"]
    assert lanes["godot-runtime-oracle"]["status"]=="passed" and lanes["godot-runtime-oracle"]["matched_cases"]==6
    assert len(lanes["gameplay"]["cases"])==7
    budget=observed["budget_measurement"]
    assert verify(budget) and budget["status"]=="complete" and budget["measured"]["tool_calls"]==3
    assert budget["measured"]["tokens"] is None and observed["comparative_agent_receipts"]==[]
    changed=deepcopy(budget);changed["events"][0]["wall_ms"]+=1
    assert not verify(changed)
    with Workspace(ROOT,ROOT/"build/engine",read_only=True) as w:
        p=plan(w,"estrategia","benchmark-contract-fixture","unmeasured-model",10000,1000,20)
    empty=compare(p,[])
    assert all(x["status"]=="missing" and all(y is None for y in x["metrics"].values()) for x in empty["engines"])
    # Negative controls are synthetic schema fixtures, not observations of competitors.
    def example(name,wall):
        return {"schema":"mossrail.agent-benchmark-receipt/v1","identity":p["identity"],"engine":name,
                "engine_version":"synthetic-schema-fixture",
                "engine_sha256":sha256(name.encode()).hexdigest(),"evidence_sha256":sha256(b"synthetic").hexdigest(),
                "status":"completed","metrics":{"wall_ms":wall,"tokens":None},
                "usage":{"wall_ms":wall,"tokens":5,"api_calls":1}}
    a,b=example("mossrail",0),example("godot",30)
    sample=compare(p,[a,b])
    assert sample["comparisons"][0]["metrics"]["wall_ms"]["second_minus_first"]==30
    assert sample["comparisons"][0]["metrics"]["tokens"]["second_minus_first"] is None
    bad=deepcopy(b);bad["identity"]["host_sha256"]="0"*64
    try:
        compare(p,[a,bad])
    except Fault as exc:
        assert exc.data["code"]=="MR_AGENT_BENCHMARK_IDENTITY"
    else:
        raise AssertionError("Mismatched host was compared")
    observed["comparison_without_agent_receipts"]=empty
    observed["schema_negative_controls"]={"synthetic_only":True,"mismatched_host_rejected":True,
                                          "missing_not_zero":True,"budget_tamper_rejected":True}
    print(json.dumps(observed,ensure_ascii=False,separators=(",",":")))


if __name__=="__main__":
    main()
