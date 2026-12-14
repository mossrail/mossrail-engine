"""Independent decode, pass-isolation, tooling and production-graph checks."""
from hashlib import sha256
from pathlib import Path
import json
import shutil
import subprocess
import tempfile
import sys
import wave
from array import array

from PIL import Image, ImageChops, PngImagePlugin

ROOT=Path(__file__).resolve().parents[1]


def test(exe):
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        def write(name,obj):
            file=root/name
            file.write_text(json.dumps(obj,ensure_ascii=False)+"\n")
            return file
        def call(*args, failure=False):
            result=subprocess.run([exe,*map(str,args),"--json"],text=True,capture_output=True,timeout=90)
            assert result.returncode==int(failure),(result.args,result.stdout,result.stderr)
            return json.loads(result.stderr if failure else result.stdout)

        image=Image.new("RGBA",(64,65))
        for y in range(65):
            for x in range(64):
                image.putpixel((x,y),(4*x,3*y,(x*19+y*79)%256,0 if y==64 else 37+(x*11+y*9)%219))
        meta=PngImagePlugin.PngInfo()
        meta.add(b"sRGB",b"\x00")
        image.save(root/"original.png",pnginfo=meta)
        spec=write("spec.json",{"version":2,"id":"sintetico","palette":["#aef6d4"]})
        ingest=call("asset","import","--faithful","--in",root/"original.png","--spec",spec,"--out",root/"ingest")
        assert ingest["visible_rgba_values"]==4096
        assert ingest["color"]["source_chunks"][0]["kind"]=="sRGB"
        archived=root/"ingest"/ingest["original"]
        assert archived.read_bytes()==(root/"original.png").read_bytes()
        asset=root/"ingest/asset.json"
        call("asset","render","--in",asset,"--out",root/"poses")
        out=Image.open(root/"poses/pose-0-1x.png")
        assert out.crop((0,0,64,64)).tobytes()==image.crop((0,0,64,64)).tobytes()
        command=write("patch.json",{"version":1,"base_revision":ingest["revision"],"operations":[
            {"op":"pencil","frame":"idle","layer":"accessory","region":[3,4,1,1],"point":[3,4],"color":"0"}]})
        call("asset","patch","--in",asset,"--patch",command,"--out",root/"variant.json")
        difference=call("asset","diff","--before",asset,"--after",root/"variant.json")
        assert difference["frames"][0]["changed_pixels"]==1
        call("asset","patch","--in",root/"variant.json","--patch",command,"--out",root/"bad-output.json",failure=True)
        assert not (root/"bad-output.json").exists()
        assert archived.read_bytes()==(root/"original.png").read_bytes()
        background=Image.new("P",(64,65),0)
        background.putpalette([100,140,155]+[0]*765)
        background.save(root/"indexed.png")
        call("asset","composite","--in",asset,"--background",root/"indexed.png","--out",root/"composite")
        actual=Image.open(root/"composite/composite.png").convert("RGBA")
        expected=Image.alpha_composite(background.convert("RGBA"),image)
        assert ImageChops.difference(actual.convert("RGB"),expected.convert("RGB")).getextrema()==((0,0),(0,0),(0,0))

        assetFile=write("dep.json",{"value":1})
        graph=write("graph.json",{"version":1,"nodes":{
            "art":{"kind":"part","file":"dep.json"},
            "scene":{"kind":"scene","file":"spec.json","dependencies":["art"]},
            "film":{"kind":"film","file":"patch.json","dependencies":["scene"]},
            "another":{"kind":"art","file":"original.png"}}})
        cache=root/"cache.json"
        cold=call("build","explain","--in",graph,"--cache",cache)
        assert all(not n["hit"] for n in cold["nodes"])
        warm=call("build","explain","--in",graph,"--cache",cache)
        assert all(n["hit"] for n in warm["nodes"])
        assetFile.write_text('{"value":2}')
        partial=call("build","explain","--in",graph,"--cache",cache)
        assert {n["id"] for n in partial["nodes"] if not n["hit"]}=={"art","scene","film"}
        cyclic=json.loads(graph.read_text());cyclic["nodes"]["art"]["dependencies"]=["film"]
        problem=call("build","explain","--in",write("cycle.json",cyclic),"--cache",cache,failure=True)
        assert "cycle" in problem["diagnostics"][0]["message"]
        # Material sheet with a live source, protected shoreline, blocker and explicit study.
        Image.new("RGBA",(96,54),(60,96,120,255)).save(root/"base.png")
        paint=write("paint.json",{"version":1,"id":"teste","size":[96,54],"base":"base.png",
          "materials":[{"id":"water","role":"água","color":"#4477cc","polygons":[[[0,31],[96,31],[96,54],[0,54]]]},
                       {"id":"wall","role":"oclusor","color":"#a04020","polygons":[[[43,0],[51,0],[51,54],[43,54]]]},
                       {"id":"ground","role":"margem","color":"#cbd180","polygons":[[[0,0],[42,0],[42,31],[0,31]],[[52,0],[96,0],[96,31],[52,31]]]}],
          "reflections":[{"target":"water","axis":31,"ripple":2,"opacity":.35,"max_depth":22}],
          "lights":[{"id":"candeeiro","at":[30,16],"color":"#ffcd9e","radius":53,"strength":.43,"flicker":.2,"steps":12,
                     "targets":["ground","water"],"occluders":["wall"]}],
          "studies":[{"label":"reflexo bloqueado pelo paredão","rect":[31,21,32,25]}]})
        A=call("scene","paint","--in",paint,"--out",root/"a","--tick",0)
        B=call("scene","paint","--in",paint,"--out",root/"b","--tick",9)
        assert A["passes"][0]["written_pixels"]>0 and A["passes"][1]["blocked_pixels"]>0
        assert A["passes"][1]["written_pixels"]>0
        assert sha256((root/"a/scene.png").read_bytes()).digest()!=sha256((root/"b/scene.png").read_bytes()).digest()
        water=Image.open(root/"a/reflections.png")
        assert water.getpixel((45,42))[3]==0 and water.getpixel((19,42))[3]>0
        assert Image.open(root/"a/study-0-4x.png").size==(128,100)
        for viewport in ("[320,180]","[240,320]"):
            for view in ("title","play","chapter","ending"):
                report=call("ui","inspect","--in",ROOT/"games/lume/interface.json","--view",view,"--size",viewport)
                assert report["safe"] and report["nodes"],(viewport,view,report)

        def make_source(name, channel, base):
            folder=root/name
            folder.mkdir()
            frames=[]
            for t in range(6):
                rgba=[0,0,0,255];rgba[channel]=40+t*25
                path=folder/f"{t}.png"
                Image.new("RGBA",(320,180),tuple(rgba)).save(path)
                frames.append({"tick":t,"file":path.name,"sha256":sha256(path.read_bytes()).hexdigest()})
            for path in ["audio","music","ambience","sfx","voice_ui"]:
                with wave.open(str(folder/f"{path}.wav"),"wb") as wav:
                    wav.setparams((1,2,48000,0,"NONE",""))
                    values=array("h")
                    for t in range(6): values.extend([base+t*120 for _ in range(800)])
                    wav.writeframes(values.tobytes())
            audio={"sha256":sha256((folder/"audio.wav").read_bytes()).hexdigest(),
                   "stems":{stem:{"sha256":sha256((folder/f"{stem}.wav").read_bytes()).hexdigest()}
                            for stem in ("music","ambience","sfx","voice_ui")}}
            (folder/"scene.json").write_text(json.dumps({"version":1,"kind":"fixture","timebase":[1,60],"start":0,"end":6,
               "resolution":[320,180],"frames":frames,"audio":audio}))
        make_source("source-a",0,2300);make_source("source-b",1,5100)
        frame={"wide":[0,0,320,180],"vertical":[100,10,90,160],"hook":"oráculo de transição"}
        shots=[dict(frame,id="a",source="source-a",**{"in":0,"out":3}),
               dict(frame,id="b",source="source-b",transition="crossfade",fade_ticks=3,**{"in":0,"out":3})]
        edl=write("cut.json",{"version":1,"title":"Teste","story":"Dois takes avançam no mesmo tempo.","shots":shots})
        edit=call("trailer","render","--in",edl,"--out",root/"edit")
        assert edit["ticks"]==6 and edit["shots"][1]["handle_from"]==3
        for index in (0,1):
            pixel=Image.open(root/"edit/wide"/f"frame-{3+index:05}.png").getpixel((320,180))
            alpha=(index+1)/3
            expected=(int((40+(3+index)*25)*(1-alpha)),int((40+index*25)*alpha),0,255)
            assert pixel==expected,(pixel,expected)
        shots[0]["out"]=5
        write("cut.json",{"version":1,"title":"Teste","story":"Sem handles.","shots":shots})
        error=call("trailer","render","--in",edl,"--out",root/"reject",failure=True)
        assert error["diagnostics"][0]["asset"]=="b" and not (root/"reject").exists()
        shots[1]["handle_policy"]="cut"
        write("cut.json",{"version":1,"title":"Teste","story":"Fallback explícito.","shots":shots})
        fallback=call("trailer","render","--in",edl,"--out",root/"fallback")
        assert fallback["shots"][1]["transition"]=="cut" and fallback["shots"][1]["requested_transition"]=="crossfade"
        print("Studio: 4096 RGBA unique, exact source, mask/over, edits, graph invalidation, protected water, UI and moving crossfade.")


if __name__=="__main__":
    test(str(Path(sys.argv[1]).resolve()))
