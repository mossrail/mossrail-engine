#!/usr/bin/env python3
import base64
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from PIL import Image

engine = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    png = Image.new("RGBA", (4, 2))
    png.putdata([(255,0,0,255),(0,0,0,0),(0,0,255,255),(0,255,0,128)] * 2)
    b=io.BytesIO()
    png.save(b,format="PNG")
    image="data:image/png;base64,"+base64.b64encode(b.getvalue()).decode()
    actor={"data":image,"frame_width":2,"frame_height":2,"frames":2,"fps":2,"pivot":[0,0]}
    doc={"version":1,"nodes":[{"id":"Actor","parent":"Root","local":{"position":[1,1]}},
                              {"id":"Root","local":{"position":[1,1]}}],
         "visual":{"camera":{"x":4,"y":4,"width":8,"height":8},
                   "map":{"tile":8,"rows":["x"],"palette":{"x":"#201008"}},
                   "sprites":{"Actor":actor},
                   "motion":{"duration":1,"tracks":{"Root":[{"t":0,"local":{"position":[1,1]}},
                                                        {"t":1,"local":{"position":[5,1]}}]}}}}
    source=d/"scene.json"
    def snap(name, time, ok=True):
        source.write_text(json.dumps(doc),encoding="utf-8")
        target=d/name
        p=subprocess.run([str(engine),"scene-visual","render",str(source),"--out",str(target),"--time-ms",str(time)],
                         capture_output=True,text=True,check=ok)
        if not ok:
            assert p.returncode==1 and not target.exists(),p
            return None
        return json.loads(p.stdout),Image.open(target/"frame.png").convert("RGBA")
    r,a=snap("early",0)
    assert r["layers"][0]["frame"]==0 and a.getpixel((2,2))==(255,0,0,255)
    assert a.getpixel((3,2))==(32,16,8,255)
    r,a=snap("mid",500)
    assert r["layers"][0]["frame"]==1 and a.getpixel((4,2))==(0,0,255,255)
    assert a.getpixel((5,2))==(16,136,4,255),a.getpixel((5,2))
    r,a=snap("end",2500)
    assert r["sample_seconds"]==1.0 and a.getpixel((6,2))==(255,0,0,255)
    doc["nodes"][0]["local"]["rotation_degrees"]=90
    doc["nodes"][0]["local"]["scale"]=[1,2]
    _,a=snap("rotated",0)
    assert a.getpixel((1,2))==(255,0,0,255)
    assert a.getpixel((0,2))==(255,0,0,255)
    assert a.getpixel((2,2))==(32,16,8,255)
    doc["visual"]["motion"]["tracks"]["Actor"]=[{"t":0,"local":{}},{"t":0,"local":{}}]
    snap("bad-keys",0,False)
    del doc["visual"]["motion"]["tracks"]["Actor"]
    actor["frames"]=3
    snap("bad-frames",0,False)
    actor["frames"]=2
    actor["data"]="data:image/png;base64,A===B"
    snap("bad-png",0,False)
    actor["data"]=image
    doc["visual"]["sprites"]["absent"]=actor
    snap("bad-node",0,False)
    del doc["visual"]["sprites"]["absent"]
    before=(d/"end"/"frame.png").read_bytes()
    source.write_text(json.dumps(doc),encoding="utf-8")
    proc=subprocess.run([str(engine),"scene-visual","render",str(source),"--out",str(d/"end")],
                        capture_output=True)
    assert proc.returncode==1 and before==(d/"end"/"frame.png").read_bytes()
print("Scene visual: sprites, RGBA, hierarchy, timeline, rotation, camera and invalid inputs PASS")
