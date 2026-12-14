"""Evidence of programmatic counterparts to real scene editor surfaces."""
from base64 import b64encode
from hashlib import sha256
from pathlib import Path
import json
import os
import re
import subprocess
import tempfile

from mossrail_document import Fault, Workspace, decode

SCHEMA = "mossrail.architecture-visual/v1"
EDITOR = "tools/scene-editor.html"
CONTROLS = {
    "hierarchy": ("hierarchy", "inspector","prefab-export","prefab-import"),
    "terrain": ("mr-terrain-open", "mr-terrain-apply", "paint-map", "map-brush"),
    "raster": ("stage-preview", "canvas"),
    "assets": ("png-art", "png-file"),
    "timeline": ("tab-timeline", "motion-time", "motion-key", "motion-delete"),
}


def _need(ok, kind="PROOF"):
    if not ok:
        raise Fault("MR_ARCH_VISUAL_" + kind, "Visual architecture probe could not verify its scoped invariant.")


def _native(engine, *args):
    try:
        p = subprocess.run([str(engine), *map(str, args)], stdin=subprocess.DEVNULL,
                           capture_output=True, timeout=20,
                           env={"PATH": os.defpath, "LANG": "C.UTF-8"})
    except (OSError, subprocess.TimeoutExpired):
        raise Fault("MR_ARCH_VISUAL_NATIVE", "Local visual backend unavailable.") from None
    _need(p.returncode == 0 and 0 < len(p.stdout) <= 128 * 1024, "NATIVE")
    result = decode(p.stdout)
    _need(type(result) is dict, "NATIVE")
    return result


def _editor(markup):
    text = markup.decode("utf-8")
    for ids in CONTROLS.values():
        for id in ids:
            # Terrain dialog elements are created by an embedded module; static
            # IDs live in actual editor markup. Neither witness implies GUI parity.
            if id.startswith("mr-terrain-"):
                _need(bool(re.search(r"\bb\([^\n]*?,\s*['\"]" + id + r"['\"]\s*\)", text)), "EDITOR")
            else:
                _need(bool(re.search(r"\bid=['\"]" + id + r"['\"]", text)), "EDITOR")
    return {kind: ["#" + c for c in ids] for kind, ids in CONTROLS.items()}


def _stage(path, doc):
    path.write_bytes(json.dumps(doc, ensure_ascii=True, allow_nan=False).encode("ascii"))


def _clear_probe(asset, revision):
    for frame in asset.get("frames", []):
        for layer, cel in frame.get("cels", {}).items():
            for y, row in enumerate(asset.get("cels", {}).get(cel, [])):
                for x, pixel in enumerate(row):
                    if pixel != ".":
                        return {"version": 1, "base_revision": revision, "operations": [
                            {"op": "clear", "frame": frame["id"], "layer": layer,
                             "region": [x, y, 1, 1]}]}, frame["id"], [x,y]
    raise Fault("MR_ARCH_VISUAL_ASSET", "Native import contains no visible editable pixel.")


def run(root, spec):
    """Run native CLI counterparts read-only on an exact pair of selected local files."""
    if not isinstance(root, Workspace):
        with Workspace(root, Path(root) / "build/engine", read_only=True) as ws:
            return run(ws, spec)
    _need(type(spec) is dict and spec.keys() == {"png", "import_spec"} and
          all(type(spec[k]) is str and spec[k].lower().endswith(ext)
              for k, ext in (("png", ".png"), ("import_spec", ".json"))), "SPEC")
    # This uses bounded trusted authoring executables and is not a new managed
    # native allowlist entry; fail closed instead of evading that policy.
    _need(root.native_pin is None and root.native_budget is None, "MANAGED_UNSUPPORTED")
    markup, _ = root.read(EDITOR, 16 * 1024**2)
    selectors = _editor(markup)
    png, _ = root.read(spec["png"], 512 * 1024)
    imp, _ = root.read(spec["import_spec"], 128 * 1024)
    _need(png.startswith(b"\x89PNG\r\n\x1a\n") and type(decode(imp)) is dict, "SPEC")
    try:
        from PIL import Image
        from io import BytesIO
    except ImportError:
        raise Fault("MR_ARCH_VISUAL_DEPENDENCY", "Pillow is required for RGBA comparisons.") from None
    try:
        with Image.open(BytesIO(png), formats=["PNG"]) as image:
            w,h=image.size
            _need(1 <= w <= 512 and 1 <= h <= 512 and not getattr(image,"is_animated",False), "SPEC")
            sprite=image.convert("RGBA")
    except (OSError, ValueError, SyntaxError):
        raise Fault("MR_ARCH_VISUAL_SPEC", "Could not decode selected static PNG.") from None

    with tempfile.TemporaryDirectory(prefix="mossrail-arch-visual-") as directory:
        d=Path(directory)
        graph_file=d/"hierarchy.json"
        _stage(graph_file,{"version":1,"nodes":[
            {"id":"actor","parent":"stage","local":{"position":[4,0]}},
            {"id":"stage","local":{"position":[20,10],"rotation_degrees":90}}]})
        resolved=_native(root.engine,"scene-graph","resolve",graph_file)
        nodes={item["id"]:item for item in resolved["nodes"]}
        _need(nodes["actor"]["parent"]=="stage" and nodes["actor"]["world"][4:]==[20.0,14.0],"HIERARCHY")

        px,py,move=16,24,8
        vw,vh=w+32,h+32
        scene={"version":1,"nodes":[{"id":"probe","local":{"position":[px,py]}}],
               "visual":{"camera":{"x":vw/2,"y":vh/2,"width":vw,"height":vh},
                         "map":{"tile":8,"rows":["A.",".A"],"palette":{"A":"#1F5D27"}},
                         "sprites":{"probe":{"data":"data:image/png;base64,"+b64encode(png).decode("ascii"),
                                             "frame_width":w,"frame_height":h,"frames":1,"fps":8,"pivot":[0,0]}},
                         "motion":{"duration":1,"tracks":{"probe":[
                             {"t":0,"local":{"position":[px,py]}},
                             {"t":.75,"local":{"position":[px+move,py]}}]}}}}
        scene_file=d/"scene.json"
        _stage(scene_file,scene)
        renders={}
        for time in (0,750):
            dest=d/str(time)
            status=_native(root.engine,"scene-visual","render",scene_file,"--out",dest,"--time-ms",time)
            _need(status.get("time_ms")==time and status.get("rendering")=="native_cpu_rgba_nearest")
            frame=(dest/"frame.png").read_bytes()
            with Image.open(BytesIO(frame),formats=["PNG"]) as img:
                image=img.convert("RGBA")
            _need(image.size==(vw,vh))
            renders[time]=(image,sha256(frame).hexdigest())
        before,before_hash=renders[0]
        after,after_hash=renders[750]
        terrain_samples=[[4,4],[12,4],[12,12]]
        ground=[list(before.getpixel(tuple(point))) for point in terrain_samples]
        _need(ground==[[31,93,39,255],[0,0,0,0],[31,93,39,255]])
        # Only compare originally opaque texels; the renderer is permitted to
        # normalize transparent RGB and blend fractional alpha over its target.
        original=sprite.tobytes()
        def check_raster(result):
            rendered=result.tobytes()
            n=0
            for a in range(3,len(original),4):
                if original[a]==255:
                    _need(rendered[a-3:a+1]==original[a-3:a+1])
                    n+=1
            _need(n>0)
            return n
        n=check_raster(before.crop((px,py,px+w,py+h)))
        _need(check_raster(after.crop((px+move,py,px+move+w,py+h)))==n)
        b0=before.crop((0,py,vw,vh)).getbbox()
        b1=after.crop((0,py,vw,vh)).getbbox()
        _need(b0 and b1==(b0[0]+move,b0[1],b0[2]+move,b0[3]) and before_hash!=after_hash)

        # Import only staged reviewed bytes. The native patch runs exclusively
        # in dry-run mode against the import's exact observed revision.
        png_file,imp_file,asset_file=(d/x for x in ("reviewed.png","import.json","asset.json"))
        png_file.write_bytes(png)
        imp_file.write_bytes(imp)
        imported=_native(root.engine,"asset","import","--in",png_file,"--spec",imp_file,
                         "--out",asset_file,"--json")
        _need(imported.get("lossless") is True and asset_file.is_file(), "ASSET")
        asset_before=asset_file.read_bytes()
        inspected=_native(root.engine,"asset","inspect","--in",asset_file,"--json")
        revision=inspected.get("revision")
        _need(type(revision) is str and re.fullmatch(r"[0-9a-f]{64}",revision), "ASSET")
        patch,frame_id,position=_clear_probe(decode(asset_before),revision)
        patch_path=d/"patch.json"
        _stage(patch_path,patch)
        variant=d/"never-written.json"
        edited=_native(root.engine,"asset","patch","--in",asset_file,"--patch",patch_path,
                       "--out",variant,"--dry-run","--json")
        _need(not variant.exists() and asset_file.read_bytes()==asset_before and
              sum(c.get("changed_pixels",0) for c in edited.get("changes",[]))==1, "ASSET")
    _need(root.read(spec["png"],512*1024)[0]==png and root.read(spec["import_spec"],128*1024)[0]==imp)
    return {"schema":SCHEMA,"editor_sha256":sha256(markup).hexdigest(),
            "scope":"same-data-contract-and-native-counterparts-not-gui-pixel-parity",
            "operations":{
                "hierarchy":{"editor":selectors["hierarchy"],"route":"scene-graph resolve","contract":"nodes[].parent/local",
                             "parent":"stage","world_position":nodes["actor"]["world"][4:]},
                "terrain":{"editor":selectors["terrain"],"route":"scene-visual render","contract":"visual.map",
                           "samples":terrain_samples,"rgba":ground},
                "raster":{"editor":selectors["raster"],"route":"scene-visual render","contract":"visual.sprites",
                          "opaque_texels_matching":n,"preview_sha256":before_hash},
                "assets":{"editor":selectors["assets"],"routes":["asset import","asset inspect","asset patch --dry-run"],
                          "lossless_import":True,"revision":revision,"probe_frame":frame_id,"pixel":position,
                          "dry_run_changed_pixels":1,"writes_to_source":False,"editor_pixel_patch_equivalent":False},
                "timeline":{"editor":selectors["timeline"],"route":"scene-visual render --time-ms",
                            "contract":"visual.motion","samples_ms":[0,750],"delta_px":[move,0],
                            "preview_sha256":[before_hash,after_hash]}}}
