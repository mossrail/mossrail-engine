"""Exercise the native 3D session protocol, collision and repeatable indexed frames."""
import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from PIL import Image

engine=Path(sys.argv[1]).resolve()

with tempfile.TemporaryDirectory() as folder:
    root=Path(folder)
    world={
        "version":1,"ticks":160,"sky":0,
        "palette":["#8cb4b2","#85635e","#aa8666","#d9ba89","#517b74","#6c9c78","#9eac80","#b26663","#d88c72","#f0aa87"],
        "materials":{"wood":[1,2,3],"floor":[4,5,6],"player":[7,8,9]},
        "camera":{"projection":"perspective","distance":6},
        "player":{"at":[0,0,0],"material":"player"},
        "boxes":[{"id":"floor","min":[-8,-.5,-8],"max":[8,0,8],"material":"floor"},
                 {"id":"ledge","min":[-4,0,2],"max":[4,.55,2.65],"material":"wood"},
                 {"id":"column","min":[2,0,4],"max":[3,2,5],"material":"wood"}]}
    src=root/"space.json"
    def put(): src.write_text(json.dumps(world))
    put()
    commands=[dict(action="not-real"),dict(action="n",ticks=40),dict(action="n",jump=True,ticks=30),
              dict(action="n",ticks=30),dict(action="turn_right",ticks=12),dict(end=True)]
    def run(output):
        p=subprocess.run([str(engine),"workshop","session3d","--in",str(src),"--out",str(root/output)],
                         input="".join(json.dumps(q)+"\n" for q in commands),
                         text=True,check=True,capture_output=True)
        return [json.loads(q) for q in p.stdout.splitlines()]
    first=run("first")
    assert first[0]["dimension"]==3 and first[0]["size"]==[320,180]
    assert not first[1]["ok"] and first[1]["next_tick"]==0
    stood=first[2]["state"]
    assert stood["grounded"] and 1.69<stood["position"][2]<1.71 and any(x["box"]=="ledge" for x in stood["hits"]),stood
    hopped=first[3]["state"]
    assert hopped["position"][2]>2.8,hopped
    grounded=first[4]["state"]
    assert grounded["grounded"] and grounded["position"][2]>4.8,grounded
    assert first[5]["state"]["yaw"]>18
    video=base64.b64decode(first[5]["indexed_frame"])
    assert len(video)==320*180 and len(set(video))>4
    assert run("second")==first
    with Image.open(root/"first"/"last.png") as im:
        colors=[bytes([*v,255]) for v in first[0]["palette"]]
        assert im.convert("RGBA").tobytes()==b"".join(colors[i] for i in video)
    world["camera"]["projection"]="orthographic"
    put()
    alternate=run("ortho")
    assert alternate[5]["state"]==first[5]["state"] and alternate[5]["indexed_frame"]!=first[5]["indexed_frame"]
    sprite=Image.new("RGBA",(8,8))
    for y in range(2,7):
        for x in range(1,7): sprite.putpixel((x,y),(207,71,136,255))
    sprite.save(root/"tiny.png")
    world["palette"].append("#cf4788")
    world["player"]["sprite"]={"file":"tiny.png","size":[.85,1.4],"pivot":[4,7]}
    put()
    with_sprite=run("sprite")
    rgba=base64.b64decode(with_sprite[5]["indexed_frame"])
    assert rgba.count(10)>15 and with_sprite[5]["state"]==first[5]["state"]
    assert with_sprite==run("sprite-repeat")

    # A native editable rig-less sprite flips cels by tick, without moving the collider.
    world["palette"].append("#6aaaad")
    asset={"version":1,"id":"cel2d","size":[4,4],"palette":["#cf4788","#6aaaad"],
       "layers":[{"id":"body"}],"cels":{"a":["....",".00.",".00.","...."],"b":["....",".11.",".11.","...."]},
       "frames":[{"id":id,"duration":1,"pivot":[2,3],"cels":{"body":id}} for id in ("a","b")]}
    (root/"cels.json").write_text(json.dumps(asset))
    world["player"]["sprite"]={"asset":"cels.json","frames":["a","b"],"size":[.85,1.4],"period":1}
    put()
    short=subprocess.run([str(engine),"workshop","session3d","--in",str(src)],input='{"action":"idle"}\n'*2,
        text=True,capture_output=True,check=True)
    head,one,two=[json.loads(x) for x in short.stdout.splitlines()]
    assert one["state"]["position"]==two["state"]["position"]
    assert 10 in base64.b64decode(one["indexed_frame"]) and 11 in base64.b64decode(two["indexed_frame"])

    del world["player"]["sprite"]
    world["sprites"]=[{"file":"tiny.png","at":[0,0,1.6],"size":[.65,.7],"pivot":[4,7]}]
    def idle_frame():
        put()
        out=subprocess.run([str(engine),"workshop","session3d","--in",str(src)],input='{"action":"idle"}\n',
                           text=True,check=True,capture_output=True)
        return base64.b64decode(json.loads(out.stdout.splitlines()[1])["indexed_frame"])
    assert 10 in idle_frame()
    world["boxes"].append({"id":"cover","min":[-1.2,0,.9],"max":[1.2,3,1.15],"material":"wood"})
    assert 10 not in idle_frame()

print("Espacial: real 3D movement/height, blocked ledge, jump, camera orbit, two projections, animated 2.5D billboard and repeatable frames")
