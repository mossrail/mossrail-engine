"""Compile bounded visual graphs into existing Mossrail authoring domains."""
import subprocess
import tempfile
from pathlib import Path
import copy
import re

from mossrail_document import Fault, decode, encode, sha
from mossrail_visual_profile_graph import evaluate

SCHEMA="mossrail.visual-profile/v1"
REPORT="mossrail.visual-profile-report/v1"
FIELDS=frozenset(("schema","domain","graph","samples","scene","target"))
DOMAINS=frozenset(("animation","material","vfx","behavior","shader"))
PIN=re.compile(r"[0-9a-f]{64}\Z")


def need(condition,message,code="MR_PROFILE_SCHEMA"):
    if not condition:
        raise Fault(code,message)


def read_plan(workspace,path):
    raw,_=workspace.read(path,128*1024)
    try:
        doc=decode(raw)
    except Fault:
        raise Fault("MR_PROFILE_SCHEMA","Expected strict UTF-8 visual-profile JSON.") from None
    need(type(doc) is dict and doc.keys()==FIELDS and doc["schema"]==SCHEMA
         and type(doc["domain"]) is str and doc["domain"] in DOMAINS
         and (doc["scene"] is None or type(doc["scene"]) is str)
         and (doc["target"] is None or type(doc["target"]) is str)
         and type(doc["samples"]) is list and 1<=len(doc["samples"])<=32,
         "Expected a strict visual profile with one to 32 input samples.")
    animation=doc["domain"]=="animation"
    need(not animation or (doc["scene"] is not None and doc["target"] is not None and len(doc["samples"])>=2),
         "Animation requires an existing scene, target node and at least two samples.")
    last=-1
    for row in doc["samples"]:
        need(type(row) is dict and row.keys()=={"time_ms","bindings"}
             and type(row["time_ms"]) is int and last<row["time_ms"]<=120_000 and type(row["bindings"]) is dict,
             "Expected unique strictly increasing sample times and input bindings.")
        last=row["time_ms"]
    return raw,doc


def render_image(engine,folder,scene,time_ms,label):
    file=folder/(label+"-scene.json")
    file.write_bytes(encode(scene))
    out=folder/label
    try:
        p=subprocess.run([engine,"scene-visual","render",file,"--out",out,"--time-ms",str(time_ms)],
                         cwd=folder,capture_output=True,timeout=15)
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise Fault("MR_PROFILE_SCENE","Native profile render did not complete.") from exc
    need(p.returncode==0,"Native renderer rejected the staged profile.","MR_PROFILE_SCENE")
    pic=out/"frame.png"
    need(pic.is_file() and 0<pic.stat().st_size<=16*1024*1024,
         "Expected a bounded native PNG.","MR_PROFILE_SCENE")
    payload=pic.read_bytes()
    return pic,{"sha256":sha(payload),"bytes":len(payload),"time_ms":time_ms}


def compute(workspace,plan):
    raw,q=read_plan(workspace,plan)
    samples=[{"time_ms":item["time_ms"],**evaluate(q["graph"],item["bindings"])} for item in q["samples"]]
    domain=q["domain"]
    scene=None
    original_sha=None
    if q["scene"] is not None:
        source,_=workspace.read(q["scene"],8*1024*1024)
        scene=decode(source)
        original_sha=sha(source)
    with tempfile.TemporaryDirectory(prefix="mossrail-visual-profile-") as temp:
        folder=Path(temp)
        if domain=="animation":
            from mossrail_visual_profile_scene import apply_animation
            edited=copy.deepcopy(scene)
            result=apply_animation(edited,q["target"],[{"time_ms":s["time_ms"],"outputs":s["outputs"]} for s in samples])
            if type(result) is dict and result.get("version")==1 and "visual" in result:
                edited=result
            _,begin=render_image(workspace.engine,folder,edited,0,"initial")
            _,end=render_image(workspace.engine,folder,edited,max(0,samples[-1]["time_ms"]-1),"later")
            artifact={"motion":edited["visual"]["motion"],"target":q["target"],
                      "preview":{"initial":begin,"later":end,"different":begin["sha256"]!=end["sha256"]}}
        elif domain=="material":
            from mossrail_visual_profile_scene import material_rules
            from mossrail_art_direction_grade import apply
            params=material_rules(samples[0]["outputs"])
            artifact={"rules":params,"preview":None}
            if scene is not None:
                png,initial=render_image(workspace.engine,folder,scene,samples[0]["time_ms"],"material")
                artifact["preview"]=apply(png,params)
        elif domain=="vfx":
            from mossrail_visual_profile_effects import vfx
            artifact={"editor_effects":vfx(samples[0]["outputs"])}
        elif domain=="behavior":
            from mossrail_visual_profile_effects import behavior
            artifact=behavior(samples[0]["outputs"])
        else:
            from mossrail_visual_profile_shader import compile_shader
            artifact=compile_shader(q["graph"],folder)
            artifact["sources"]={kind:(folder/artifact[kind]).read_text(encoding="utf-8")
                                 for kind in ("vertex","fragment")}
        return {"schema":REPORT,"domain":domain,"profile_sha256":sha(raw),"scene_sha256":original_sha,
                "samples":samples,"artifact":artifact}


def edit(workspace,plan,node,value,expected_sha):
    raw,q=read_plan(workspace,plan)
    need(type(expected_sha) is str and PIN.fullmatch(expected_sha) and sha(raw)==expected_sha,
         "Expected the exact previously reviewed visual-profile fingerprint.","MR_PROFILE_CONFLICT")
    try:
        scalar=decode(value.encode("utf-8"))
    except Fault:
        raise Fault("MR_PROFILE_SCHEMA","Replacement must be a JSON scalar.") from None
    need(type(scalar) in (int,float,bool) and type(q["graph"]) is dict and type(q["graph"].get("nodes")) is list,
         "Expected a typed constant and a valid node list.")
    found=[item for item in q["graph"]["nodes"] if type(item) is dict and item.get("id")==node]
    need(len(found)==1 and found[0].get("op")=="const","Only a unique root const node is editable.")
    old=found[0]["value"]
    need((type(old) is bool)==(type(scalar) is bool),"Cannot change the type of a constant.")
    found[0]["value"]=scalar
    for sample in q["samples"]:
        evaluate(q["graph"],sample["bindings"])
    return {"schema":"mossrail.visual-profile-edit/v1","before_sha256":expected_sha,
            "candidate_sha256":sha(encode(q)),"candidate":q,"node":node,"changed":old!=scalar}


def diff(workspace,before,after):
    left,a=read_plan(workspace,before)
    right,b=read_plan(workspace,after)
    for q in (a,b):
        for sample in q["samples"]:
            evaluate(q["graph"],sample["bindings"])
    def paths(q):
        g=q["graph"]
        indexed={"domain":q["domain"],"scene":q["scene"],"target":q["target"],
                 "samples":q["samples"],"inputs":g["inputs"],"outputs":g["outputs"],"subgraphs":g["subgraphs"]}
        indexed.update({f'node/{n["id"]}':n for n in g["nodes"]})
        return indexed
    x,y=paths(a),paths(b)
    return {"schema":"mossrail.visual-profile-diff/v1","before_sha256":sha(left),"after_sha256":sha(right),
            "changes":[{"path":k,"status":"added" if k not in x else "removed" if k not in y else "changed"}
                       for k in sorted(x.keys()|y.keys()) if k not in x or k not in y or x[k]!=y[k]]}
