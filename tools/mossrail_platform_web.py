"""Package a pinned Mossrail WASM player with optional WebGPU presentation."""
from hashlib import sha256
from pathlib import Path
import argparse
import html
import json
import re

from asset_inventory import InventoryError, project_root
from mossrail_document import Fault, write_new
from portable_runtime.package_accessibility import verified_wasm

HERE=Path(__file__).resolve().parent/"portable_runtime"
SCHEMA="mossrail.platform-web/v1"


def _need(ok, msg):
    if not ok:
        raise Fault("MR_PLATFORM_WEB",msg)


def package(root,base,out,*,prefer_webgpu=True):
    """Return package receipt; exclusive HTML output, no network or base changes."""
    _need(type(prefer_webgpu) is bool,"Invalid WebGPU preference.")
    root,base,out=Path(root),Path(base),Path(out)
    if not base.is_absolute(): base=root/base
    if not out.is_absolute(): out=root/out
    _need(out.suffix.lower()==".html","Portable destination must be HTML.")
    try:
        wasm,digest,seed=verified_wasm(base)
    except (InventoryError,ValueError,OSError,Fault):
        raise Fault("MR_PLATFORM_WEB","Invalid pinned portable WASM source.") from None

    js=(HERE/"player.js").read_text(encoding="utf-8")
    original="""    const ctx=canvas.getContext('2d',{alpha:false});
    const imageData=ctx.createImageData(width,height);"""
    replace=("    const surface=await MossrailWebGPUPlatform.create(canvas,width,height,"
             f"{{preferWebGPU:{'true' if prefer_webgpu else 'false'}}});\n"
             "    globalThis.MossrailWebGPU=surface;\n"
             "    const imageData=new ImageData(width,height);")
    paint="painted=true;ctx.putImageData(imageData,0,0);"
    _need(js.count(original)==1 and js.count(paint)==1,"Installed WASM player paint contract changed.")
    js=js.replace(original,replace).replace(paint,"painted=true;surface.present(imageData.data);")
    bridge=(HERE/"webgpu_platform.js").read_text(encoding="utf-8")
    _need(all("</script" not in s.lower() for s in (js,bridge)),"Unexpected closing script in installed source.")
    template=(HERE/"player.html").read_text(encoding="utf-8")
    marker="<script>@OF_JS@</script>"
    _need(template.count(marker)==1,"Installed portable HTML marker changed.")
    template=template.replace(marker,"<script>@OF_BRIDGE@</script>\n"+marker)
    values={"TITLE":html.escape("Mossrail · plataforma Web"),
            "WASM":wasm,"JS":js,"BRIDGE":bridge,"SEED":"" if seed is None else str(seed)}
    output=re.sub(r"@OF_(TITLE|WASM|JS|BRIDGE|SEED)@",lambda m:values[m[1]],template).encode("utf-8")
    try:
        with project_root(out.parent) as folder:
            write_new(folder,out.name,output,mode=0o644)
    except (OSError,InventoryError):
        raise Fault("MR_PLATFORM_WEB","Could not create a new local HTML package.") from None
    return {"schema":SCHEMA,"index_sha256":sha256(output).hexdigest(),"wasm_sha256":digest,"bytes":len(output),
            "prefer_webgpu":prefer_webgpu,"fallback":"canvas2d","scope":"presenter-only-no-hardware-claim"}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root",type=Path,default=Path.cwd())
    ap.add_argument("--base",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--canvas2d",action="store_true")
    a=ap.parse_args()
    try:
        out=package(a.root,a.base,a.out,prefer_webgpu=not a.canvas2d)
    except Fault as e:
        print(json.dumps({"ok":False,"diagnostics":[e.data]}))
        return 2
    print(json.dumps({"ok":True,**out}))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
