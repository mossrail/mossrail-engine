"""Render a declared art-direction preset and review it at native resolution."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile

from asset_inventory import InventoryError, project_root
from mossrail_art_check import audit, plain_json, validate as validate_art
from mossrail_art_direction_compare import compare
from mossrail_art_direction_grade import apply as grade
from mossrail_art_direction_materials import apply as materials
from mossrail_art_direction_motion import apply as stage_motion
from mossrail_collab_git import ReviewError
from mossrail_collab_ref_journal import rename_noreplace
from mossrail_document import Fault, Workspace, decode, encode

PROFILE = "mossrail.art-direction/v1"
REPORT = "mossrail.art-direction-report/v1"
FIELDS = frozenset(("schema","scene","art_manifest","style","references","presets"))
PRESET = frozenset(("id","camera","time_ms","node_scales","materials","grade","particles","reference","max_diff_ppm"))
DIGEST = re.compile(r"[0-9a-f]{64}\Z")
ID = re.compile(r"[a-z][a-z0-9_-]{0,63}\Z")
LEAF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")


def require(condition,message,code="MR_ART_DIRECTION_SCHEMA"):
    if not condition:
        raise Fault(code,message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def bounded_text(value, maximum):
    return (type(value) is str and 0 < len(value) <= maximum and bool(value.strip())
            and all(ord(c) >= 32 and not 127 <= ord(c) <= 159 and not 0xD800 <= ord(c) <= 0xDFFF for c in value))


def checked(raw, preset_id):
    try:
        doc=decode(raw)
    except Fault:
        raise Fault("MR_ART_DIRECTION_SCHEMA","Expected strict UTF-8 art-direction JSON.") from None
    require(type(doc) is dict and set(doc)==FIELDS and doc["schema"]==PROFILE
            and bounded_text(doc["style"],512) and bounded_text(doc["scene"],512)
            and bounded_text(doc["art_manifest"],512),"Expected art-direction v1 profile and declared style.")
    refs=doc["references"]
    require(type(refs) is list and 1<=len(refs)<=16,"Expected one to 16 pinned references.")
    registry={}
    for entry in refs:
        require(type(entry) is dict and entry.keys()=={"path","sha256"} and bounded_text(entry["path"],512)
                and entry["path"] not in registry and type(entry["sha256"]) is str
                and DIGEST.fullmatch(entry["sha256"]),"Invalid or repeated reference.")
        registry[entry["path"]]=entry
    require(type(doc["presets"]) is list and 1<=len(doc["presets"])<=16,"Expected one to 16 rendering presets.")
    presets={}
    for row in doc["presets"]:
        require(type(row) is dict and row.keys()==PRESET and type(row["id"]) is str
                and ID.fullmatch(row["id"]) and row["id"] not in presets
                and type(row["reference"]) is str and row["reference"] in registry
                and type(row["max_diff_ppm"]) is int and 0<=row["max_diff_ppm"]<=1_000_000
                and type(row["time_ms"]) is int and 0<=row["time_ms"]<=120_000,
                "Invalid preset metadata or missing reference.")
        presets[row["id"]]=row
    require(preset_id in presets,"Unknown art-direction preset.","MR_ART_DIRECTION_REFERENCE")
    entry=presets[preset_id]
    return doc,entry,registry[entry["reference"]]


def read_scene(workspace,path):
    raw,_=workspace.read(path,8*1024*1024)
    doc=decode(raw)
    require(type(doc) is dict and type(doc.get("visual")) is dict and type(doc["visual"].get("sprites")) is dict
            and bool(doc["visual"]["sprites"]) and type(doc.get("nodes")) is list,
            "Expected a native scene with reviewed sprite data.","MR_ART_DIRECTION_REFERENCE")
    return raw,doc


def attest_art(workspace,profile,scene,snapshot):
    try:
        source=audit(workspace.path,profile["art_manifest"])
    except (InventoryError,OSError) as exc:
        raise Fault("MR_ART_DIRECTION_REFERENCE","Cannot read the pinned source-art policy.") from exc
    require(source["ok"],"Source artwork failed its dimensional, palette or provenance policy.","MR_ART_DIRECTION_ART")
    covered={row["sprite"] for row in source["assets"] if row["path"]==profile["scene"] and row["ok"]}
    require(covered==set(scene["visual"]["sprites"]),
            "Art policy must cover every rendered source sprite.","MR_ART_DIRECTION_ART")
    require(workspace.read(profile["scene"],8*1024*1024)[0]==snapshot,
            "Scene changed during art review.","MR_ART_DIRECTION_REFERENCE")
    manifest_bytes,_=workspace.read(profile["art_manifest"],1024*1024)
    require(digest(manifest_bytes)==source["manifest_sha256"],
            "Art policy changed during review.","MR_ART_DIRECTION_REFERENCE")
    profile_table,_=validate_art(plain_json(manifest_bytes))
    for row in source["assets"]:
        spec=profile_table[row["profile"]]
        logical_width,logical_height=spec["frame"]
        frame_count=spec.get("frames",1)
        row["pixel_geometry"]={"png_size":row["metrics"]["size"],
                               "logical_frame":[logical_width,logical_height],"frames":frame_count,
                               "source_pixels_per_logical_pixel":row["metrics"]["size"][1]//logical_height}
    return source


def native_render(workspace,scene,root,time_ms):
    src=root/"scene.json"
    prepared=encode(scene)
    require(len(prepared)<=8*1024*1024,"Staged scene exceeds native input budget.")
    src.write_bytes(prepared)
    out=root/"frames"
    try:
        result=subprocess.run([str(workspace.engine),"scene-visual","render",str(src),"--out",str(out),
                               "--time-ms",str(time_ms)],cwd=root,timeout=20,check=False,capture_output=True,
                              env={"PATH":os.defpath,"LC_ALL":"C","LANG":"C","HOME":str(root)})
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise Fault("MR_ART_DIRECTION_RENDER","Native scene render failed or timed out.") from exc
    require(result.returncode==0 and len(result.stdout)<=256*1024,
            "Native scene render rejected the staged preset.","MR_ART_DIRECTION_RENDER")
    return out,decode(result.stdout)


def render(workspace,profile_path,preset_id,output,require_match=False):
    raw,_=workspace.read(profile_path,128*1024)
    data,preset,reference=checked(raw,preset_id)
    source,scene=read_scene(workspace,data["scene"])
    art=attest_art(workspace,data,scene,source)
    colors=materials(scene,preset["materials"])
    layout=stage_motion(scene,preset)
    destination=Path(output).absolute()
    require(LEAF.fullmatch(destination.name) and ".." not in destination.parts,
            "Expected a new output directory with a safe basename.","MR_ART_DIRECTION_OUTPUT")
    try:
        with project_root(destination.parent) as parent_fd:
            require(not os.path.lexists(destination),"Output already exists; use a new directory.","MR_ART_DIRECTION_OUTPUT")
            with tempfile.TemporaryDirectory(prefix="mossrail-art-stage-",dir=destination.parent) as temp:
                staged=Path(temp)
                frames,native=native_render(workspace,scene,staged,preset["time_ms"])
                frame=frames/"frame.png"
                grading=grade(frame,preset["grade"])
                with Workspace(frames,workspace.engine,read_only=True) as rendered:
                    comparison=compare(workspace,reference,"frame.png",preset["max_diff_ppm"],
                                       candidate_workspace=rendered)
                report={"schema":REPORT,"preset":preset_id,"style":data["style"],"passed":comparison["passed"],
                        "profile_sha256":digest(raw),"scene_sha256":digest(source),"source_art":art,
                        "materials":colors,"layout":layout,"grade":grading,"native":native,
                        "viewport_pixels_per_world_unit":1,"comparison":comparison}
                if require_match and not comparison["passed"]:
                    return report,3
                (frames/"render.json").unlink()
                (frames/"report.json").write_bytes(encode(report))
                try:
                    rename_noreplace(parent_fd,staged.name+"/frames",destination.name)
                except ReviewError as exc:
                    raise Fault("MR_ART_DIRECTION_OUTPUT","Cannot publish review without overwriting files.") from exc
                return report,0
    except (OSError,InventoryError) as exc:
        raise Fault("MR_ART_DIRECTION_OUTPUT","Cannot create a review in the selected output location.") from exc
