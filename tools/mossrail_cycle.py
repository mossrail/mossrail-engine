"""Review one native game iteration through a verified portable build."""
import tempfile
from pathlib import Path

from mossrail_document import Fault, decode, sha

SCHEMA="mossrail.production-cycle/v1"
REPORT="mossrail.production-cycle-report/v1"
FIELDS=frozenset(("schema","title","brief","architecture","design","source","before_goal","after_goal",
                  "dialogue","frames","visual_frame","expected_before_goal","expected_after_goal"))


def require(condition,message,code="MR_CYCLE_SCHEMA"):
    if not condition:
        raise Fault(code,message)


def text(value,cap):
    return (type(value) is str and 0<len(value)<=cap and bool(value.strip())
            and all(ord(c)>=32 and not 127<=ord(c)<=159 and not 0xD800<=ord(c)<=0xDFFF for c in value))


def plain_int(value,lo,hi):
    return type(value) is int and lo<=value<=hi


def digest(value):
    return type(value) is str and len(value)==64 and set(value)<=set("0123456789abcdef")


def parse(raw):
    try:
        doc=decode(raw)
    except Fault:
        raise Fault("MR_CYCLE_SCHEMA","Expected strict UTF-8 production cycle recipe.") from None
    require(type(doc) is dict and set(doc)==FIELDS and doc["schema"]==SCHEMA
            and text(doc["title"],128) and text(doc["source"],512)
            and all(text(doc[k],2000) for k in ("brief","architecture","design")),
            "Expected a complete production-cycle v1 recipe with a brief and design.")
    for field in ("before_goal","after_goal"):
        at=doc[field]
        require(type(at) is list and len(at)==2 and all(plain_int(x,0,4095) for x in at),
                "Goal positions must be world integer coordinates.")
    require(doc["before_goal"]!=doc["after_goal"]
            and doc["expected_before_goal"] is False and doc["expected_after_goal"] is True,
            "Provide a different, failing original goal and a confirmed improved result.")
    change=doc["dialogue"]
    require(type(change) is dict and set(change)=={"actor","text"} and text(change["actor"],64)
            and text(change["text"],256),"Provide one bounded authored dialogue change.")
    require(plain_int(doc["frames"],1,600) and plain_int(doc["visual_frame"],0,doc["frames"]-1),
            "Invalid replay/sample frames for a bounded cycle.")
    return doc


def run(workspace,recipe_path,*,target=None,approval=None):
    from mossrail_cycle_stage import stage
    from mossrail_cycle_runtime import verify as runtime_verify
    from mossrail_cycle_package import build,verify as verify_package
    raw,_=workspace.read(recipe_path,64*1024)
    recipe=parse(raw)
    if target is not None:
        require(digest(approval),"An exact previously reviewed digest is required.","MR_CYCLE_APPROVAL")
    with tempfile.TemporaryDirectory(prefix="mossrail-production-cycle-") as temp:
        root=Path(temp)
        prepared=stage(workspace,recipe,root)
        tested=runtime_verify(workspace.engine,prepared["before"],prepared["after"],root,recipe)
        require(tested["passed"] and tested["visual"]["changed"],
                "The replay or visible UI change did not satisfy the native production evidence gate.",
                "MR_CYCLE_VALIDATION")
        artifact=root/"candidate.tar.gz"
        packing=build(workspace.engine,prepared["after"],artifact,{"frames":recipe["frames"]})
        verified=verify_package(artifact)
        require(packing==verified,
                "Portable build integrity did not match the reviewed artifact.","MR_CYCLE_VALIDATION")
        uncompressed=verified["uncompressed_tar_bytes"]
        require(uncompressed>0 and 0<packing["bytes"]<uncompressed,
                "No measured package compression improvement.","MR_CYCLE_VALIDATION")
        packing={**packing,"compression_saved_bytes":uncompressed-packing["bytes"]}
        quality={k:v for k,v in prepared.items() if k not in {"before","after"}}
        result={"schema":REPORT,"passed":True,"recipe_sha256":sha(raw),"title":recipe["title"],
                "brief":recipe["brief"],"architecture":recipe["architecture"],"design":recipe["design"],
                "staging":quality,"runtime":tested,"package":packing,"receipt":None,
                "phases":[
                  {"id":"brief","evidence":"declared recipe"},
                  {"id":"engine","evidence":"verified native executable and project validation"},
                  {"id":"plan","evidence":"declared design and stage comparison"},
                  {"id":"architecture","evidence":"declared and curated source layout"},
                  {"id":"mechanics","evidence":"applied goal and dialogue edits"},
                  {"id":"assets","evidence":"imported and hashed source assets"},
                  {"id":"level-ui","evidence":"staged goal and UI dialogue text"},
                  {"id":"simulate","evidence":"two native replays with the same inputs"},
                  {"id":"inspect","evidence":"native visual probe and telemetry"},
                  {"id":"iterate","evidence":"before failure and corrected success"},
                  {"id":"validation-optimization","evidence":"verified archive with measured compression"},
                  {"id":"delivery","evidence":"reviewed digest, export requires explicit approval"}]}
        if target is not None:
            from mossrail_cycle_delivery import publish
            result["receipt"]=publish(artifact,target,approval)
        return result
