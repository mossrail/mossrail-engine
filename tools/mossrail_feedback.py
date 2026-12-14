"""Headless visual evidence from the 2D and 3D native renderers."""
import base64
from contextlib import contextmanager
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from asset_inventory import InventoryError, project_root
from mossrail_collab_git import ReviewError
from mossrail_collab_ref_journal import rename_noreplace
from mossrail_document import Fault, Workspace, decode, encode, sha
from mossrail_art_direction_compare import compare

LEAF=re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")


def require(ok,message,code="MR_FEEDBACK_SCHEMA"):
    if not ok:
        raise Fault(code,message)


@contextmanager
def staging(output):
    path=Path(output).absolute()
    require(LEAF.fullmatch(path.name) and ".." not in path.parts,
            "Expected new output directory with a safe basename.","MR_FEEDBACK_OUTPUT")
    try:
        with project_root(path.parent) as parent:
            require(not os.path.lexists(path),"Output already exists.","MR_FEEDBACK_OUTPUT")
            with tempfile.TemporaryDirectory(dir=path.parent,prefix="mossrail-feedback-") as raw:
                scratch=Path(raw)
                result=scratch/"result"
                result.mkdir()
                yield scratch,result
                rename_noreplace(parent,scratch.name+"/result",path.name)
    except (OSError,InventoryError,ReviewError) as exc:
        raise Fault("MR_FEEDBACK_OUTPUT","Cannot safely publish a new local feedback directory.") from exc


def selected(workspace,path,limit=8*1024*1024):
    raw,_=workspace.read(path,limit)
    return workspace.path/path,sha(raw)


def prefixed(folder,files):
    return {key:folder+"/"+value for key,value in files.items()}


def capture(workspace,opt):
    from PIL import Image
    from mossrail_feedback_capture import capture as run
    from mossrail_feedback_overlay import overlays,lighting_overlay
    frame_list=opt["frames"].split(",")
    require(1<=len(frame_list)<=8 and all(re.fullmatch(r"[0-9]{1,3}",f) for f in frame_list),
            "Supply a comma-separated list of one to eight frame numbers.")
    frames=list(map(int,frame_list))
    require(len(set(frames))==len(frames) and max(frames)<=600,"Invalid or repeated feedback frames.")
    project,project_hash=selected(workspace,opt["project"])
    script,input_hash=selected(workspace,opt["input"],1024*1024)
    route=None
    if opt["route"] is not None:
        route_data,_=workspace.read(opt["route"],64*1024)
        route_doc=decode(route_data)
        require(type(route_doc) is dict and route_doc.keys()=={"points"},"Expected explicit world-space route points.")
        route=route_doc["points"]
    reference=None
    if opt["reference"] is not None:
        _,pin=selected(workspace,opt["reference"],16*1024*1024)
        reference={"path":opt["reference"],"sha256":pin}
    with staging(opt["out"]) as (scratch,result):
        observed=run(workspace.engine,project,script,frames,scratch)
        alternate={item["frame"]:item for item in run(workspace.engine,project,script,frames,scratch,neutral=True)} if opt["lighting"] else {}
        samples=[]
        for row in observed:
            frame=row["frame"]
            name=f"frame-{frame}"
            folder=result/name
            folder.mkdir()
            source=Path(row["png"])
            original=folder/"full.png"
            shutil.copyfile(source,original)
            annotations=overlays(row["telemetry"],row["probe"],original,folder,route=route)
            files={"image":"full.png",**annotations["files"]}
            crop=opt["region"]
            if crop is not None:
                x,y,w,h=crop
                with Image.open(original,formats=["PNG"]) as image:
                    require(0<=x<image.width and 0<=y<image.height and 1<=w<=image.width-x and 1<=h<=image.height-y,
                            "Crop must be a nonempty rectangle inside each native image.")
                    image.crop((x,y,x+w,y+h)).save(folder/"region.png")
                files["region"]="region.png"
            sample={**annotations,"files":prefixed(name,files),
                    "probe":row["probe"],"comparison":None,"lighting":None}
            if frame in alternate:
                other=alternate[frame]
                require(other["telemetry"]==row["telemetry"],
                        "Lighting pair must preserve the simulated frame.","MR_FEEDBACK_CAPTURE")
                sample["lighting"]=lighting_overlay(original,other["png"],folder)
                sample["files"]["lighting"]=name+"/"+sample["lighting"]["file"]
            if reference is not None and frame==max(frames):
                with Workspace(folder,workspace.engine,read_only=True) as rendered:
                    sample["comparison"]=compare(workspace,reference,"full.png",0,candidate_workspace=rendered)
            samples.append(sample)
        recorded=next((item.get("recording") for item in observed if item.get("recording")),None)
        if recorded is not None:
            shutil.copyfile(recorded,result/"animation.gif")
        # Source pin is evidence of the observed authoring inputs, not a compiled code signature.
        info={"schema":"mossrail.feedback-capture/v1","source":{"project_sha256":project_hash,"input_sha256":input_hash},
              "offscreen":True,"recording":"animation.gif" if recorded is not None else None,"samples":samples}
        (result/"feedback.json").write_bytes(encode(info))
        return info


def buffer(value,expected):
    try:
        decoded=base64.b64decode(value,validate=True)
    except (ValueError,TypeError):
        raise Fault("MR_FEEDBACK_CAPTURE","Invalid base64 in native 3D output.") from None
    require(len(decoded)==expected,"Unexpected native debug buffer length.","MR_FEEDBACK_CAPTURE")
    return decoded


def spatial(workspace,opt):
    from PIL import Image
    scene,pin=selected(workspace,opt["scene"])
    query=encode({"action":"idle","ticks":1,"frame":True,"debug":True})
    with staging(opt["out"]) as (scratch,result):
        try:
            p=subprocess.run([workspace.engine,"workshop","session3d","--in",scene],input=query,
                             capture_output=True,timeout=15,cwd=scratch,
                             env={"PATH":os.defpath,"LC_ALL":"C","LANG":"C","HOME":str(scratch)})
        except (OSError,subprocess.TimeoutExpired) as exc:
            raise Fault("MR_FEEDBACK_CAPTURE","Could not complete native 3D capture.") from exc
        require(p.returncode==0 and len(p.stdout)<=1024*1024,
                "Native 3D engine rejected the selected scene.","MR_FEEDBACK_CAPTURE")
        lines=p.stdout.splitlines()
        require(len(lines)==2,"Expected one reviewed native 3D frame.","MR_FEEDBACK_CAPTURE")
        init,observed=map(decode,lines)
        require(type(init) is dict and init.get("dimension")==3 and init.get("size")==[320,180]
                and type(observed) is dict and observed.get("ok") is True
                and type(observed.get("debug_buffers")) is dict,
                "Expected native CPU 3D debug evidence.","MR_FEEDBACK_CAPTURE")
        dbg=observed["debug_buffers"]
        size=(320,180); n=size[0]*size[1]
        require(dbg.get("size")==list(size),"Native 3D debug dimensions disagree.","MR_FEEDBACK_CAPTURE")
        palette=init.get("palette")
        require(type(palette) is list and 1<=len(palette)<=64
                and all(type(c) is list and len(c)==3 and all(type(x) is int and 0<=x<=255 for x in c)
                        for c in palette),"Invalid native 3D palette.","MR_FEEDBACK_CAPTURE")
        colors=buffer(observed.get("indexed_frame"),n)
        require(max(colors)<len(palette),"Native pixel references missing palette color.","MR_FEEDBACK_CAPTURE")
        depth=buffer(dbg.get("depth_u8"),n)
        normals=buffer(dbg.get("normal_rgb8"),n*3)
        overdraw=buffer(dbg.get("overdraw_u8"),n)
        color=Image.frombytes("P",size,colors)
        color.putpalette(bytes(x for rgb in palette for x in rgb))
        color.save(result/"color.png")
        Image.frombytes("L",size,depth).save(result/"depth.png")
        Image.frombytes("RGB",size,normals).save(result/"normals.png")
        Image.frombytes("L",size,overdraw).save(result/"overdraw.png")
        files={name:{"path":name,"sha256":sha((result/name).read_bytes())}
               for name in ("color.png","depth.png","normals.png","overdraw.png")}
        report={"schema":"mossrail.feedback-spatial/v1","size":list(size),"scene_sha256":pin,
                "renderer":"native_cpu_raster","state":observed["state"],"files":files,
                "depth_min":dbg["depth_min"],"depth_max":dbg["depth_max"],
                "occupied_pixels":sum(d>0 for d in depth),"overdraw_max":max(overdraw)}
        (result/"feedback.json").write_bytes(encode(report))
        return report
