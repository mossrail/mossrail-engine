"""Normalize, group and compare pinned local diagnostics without executing observations."""
import re

from mossrail_document import Fault, decode, sha
from mossrail_diag_baseline import compare, group, snapshot

SCHEMA="mossrail.diagnostics-input/v1"
REPORT="mossrail.diagnostics-report/v1"
NATIVE=frozenset(("runtime","rendering","physics","audio","assets"))
BUILD=frozenset(("compilation","performance"))
TRACE=frozenset(("network","stack"))
FIELDS=frozenset(("schema","observations","baseline"))
OBS=frozenset(("id","domain","path","sha256"))
ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")
PIN=re.compile(r"[0-9a-f]{64}\Z")


def need(condition,message,code="MR_DIAGNOSTICS_SCHEMA"):
    if not condition:
        raise Fault(code,message)


def parsed(raw):
    try:
        return decode(raw)
    except Fault:
        raise Fault("MR_DIAGNOSTICS_SCHEMA","Expected strict UTF-8 diagnostics JSON.") from None


def path(x):
    return type(x) is str and 1<=len(x)<=512


def convert(domain,text):
    if domain in NATIVE:
        from mossrail_diag_native import convert
    elif domain in BUILD:
        from mossrail_diag_build import convert
    else:
        from mossrail_diag_stack import convert
    normalized=convert(domain,text)
    return normalized if type(normalized) is list else [normalized]


def report(workspace,manifest):
    raw,_=workspace.read(manifest,128*1024)
    plan=parsed(raw)
    need(type(plan) is dict and plan.keys()==FIELDS and plan["schema"]==SCHEMA
         and type(plan["observations"]) is list and 1<=len(plan["observations"])<=64
         and (plan["baseline"] is None or path(plan["baseline"])),
         "Expected diagnostics input v1 with at most 64 pinned observations.")
    ids=set()
    rows=[]
    remaining=1024*1024
    for item in plan["observations"]:
        need(type(item) is dict and item.keys()==OBS and type(item["id"]) is str and ID.fullmatch(item["id"])
             and item["id"] not in ids and type(item["domain"]) is str and item["domain"] in NATIVE|BUILD|TRACE
             and path(item["path"]) and type(item["sha256"]) is str and PIN.fullmatch(item["sha256"]),
             "Expected a unique observation ID, domain, local path and exact SHA-256.")
        ids.add(item["id"])
        limit=16*1024 if item["domain"] in NATIVE else 64*1024
        source,_=workspace.read(item["path"],min(remaining,limit))
        remaining-=len(source)
        need(sha(source)==item["sha256"],"Diagnostic observation no longer matches its reviewed bytes.",
             "MR_DIAGNOSTICS_PIN")
        try:
            text=source.decode("utf-8")
        except UnicodeError:
            raise Fault("MR_DIAGNOSTICS_SCHEMA","Expected UTF-8 observation.") from None
        result=convert(item["domain"],text)
        need(1<=len(result)<=64 and len(rows)+len(result)<=128,"Diagnostic row limit exceeded.",
             "MR_DIAGNOSTICS_LIMIT")
        for row in result:
            need(type(row) is dict and all(k in row for k in
                 ("code","severity","message","suggested_actions","documentation"))
                 and row["severity"] in ("info","warning","error"),
                 "Observation adapter returned unsupported diagnostic fields.")
            rows.append({**row,"domain":item["domain"],"id":item["id"],"evidence_sha256":item["sha256"]})
    groups=group(rows)
    old_sha=None
    regressions=None
    if plan["baseline"] is not None:
        prior,_=workspace.read(plan["baseline"],64*1024)
        old_sha=sha(prior)
        regressions=compare(groups,parsed(prior))
    clean=all(row["severity"]=="info" for row in rows)
    return {"schema":REPORT,"clean":clean,"manifest_sha256":sha(raw),"compared_baseline_sha256":old_sha,
            "diagnostics":rows,"groups":groups,"baseline":snapshot(groups),"regressions":regressions}
