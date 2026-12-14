"""Join declared gameplay invariants, native trace checks and static mission evidence."""
import re

from gameplay_check import Invalid, compile_rules, evaluate as evaluate_invariants, trace_frames
from mossrail_document import Fault, decode, sha
from mossrail_level_check import run as level_gate

SCHEMA = "mossrail.gameplay-validation/v1"
REPORT = "mossrail.gameplay-validation-report/v1"
FIELDS = frozenset(("schema","project","level_rules","telemetry","checks"))
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")
KINDS = frozenset(("spatial","lifecycle","references","save_equivalence","invariant"))


def require(condition,message,code="MR_GAMEPLAY_SCHEMA"):
    if not condition:
        raise Fault(code,message)


def parsed(raw):
    try:
        return decode(raw)
    except Fault:
        raise Fault("MR_GAMEPLAY_SCHEMA","Expected strict UTF-8 gameplay JSON without repeated keys.") from None


def path(value):
    return type(value) is str and 1<=len(value)<=512


def report(workspace,suite):
    raw,_=workspace.read(suite,256*1024)
    plan=parsed(raw)
    require(type(plan) is dict and plan.keys()==FIELDS and plan["schema"]==SCHEMA
            and path(plan["telemetry"]) and (plan["project"] is None or path(plan["project"]))
            and (plan["level_rules"] is None or path(plan["level_rules"]) and plan["project"] is not None)
            and type(plan["checks"]) is list and 1<=len(plan["checks"])<=64,
            "Expected exact gameplay-validation v1 with one to 64 checks.")
    ids=set()
    generic=[]
    for check in plan["checks"]:
        require(type(check) is dict and type(check.get("kind")) is str and check["kind"] in KINDS
                and type(check.get("id")) is str and ID.fullmatch(check["id"]) and check["id"] not in ids,
                "Invalid check kind or repeated ID.")
        ids.add(check["id"])
        if check["kind"]=="invariant":
            require(check.keys()=={"kind","id","rule"} and type(check["rule"]) is dict and "id" not in check["rule"],
                    "An invariant contains one rule; its identifier belongs to the check.")
            generic.append({**check["rule"],"id":check["id"]})
    require(sum(c["kind"]=="save_equivalence" for c in plan["checks"])<=4,
            "At most four save comparisons per suite.","MR_GAMEPLAY_BUDGET")
    native_raw,_=workspace.read(plan["telemetry"],16*1024*1024)
    try:
        frames,indices=trace_frames(parsed(native_raw))
        require(len(frames)<=16384 and sum(len(row[k]) for row in frames for k in
                ("entities","events","collisions","warnings"))<=262144,
                "Native observations exceed the gameplay evaluation limits.","MR_GAMEPLAY_BUDGET")
        require(all(type(event) is dict and type(event.get("type")) is str
                    and 1<=len(event["type"])<=128 for f in frames for event in f["events"]),
                "Native events must be objects with a bounded type.")
        by_id={r["id"]:r for r in evaluate_invariants(frames,indices,
               compile_rules({"version":1,"rules":generic}))} if generic else {}
    except Invalid as exc:
        raise Fault(exc.code,str(exc)) from None

    output=[]
    for check in plan["checks"]:
        kind=check["kind"]
        if kind=="invariant":
            observed=by_id[check["id"]]
            row={"passed":observed["ok"],"evidence":observed}
        elif kind=="spatial":
            from mossrail_gameplay_spatial import evaluate
            row=evaluate(frames,check)
        elif kind=="lifecycle":
            from mossrail_gameplay_lifecycle import evaluate
            row=evaluate(frames,check)
        elif kind=="references":
            from mossrail_gameplay_contracts import evaluate
            row=evaluate(frames,check)
        else:
            from mossrail_gameplay_save_gate import evaluate
            row=evaluate(workspace,check,frames)
        output.append({"id":check["id"],"kind":kind,**row})

    world=level_gate(workspace,plan["project"],plan["level_rules"]) if plan["project"] is not None else None
    passed=all(item["passed"] for item in output) and (world is None or world["ok"])
    return {"schema":REPORT,"passed":passed,"source_sha256":sha(raw),
            "telemetry":{"path":plan["telemetry"],"sha256":sha(native_raw),"frames":len(frames)},
            "checks":output,"world":world}
