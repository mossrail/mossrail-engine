"""Offline benchmark plan and measured local baselines; never fabricate competitor receipts."""
from hashlib import sha256
from importlib import import_module
from pathlib import Path
import os
import platform
import re
from tempfile import TemporaryDirectory
from time import monotonic_ns

from mossrail_document import Fault,decode,encode,fail

ENGINES=["mossrail","godot","unity","unreal"]
CASES="fixtures/agent-benchmark/cases.json"
TEXT=re.compile(r"[A-Za-z0-9][A-Za-z0-9_./:-]{0,95}\Z")
LANES={"gameplay":"mossrail_agent_benchmark_games","portable-polish":"mossrail_agent_benchmark_visual",
       "godot-runtime-oracle":"mossrail_agent_benchmark_godot"}


def need(ok,message):
    if not ok:fail("MR_AGENT_BENCHMARK",message)


def digest(x):
    return sha256(encode(x)).hexdigest()


def label(token):
    return type(token) is str and TEXT.fullmatch(token) is not None


def host():
    """Comparable configuration fingerprint, omitting hostnames and machine IDs."""
    keys={"vendor_id":"vendor","model name":"cpu","Hardware":"cpu"}
    properties={}
    try:
        path=Path("/proc/cpuinfo")
        with path.open(encoding="utf8") as f:
            for row in f:
                if len(row)>4096:break
                if not row.strip() and properties:break
                key,_,val=row.partition(":")
                if key.strip() in keys:
                    properties[keys[key.strip()]]=val.strip()[:160]
    except OSError:
        pass
    return {"os":platform.system(),"kernel":platform.release(),"arch":platform.machine(),
            "logical_cpus":os.cpu_count(),"cpu":properties}


def catalogue(workspace):
    return decode(workspace.read(CASES,65536)[0])


def plan(workspace,scenario,agent,model,wall_ms,tokens,api_calls):
    cases=catalogue(workspace)
    match=[r for r in cases["cases"] if r["id"]==scenario]
    need(len(match)==1 and label(agent) and label(model),"Choose a known scenario and explicit agent/model labels.")
    need(all(type(x) is int and 1<=x<=b for x,b in zip((wall_ms,tokens,api_calls),(3600000,10000000,100000))),
         "Declare exact time, token and tool-call budgets.")
    row=match[0]
    identity={"scenario":scenario,"scenario_sha256":digest(row),
              "requirements_sha256":digest(row["requirements"]),"agent":agent,"model":model,
              "host_sha256":digest(host()),"budget":{"wall_ms":wall_ms,"tokens":tokens,"api_calls":api_calls}}
    return {"schema":"mossrail.agent-benchmark-plan/v1","identity":identity,"engines":ENGINES.copy(),
            "metrics":{"wall_ms":{"unit":"ms","direction":"lower"},
                       "tokens":{"unit":"tokens","direction":"lower"},
                       "api_calls":{"unit":"calls","direction":"lower"},
                       "requirements_passed":{"unit":"checks","direction":"higher"}}}


def compare(workspace,plan_path,receipts):
    from mossrail_agent_benchmark_compare import compare as reconcile
    need(type(receipts) is list and len(receipts)<=4,"Only one receipt per named engine is supported.")
    configured=decode(workspace.read(plan_path,65536)[0])
    rows=[decode(workspace.read(p,65536)[0]) for p in receipts]
    return reconcile(configured,rows)


def baseline(workspace):
    present=host()
    engine=Path(workspace.engine)
    need(engine.is_file(),"Build the local native executable before measuring baselines.")
    evidence={}
    start=monotonic_ns()
    from mossrail_agent_benchmark_budget import Meter,verify
    from mossrail_agent_benchmark_external import inventory
    meter=Meter(max_wall_ms=120000,max_tool_calls=len(LANES),allowed_tools=list(LANES))
    with TemporaryDirectory(prefix="mossrail-agent-benchmark-") as raw:
        temp=Path(raw)
        for lane,module in LANES.items():
            path=temp/lane
            path.mkdir()
            try:
                data=meter.call(lane,import_module(module).run,workspace.path,engine,path)
                need(type(data) is dict,"Benchmark baseline must report concrete local facts.")
            except ModuleNotFoundError:
                data={"status":"unavailable","reason":"offline-dependency-not-installed"}
            except Fault as e:
                data={"status":"failed","code":e.data["code"],"message":e.data["message"]}
            evidence[lane]=data
    measurement=meter.finish(completed=all(o.get("status")=="passed" or o.get("ok") is True or o.get("passed") is True for o in evidence.values()))
    need(verify(measurement),"Invalid local budget receipt.")
    external=inventory({})
    return {"schema":"mossrail.agent-benchmark-baselines/v1","host":present,"host_sha256":digest(present),
            "engine_sha256":sha256(engine.read_bytes()).hexdigest(),"wall_ms":(monotonic_ns()-start)//1000000,
            "scope":"observed local runtime/artefact baselines, not a matched AI-agent trial",
            "cases":catalogue(workspace)["cases"],"observed":evidence,"published":False,
            "budget_measurement":measurement,"external_handoff":external,
            "comparative_agent_receipts":[],
            "full_agent_benchmark":"not-run-for-all-engines"}
