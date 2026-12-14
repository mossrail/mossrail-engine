#!/usr/bin/env python3
"""Render joint-weighted frond using Oficina pose3d skin + native maquette."""
import argparse
import json
import math
from pathlib import Path
import subprocess

parser=argparse.ArgumentParser()
parser.add_argument("engine", type=Path)
parser.add_argument("output", type=Path)
args=parser.parse_args()
engine=args.engine.resolve()
out=args.output
out.mkdir(parents=True,exist_ok=False)

def run(*args):
    result=subprocess.run([str(engine),*map(str,args)],check=True,capture_output=True,text=True)
    return json.loads(result.stdout)

def rotation(deg):
    theta=math.radians(deg/2)
    return [0,0,math.sin(theta),math.cos(theta)]

ends=[-36,20,-36]
angles=[0,60,0]
nodes=[{"id":"tip","parent":"stem","rest":{"translation":[0,1.45,0]}},
       {"id":"stem","parent":"base","rest":{"translation":[0,.85,0]}},
       {"id":"base"}]
clip={"version":1,"duration":2,"loop":True,"joints":nodes,"tracks":[
    {"joint":"stem","rotation":{"keys":[[i,rotation(x)] for i,x in enumerate(ends)]}},
    {"joint":"tip","rotation":{"keys":[[i,rotation(x)] for i,x in enumerate(angles)]}}
]}
# Continuous shared-vertex mesh, designed as a leaf with a rounded, veined middle.
# Side edges of each cross section merge toward the tips of the frond.
rows=[(.0,.10),(.30,.12),(.56,.21),(.84,.36),(1.12,.56),(1.42,.69),(1.70,.72),
      (1.98,.65),(2.26,.51),(2.54,.34),(2.78,.16),(2.95,.025)]
vertices=[]
tri=[]
for r,(y,width) in enumerate(rows):
    if y<.85:
        a,b,f="base","stem",y/.85
    else:
        a,b,f="stem","tip",min(1,(y-.85)/1.45)
    w=[[j,x] for j,x in ((a,1-f),(b,f)) if x>0]
    for u,z in [(-1,-.023),(-.43,.06),(0,.145),(.43,.06),(1,-.023)]:
        vertices.append({"position":[u*width,y-1.36,z*min(1,width*3)],"weights":w})
    if r:
        for c in range(4):
            a=5*(r-1)+c
            tri.extend([[a,a+1,a+5],[a+1,a+6,a+5]])
skin={"version":1,"clip":clip,"vertices":vertices,"triangles":tri}
path=out/"frond.skin.json"
path.write_text(json.dumps(skin,indent=2)+"\n")
command=["pose3d","skin","--in",path]
for i in range(16): command.extend(["--time",i/8])
deformed=run(*command)
frames=[]
for i,pose in enumerate(deformed["samples"]):
    mesh=[]
    for c in range(4):
        faces=[t for k,t in enumerate(deformed["triangles"]) if (k//2)%4==c]
        mesh.append({"vertices":pose["vertices"],"triangles":faces,"material":("deep","vein","vein","edge")[c]})
    # Reference static pedestal, not part of the skin.
    mesh.append({"vertices":[[-.35,-1.44,.04],[.35,-1.44,.04],[-.32,-1.31,.03],[.32,-1.31,.03],
                              [-.39,-1.51,.04],[.39,-1.51,.04]],
                 "triangles":[[0,1,2],[1,3,2],[4,5,0],[5,1,0]],"material":"clay"})
    spec={"version":1,"size":[112,112],"pixels_per_unit":21,"light":[-.4,.7,.8],
          "materials":{"deep":["#184035","#27724e","#5c9b58"],"vein":["#24503c","#4a8450","#a8bf67"],
                       "edge":["#254733","#416e46","#85a757"],"clay":["#563938","#925a44","#bb8961"]},
          "meshes":mesh,"views":[{"id":"frond","yaw":17,"pitch":5}]}
    scene=out/f"frame-{i:02}.maquette.json"
    scene.write_text(json.dumps(spec,separators=(",",":"))+"\n")
    run("workshop","maquette","--in",scene,"--out",out/f"frame-{i:02}")
    frames.append(out/f"frame-{i:02}"/"frond.png")
assert len({f.read_bytes() for f in frames})>=9
# Native 112 px first frame plus integer-scaled no-filtering gallery.
(out/"native.png").write_bytes(frames[0].read_bytes())
try:
    from PIL import Image
except ImportError:
    pass
else:
    gallery=Image.new("RGB",(672,224),"#152b29")
    gif=[]
    for i,f in enumerate(frames):
        px=Image.open(f).convert("RGBA").resize((224,224),Image.Resampling.NEAREST)
        stage=Image.new("RGB",px.size,"#152b29")
        stage.paste(px,(0,0),px)
        if i in (0,4,8): gallery.paste(stage,(224*(i//4),0))
        gif.append(stage)
    gallery.save(out/"contact.png")
    gif[0].save(out/"frond.gif",save_all=True,append_images=gif[1:],duration=125,loop=0)
print("Oficina Skin3D + maquette: 60 connected vertices, 88 triangles, 16 native frames")
