"""Bounded local scene batches with zero or one explicitly authorized CAS."""
import errno
import hashlib
import json
import math
import os
import re
import stat
import time

from mossrail_document import Fault, actor_label, address, identifier, revision

SCHEMA = "mossrail.cli-batch-report/v1"
INPUT = 256 * 1024
OUTPUT = 384 * 1024
STEP_OUTPUT = 128 * 1024
MAX_STEPS = 16
ID = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,63}\Z")
QUERY_FIELDS = {"id","parent","local","world","has_sprite","has_motion","collider2d","collider2d_world"}
DIFF_FIELDS = {"parent","local","world","collider2d","collider2d_world","sprite_digest","track_digest","other_digest"}
METHODS = {
    "scene.inspect": ({"path"}, set()),
    "scene.validate": ({"path"}, set()),
    "scene.query": ({"path"}, {"contains","parent","roots","has","fields","limit","offset","expected_revision"}),
    "scene.diff": ({"path","base_revision","expected_revision"}, {"contains","kind","fields","limit","offset"}),
    "scene.history": ({"path"}, {"limit","offset"}),
    "scene.apply": ({"path","expected_revision","operations","actor"}, {"dry_run"}),
}
OPERATIONS = {
    "add": ({"op","id"}, {"parent","local"}),
    "set_local": ({"op","id","local"}, set()),
    "set_collider2d": ({"op","id","collider"}, set()),
    "reparent": ({"op","id","parent"}, set()),
    "rename": ({"op","id","new_id"}, set()),
    "remove": ({"op","id"}, {"cascade"}),
}


def need(condition, message, code="MR_BATCH_SCHEMA"):
    if not condition:
        raise Fault(code, message)


def fields(value, required, optional=()):
    return type(value) is dict and required <= value.keys() <= required | set(optional)


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def number(value, low, high):
    return type(value) in (int, float) and low <= value <= high


def canonical(value):
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True,
                          separators=(",",":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError, OverflowError):
        raise Fault("MR_BATCH_SCHEMA", "Expected a bounded serializable batch JSON document.") from None


def checked_by(fn, value):
    try:
        fn(value)
    except (Fault, TypeError, ValueError, UnicodeError):
        raise Fault("MR_BATCH_SCHEMA", "A batch parameter is not a valid path, identifier, actor or revision.") from None


def ops(plan):
    need(type(plan) is list and 1 <= len(plan) <= 256, "Expected 1–256 scene operations.")
    for op in plan:
        kind=op.get("op") if type(op) is dict else None
        need(type(kind) is str and kind in OPERATIONS and fields(op,*OPERATIONS[kind]),
             "Unknown or malformed scene operation in the batch.")
        checked_by(identifier,op["id"])
        if "parent" in op and op["parent"] is not None:
            checked_by(identifier,op["parent"])
        if "new_id" in op:
            checked_by(identifier,op["new_id"])
        if "cascade" in op:
            need(type(op["cascade"]) is bool,"Cascade must be Boolean.")
        if "local" in op:
            local=op["local"]
            need(fields(local,set(),{"position","rotation_degrees","scale"}),"Invalid scene transform.")
            for key,value in local.items():
                if key=="rotation_degrees":
                    need(number(value,-1000000000,1000000000),"Invalid scene rotation.")
                else:
                    need(type(value) is list and len(value)==2
                         and all(number(x,-1000000000,1000000000) for x in value),"Invalid scene transform coordinates.")
        collider=op.get("collider")
        if collider is not None:
            need(fields(collider,{"box"},{"layer","mask"}) and type(collider["box"]) is list and len(collider["box"])==4,
                 "Expected a typed collider box.")
            x,y,w,h=collider["box"]
            need(number(x,-1000000000,1000000000) and number(y,-1000000000,1000000000)
                 and number(w,.001,1000000) and number(h,.001,1000000),"Invalid collider box dimensions.")
            if "layer" in collider:
                need(integer(collider["layer"],1,4294967295),"Invalid collider layer.")
            if "mask" in collider:
                need(integer(collider["mask"],0,4294967295),"Invalid collider mask.")


def params(method, value):
    need(fields(value,*METHODS[method]),"Missing or unsupported batch method parameters.")
    checked_by(address,value["path"])
    for key in ("expected_revision","base_revision"):
        # Query revision may be explicitly null, as on the ordinary CLI.
        if key in value and not (method=="scene.query" and value[key] is None):
            checked_by(revision,value[key])
    if "actor" in value:
        checked_by(actor_label,value["actor"])
    if "dry_run" in value:
        need(type(value["dry_run"]) is bool,"dry_run must be Boolean.")
    if "limit" in value:
        need(integer(value["limit"],1,100),"Invalid batch page limit.")
    if "offset" in value:
        ceiling={"scene.history":256,"scene.query":16384,"scene.diff":32768}[method]
        need(integer(value["offset"],0,ceiling),"Invalid batch page offset.")
    if "contains" in value:
        need(type(value["contains"]) is str and len(value["contains"])<=128,"Invalid batch text filter.")
    if "fields" in value and value["fields"] is not None:
        selected=value["fields"]
        allowed=QUERY_FIELDS if method=="scene.query" else DIFF_FIELDS
        need(type(selected) is list and 1<=len(selected)<=len(allowed)
             and all(type(x) is str and x in allowed for x in selected) and len(set(selected))==len(selected),
             "Batch projection contains unsupported or repeated fields.")
    if method=="scene.query":
        need(type(value.get("roots",False)) is bool and value.get("has") in (None,"sprite","motion","collider2d")
             and not(value.get("roots",False) and value.get("parent") is not None),"Invalid scene query filters.")
        if value.get("parent") is not None:
            checked_by(identifier,value["parent"])
    if method=="scene.diff":
        need(value.get("kind") in (None,"added","removed","changed"),"Invalid scene diff kind.")
    if method=="scene.apply":
        ops(value["operations"])


def preflight(plan, dry_run, apply, timeout_ms, cancel_file):
    need(type(dry_run) is bool and type(apply) is bool and not(dry_run and apply),
         "Choose either a dry-run or an explicit apply.", "MR_BATCH_WRITE")
    need(integer(timeout_ms,0,60000),"Expected a timeout in 0–60000 ms.")
    if cancel_file is not None:
        checked_by(address,cancel_file)
    need(fields(plan,{"version","steps"}) and type(plan["version"]) is int and plan["version"]==1
         and type(plan["steps"]) is list and 1<=len(plan["steps"])<=MAX_STEPS,"Expected a bounded batch plan v1.")
    ids=set()
    for index,step in enumerate(plan["steps"]):
        need(fields(step,{"id","method","params"}) and type(step["id"]) is str and ID.fullmatch(step["id"])
             and step["id"] not in ids,"Expected unique bounded batch step IDs.")
        ids.add(step["id"])
        method=step["method"]
        need(type(method) is str and method in METHODS,"Batch method is not allowlisted.","MR_BATCH_METHOD")
        if method=="scene.apply":
            need(index==len(plan["steps"])-1 and (dry_run or apply),
                 "Only one final scene.apply is allowed, with explicit dry-run or apply.","MR_BATCH_WRITE")
        params(method, step["params"])
    raw=canonical(plan)
    need(len(raw)<=INPUT,"Batch plan exceeds its byte limit.","MR_BATCH_LIMIT")
    return json.loads(raw),hashlib.sha256(raw).hexdigest()


def marker(workspace, path):
    if path is None:
        return False
    try:
        with workspace.file(path) as (fd,name):
            info=os.stat(name,dir_fd=fd,follow_symlinks=False)
            need(stat.S_ISREG(info.st_mode) and info.st_nlink==1,
                 "Cancel marker must be a regular workspace file without links.","MR_BATCH_CANCEL_FILE")
            return True
    except FileNotFoundError:
        return False
    except OSError:
        raise Fault("MR_BATCH_CANCEL_FILE","Cannot safely check the workspace cancel marker.") from None


def diagnostic(error):
    if isinstance(error,Fault):
        return dict(error.data)
    if isinstance(error,OSError):
        code="MR_PATH" if error.errno in (errno.ELOOP,errno.ENOTDIR,errno.EISDIR) else "MR_IO"
        return {"code":code,"severity":"error","message":"Workspace I/O failed."}
    if isinstance(error,(TypeError,ValueError,UnicodeError,RecursionError)):
        return {"code":"MR_ARGUMENT","severity":"error","message":"Invalid scene batch argument."}
    return {"code":"MR_INTERNAL","severity":"error","message":"Unexpected local batch failure."}



def _result_bytes(value):
    # Charge depth and text before JSON serialization. ASCII escaping is
    # measured to also bound the largest supported report formatter.
    nodes=text=0

    def charge(value):
        nonlocal text
        # A codepoint costs at least one output byte, independent of escaping.
        text+=len(value)
        need(text<=STEP_OUTPUT,"Batch result text exceeds its step budget.","MR_BATCH_LIMIT")

    def visit(item, depth):
        nonlocal nodes
        nodes+=1
        need(depth<=24 and nodes<=65536,"Batch result exceeds its structure budget.","MR_BATCH_LIMIT")
        kind=type(item)
        if kind is dict:
            need(len(item)<=16384,"Batch result map exceeds its size budget.","MR_BATCH_LIMIT")
            for key,child in item.items():
                need(type(key) is str and len(key)<=512,"Unsupported batch result key.","MR_BATCH_LIMIT")
                charge(key)
                visit(child,depth+1)
        elif kind is list:
            need(len(item)<=65536,"Batch result list exceeds its size budget.","MR_BATCH_LIMIT")
            for child in item:
                visit(child,depth+1)
        else:
            need(item is None or kind is bool or kind is int and item.bit_length()<=256
                 or kind is float and math.isfinite(item) or kind is str and len(item)<=32768,
                 "Unsupported or oversized batch result value.","MR_BATCH_LIMIT")
            if kind is str:
                charge(item)

    visit(value,0)
    # Canonical UTF-8 validates scalar strings, then account for ASCII output.
    canonical(value)
    result=json.dumps(value,ensure_ascii=True,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii")
    need(len(result)<=STEP_OUTPUT,"Batch step result is too large; use a smaller page.","MR_BATCH_LIMIT")
    return result

def run(plan, dispatchfn, workspace, dry_run=False, apply=False, timeout_ms=5000, cancel_file=None):
    """Preflight the whole plan, dispatch safely, and preserve atomic final CAS.

    Cancellation/deadline are cooperative boundaries, not an interruption of
    a native read in progress or a way to undo an already-dispatched write.
    """
    plan, digest=preflight(plan,dry_run,apply,timeout_ms,cancel_file)
    deadline=time.monotonic()+timeout_ms/1000
    rows=[]
    report={"schema":SCHEMA,"plan_sha256":digest,"ok":True,"status":"completed",
            "dry_run":dry_run,"apply":apply,"steps":rows,"diagnostic":None}
    remaining=OUTPUT-4096

    def stop(status,diag):
        report.update(ok=False,status=status,diagnostic=diag)
        return report

    def boundary():
        try:
            if marker(workspace,cancel_file):
                return ("cancelled",Fault("MR_BATCH_CANCELLED","Cancelled before additional batch work.").data)
        except Fault as exc:
            return ("failed",diagnostic(exc))
        if time.monotonic()>=deadline:
            return ("timed_out",Fault("MR_BATCH_TIMEOUT","Batch deadline reached at a step boundary.").data)
        return None

    for step in plan["steps"]:
        key,method,args=step["id"],step["method"],step["params"]
        receipt={"id":key,"method":method}
        writes=method=="scene.apply" and apply
        try:
            if paused:=boundary():
                return stop(*paused)
            if method=="scene.apply":
                args={**args,"dry_run":dry_run}
            # Keep enough budget for the compact official CAS receipt before
            # engaging a write. Native scene reads can otherwise be paginated.
            if writes:
                need(remaining>=16384,"Insufficient response budget before final scene apply.","MR_BATCH_LIMIT")
                # Validate the exact planned CAS as a read before entering
                # the journal lock/write path. The real apply still rechecks
                # the revision, so concurrent edits remain fail-closed.
                dispatchfn(workspace,method,{**args,"dry_run":True})
                if paused:=boundary():
                    return stop(*paused)
            result=dispatchfn(workspace,method,args)
            if writes and type(result) is dict:
                allowed={"schema","transaction","path","before","after","actor","operations","reverts","changed","revision"}
                result={k:v for k,v in result.items() if k in allowed}
            receipt.update(status="ok",result=result)
            blob=_result_bytes(receipt)
            need(len(blob)<=remaining,"Batch output limit exceeded; request smaller pages.","MR_BATCH_LIMIT")
            remaining-=len(blob)+1
            rows.append(json.loads(blob))
            if not writes and (paused:=boundary()):
                return stop(*paused)
        except Exception as error:
            diag=diagnostic(error)
            try:
                need(len(_result_bytes(diag))<=2048,"Batch diagnostic exceeds its byte limit.","MR_BATCH_LIMIT")
            except (Fault,ValueError):
                diag=Fault("MR_BATCH_LIMIT","Batch failure diagnostic exceeded its budget.").data
            rows.append({"id":key,"method":method,"status":"error","diagnostic":diag})
            return stop("failed",diag)
    return report
