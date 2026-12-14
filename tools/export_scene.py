#!/usr/bin/env python3
"""Export a native Oficina scene-graph snapshot to offline HTML or Linux x64 ZIP."""
import argparse
import hashlib
import html
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MAX_SCENE = 8 * 1024 * 1024
PAGE = """<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline';">
<title>__TITLE__ · Oficina</title><style>
:root{color-scheme:dark;font:16px system-ui;background:#10231f;color:#eaf2de}
body{margin:0 auto;padding:1rem;max-width:62rem} h1{font-size:clamp(1.4rem,4vw,2.2rem);margin:.4rem 0}
small{color:#becfbf}main{display:grid;grid-template-columns:1fr minmax(9rem,20%);gap:.7rem;margin-top:1rem}
svg{width:100%;min-height:200px;background:#182f2a;border:1px solid #426356;border-radius:12px;touch-action:manipulation}
aside{max-height:380px;overflow:auto}button{width:100%;min-height:44px;text-align:left;color:inherit;background:#203f33;border:1px solid #597465;margin:.12rem 0;padding:.4rem;border-radius:7px;overflow-wrap:anywhere}
button[aria-pressed=true]{background:#e6c579;color:#1a2820} .node{cursor:pointer} .node circle{stroke:#10231f;stroke-width:2}
.node.selected circle{stroke:#ffe5a5;stroke-width:4}text{fill:#eaf2de;font:11px system-ui;pointer-events:none}
line.link{stroke:#789082;stroke-width:1.5;stroke-dasharray:4 3}
@media(max-width:600px){main{grid-template-columns:1fr}aside{max-height:180px}}
</style></head><body><small>OFICINA · CENA 2D EXPORTADA</small><h1>__TITLE__</h1>
<p id="selection" aria-live="polite">Selecione um nó para ver sua posição no mundo.</p>
<main><svg id="stage" viewBox="0 0 600 360" role="img" aria-label="Posições e conexões entre nós"></svg><aside id="nodes" aria-label="Nós da cena"></aside></main>
<script id="scene" type="application/json">__DATA__</script>
<script>
'use strict';
const graph=JSON.parse(document.getElementById('scene').textContent);
const ns='http://www.w3.org/2000/svg', stage=document.getElementById('stage'), list=document.getElementById('nodes');
const status=document.getElementById('selection');
const elem=(name,attrs)=>{const e=document.createElementNS(ns,name);Object.entries(attrs).forEach(([k,v])=>e.setAttribute(k,v));return e};
const nodes=new Map(graph.nodes.map(n=>[n.id,n]));
let minX=0,maxX=0,minY=0,maxY=0;
for (const {world:w} of nodes.values()){minX=Math.min(minX,w[4]);maxX=Math.max(maxX,w[4]);minY=Math.min(minY,w[5]);maxY=Math.max(maxY,w[5]);}
const extent=Math.max(1,Math.abs(minX),Math.abs(maxX),Math.abs(minY),Math.abs(maxY));
minX/=extent;maxX/=extent;minY/=extent;maxY/=extent;
const s=Math.min(440/Math.max(.0001,maxX-minX),235/Math.max(.0001,maxY-minY));
const xy=n=>[300+(n.world[4]/extent-(minX+maxX)/2)*s,180+(n.world[5]/extent-(minY+maxY)/2)*s];
for(const n of nodes.values()){
 const p=nodes.get(n.parent);
 if(!p)continue;
 const [x1,y1]=xy(n),[x2,y2]=xy(p);
 stage.append(elem('line',{class:'link',x1,y1,x2,y2}));
}
const choices=[];
function select(item){
 for(const x of choices){x.button.setAttribute('aria-pressed',String(item===x));x.group.classList.toggle('selected',item===x);}
 const f=v=>new Intl.NumberFormat('pt-BR',{maximumFractionDigits:4}).format(v);
 status.textContent=item.n.id+' · X '+f(item.n.world[4])+' · Y '+f(item.n.world[5])+(item.n.parent?' · Filho de '+item.n.parent:' · Raiz');
}
for(const [i,n] of [...nodes.values()].entries()){
 const [cx,cy]=xy(n);
 const group=elem('g',{class:'node','data-index':i});
 const circle=elem('circle',{cx,cy,r:8,fill:n.parent?'#9cceaf':'#e0bd76'});
 const label=elem('text',{x:cx+12,y:cy+4});label.textContent=n.id.length>24?n.id.slice(0,23)+'…':n.id;
 group.append(circle,label);stage.append(group);
 const button=document.createElement('button');button.type='button';button.textContent=n.id;button.setAttribute('aria-pressed','false');list.append(button);
 const item={n,button,group};choices.push(item);button.addEventListener('click',()=>select(item));group.addEventListener('click',()=>select(item));
}
if(!choices.length)status.textContent='A cena não tem nós.';
</script></body></html>
"""

LAUNCHER = """#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")"
exec ./engine scene-graph resolve scene.json
"""

def digest(data):
    return hashlib.sha256(data).hexdigest()

def atomic_new(path, data):
    # Link instead of replace: never overwrite an existing export.
    path = path.absolute()
    with tempfile.NamedTemporaryFile(dir=path.parent) as f:
        f.write(data)
        f.flush()
        os.link(f.name, path)

def run(args):
    scene, engine = args.scene.resolve(), args.engine.resolve()
    if not scene.is_file() or scene.stat().st_size > MAX_SCENE:
        raise ValueError("Informe um JSON de cena de até 8 MiB.")
    source = scene.read_bytes()
    with tempfile.TemporaryDirectory() as d:
        stable = Path(d) / "scene.json"
        stable.write_bytes(source)
        verified = subprocess.run([str(engine), "scene-graph", "resolve", str(stable)],
                                  capture_output=True, check=True, timeout=30).stdout
    graph = json.loads(verified)
    if len(graph["nodes"]) > 2000 and args.target == "web":
        raise ValueError("Exportação Web: até 2000 nós por cena.")
    if args.target == "web":
        safe_json = json.dumps(graph, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
        title = html.escape(args.title or scene.stem)
        data = PAGE.replace("__DATA__", safe_json)
        # Only replace the placeholders preceding the embedded user data.
        head, rest = data.split('<script id="scene"', 1)
        data = (head.replace("__TITLE__", title) + '<script id="scene"' + rest).encode()
    else:
        payload = engine.read_bytes()
        if payload[:6] != b"\x7fELF\x02\x01" or len(payload) < 64 or payload[18:20] != b"\x3e\x00":
            raise ValueError("O alvo Linux exige o binário Oficina ELF x86-64.")
        files = {"run.sh":LAUNCHER.encode(), "scene.json":source, "engine":payload,
                 "LICENSE":(ROOT/"LICENSE").read_bytes(),
                 "zlib.LICENSE":(ROOT/"third_party/zlib.LICENSE").read_bytes(),
                 "nlohmann.LICENSE":(ROOT/"third_party/nlohmann/LICENSE.MIT").read_bytes(),
                 "tomlplusplus.LICENSE":(ROOT/"third_party/tomlplusplus/LICENSE").read_bytes()}
        manifest = {"version":1, "target":"linux-x64", "entry":"run.sh",
                    "runtime":"scene-graph", "files":{k:digest(v) for k,v in files.items()}}
        files["oficina-export.json"] = (json.dumps(manifest, indent=2,sort_keys=True)+"\n").encode()
        out = io.BytesIO()
        with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for name,v in sorted(files.items()):
                info = zipfile.ZipInfo(name)
                info.create_system = 3
                mode = 0o755 if name in {"engine","run.sh"} else 0o644
                info.external_attr = (stat.S_IFREG | mode) << 16
                z.writestr(info,v,compress_type=zipfile.ZIP_DEFLATED)
        data = out.getvalue()
    atomic_new(args.out,data)
    print(json.dumps({"target":args.target,"nodes":len(graph["nodes"]),"bytes":len(data),
                      "sha256":digest(data),"file":str(args.out)}, ensure_ascii=False))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("target",choices=("web","linux-x64"))
    p.add_argument("scene",type=Path)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--engine",type=Path,default=ROOT/"build/engine")
    p.add_argument("--title")
    try:
        run(p.parse_args())
    except subprocess.CalledProcessError as e:
        print(e.stderr.decode(errors="replace").strip() or "Falhou a validação nativa.",file=sys.stderr)
        return 1
    except (ValueError,OSError,subprocess.TimeoutExpired) as e:
        print(str(e),file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
