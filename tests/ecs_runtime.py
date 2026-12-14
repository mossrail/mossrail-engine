"""Run the real native player loop, then consume its live-state capture through the ECS CLI."""
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demos/portable/ronda-neon"

def main():
    engine = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        def run(*args, status=0):
            result = subprocess.run([engine,*map(str,args)], capture_output=True,text=True,timeout=25)
            assert result.returncode == status,(args,result.stdout,result.stderr)
            return result.stdout
        def batch(doc, status=0):
            path=root/"batch.json"
            path.write_text(json.dumps({"version":1,**doc}))
            return json.loads(run("ecs","apply",path,status=status))
        def expect_failure(ops,code,index,**source):
            result=batch(dict(source,ops=ops),2)
            assert result["code"]==code and result["operation_index"]==index, result
            assert "world" not in result and "results" not in result
        def play(name,ecs):
            out=root/name
            run("--project",DEMO,"--frames",200,"--input",DEMO/"input.json","--out",out,
                "--scale",1,"--capture",1,*(("--ecs",1) if ecs else ()))
            return out
        ordinary=play("ordinary",False)
        obs=play("observed",True)
        assert not (ordinary/"world.ecs.json").exists()
        for artifact in ("telemetry.json","screenshot.png","animation.gif","audio.wav"):
            assert (ordinary/artifact).read_bytes() == (obs/artifact).read_bytes(),artifact
        bare=root/"headless"
        run("--project",DEMO,"--frames",200,"--input",DEMO/"input.json","--out",bare,"--headless",1,"--ecs",1)
        assert {f.name for f in bare.iterdir()}=={"telemetry.json","world.ecs.json"}
        assert (bare/"world.ecs.json").read_bytes()==(obs/"world.ecs.json").read_bytes()
        rendered=json.loads((obs/"telemetry.json").read_text())
        headless=json.loads((bare/"telemetry.json").read_text())
        assert headless["visual_diagnostics"] is False and "scale" not in headless and "gif_first_frame" not in headless
        assert rendered["fps"]==headless["fps"] and rendered["seed"]==headless["seed"]
        for a,b in zip(rendered["frames"],headless["frames"],strict=True):
            assert not b["warnings"]
            assert {k:v for k,v in a.items() if k!="warnings"}=={k:v for k,v in b.items() if k!="warnings"}
        run("--project",DEMO,"--headless",1,"--capture",1,status=1)
        final=rendered["frames"][-1]
        assert final["frame"]==199 and final["goal"]
        snapshot=json.loads((obs/"world.ecs.json").read_text())
        measured=batch({"world":snapshot,"ops":[
            {"op":"query","all":["RuntimeEntity"],"select":["RuntimeEntity","RuntimeHandle2D","Aabb2D","WorldAffine2D","Velocity2D","GroundContact"]}
        ]})["results"][0]
        assert measured["total"]==len(final["entities"])
        for i,(j,out) in enumerate(zip(final["entities"],measured["rows"],strict=True)):
            assert out["entity"]=={"slot":i,"generation":1}
            rows=out["components"]
            assert rows["RuntimeEntity"]["id"]==j["id"]
            assert rows["RuntimeHandle2D"]==out["entity"]
            assert list(rows["Aabb2D"][key] for key in ("x","y","w","h")) == j["aabb"]
            assert [rows["WorldAffine2D"]["tx"],rows["WorldAffine2D"]["ty"]]==j.get("pivot",j["aabb"][:2])
            if i==0:
                assert rows["RuntimeEntity"]["kind"]=="player"
                assert [rows["Velocity2D"]["x"],rows["Velocity2D"]["y"]]==j["velocity"]
                assert rows["GroundContact"]["grounded"]==j["grounded"]
            else:
                assert rows["RuntimeEntity"]["kind"]==("actor" if "pivot" in j else "platform")
                assert not {"Velocity2D","GroundContact"} & rows.keys()
        source=root/"platformer"
        run("--new",source,"--template","platformer")
        script=ROOT/"tests/fixtures/platformer-input.json"
        def gameplay(where, frame=None):
            out=root/where
            sample=("--ecs-frame",frame) if frame is not None else ()
            run("--project",source,"--input",script,"--frames",120,"--headless",1,"--ecs",1,"--out",out,*sample)
            return out
        history=gameplay("platformer-final")
        replay=json.loads((history/"telemetry.json").read_text())["frames"]
        jump=next(tick["frame"] for tick in replay if any(e["type"]=="jump" for e in tick["events"]))
        at_jump=gameplay("platformer-jump",jump)
        assert (history/"telemetry.json").read_bytes()==(at_jump/"telemetry.json").read_bytes()
        def row_from(out,component):
            snap=json.loads((out/"world.ecs.json").read_text())
            state=batch({"world":snap,"ops":[{"op":"get","entity":{"slot":0,"generation":1},"type":component}]})
            return state["results"][0]["data"]
        expected=replay[jump]["entities"][0]
        velocity=row_from(at_jump,"Velocity2D")
        assert [velocity["x"],velocity["y"]]==expected["velocity"] and velocity["y"]<0
        assert not row_from(at_jump,"GroundContact")["grounded"]
        control=row_from(at_jump,"PlayerController2D")
        assert control["previous_input_mask"] & 16 and control["jump_buffer"]==0
        assert row_from(at_jump,"EcsCapture")["frame"]==jump
        assert row_from(history,"EcsCapture")["frame"]==119
        for runout in (at_jump,history):
            cap=row_from(runout,"EcsCapture")
            assert cap["runtime_slot"]==0 and cap["runtime_generation"]==1
        # A moving platform's chosen-tick position and real handle survive inspection.
        first=gameplay("platformer-start",0)
        for out,tick in ((first,0),(at_jump,jump),(history,119)):
            snap=json.loads((out/"world.ecs.json").read_text())
            q=batch({"world":snap,"ops":[{"op":"query","all":["RuntimeHandle2D"],
                "select":["RuntimeEntity","RuntimeHandle2D","Aabb2D"]}]})["results"][0]
            assert len(q["rows"])==len(replay[tick]["entities"])
            platform=next(x["components"] for x in q["rows"] if x["components"]["RuntimeEntity"]["kind"]=="platform")
            native=next(x for x in replay[tick]["entities"] if x["id"]=="lift")
            assert [platform["Aabb2D"][key] for key in ("x","y","w","h")]==native["aabb"]
            assert platform["RuntimeHandle2D"]=={"slot":len(q["rows"])-1,"generation":1}
        assert replay[0]["entities"][-1]["aabb"]!=replay[jump]["entities"][-1]["aabb"]
        run("--project",source,"--frames",120,"--headless",1,"--ecs-frame",3,status=1)
        run("--project",source,"--frames",120,"--headless",1,"--ecs",1,"--ecs-frame",120,status=1)
        # Put a stationary player on a deterministic moving platform, with no
        # art changes. The support handle must carry the real body every tick.
        proj=source/"project.json"
        fixture=json.loads(proj.read_text())
        fixture["player"]["at"]=[150,120]
        fixture["platforms"][0].update({"travel":[20,0],"period":40})
        proj.write_text(json.dumps(fixture))
        carry=root/"carry"
        run("--project",source,"--frames",16,"--headless",1,"--ecs",1,"--out",carry)
        carries=json.loads((carry/"telemetry.json").read_text())["frames"]
        for tick,frame in enumerate(carries):
            player,platform=frame["entities"]
            assert platform["id"]=="lift" and platform["aabb"][0]==140+tick
            assert player["grounded"] and player["pivot"]==[150+tick,120]
        assert row_from(carry,"EcsCapture")["support_index"]==0
        scene={"version":1,"nodes":[{"id":"child","parent":"root","local":{"position":[2,3]}},{"id":"root"}]}
        root_id={"slot":1,"generation":1}
        child={"slot":0,"generation":1}
        def get(entity=child):
            return {"op":"get","entity":entity,"type":"WorldAffine2D"}
        def set_(entity,type_,data):
            return {"op":"set","entity":entity,"type":type_,"data":data}
        resolve={"op":"resolve_transforms_2d"}
        updated=set_(root_id,"Transform2D",{"x":10,"y":20,"rotation_degrees":90,"sx":2,"sy":-1})
        linked=batch({"scene":scene,"ops":[get(),updated,resolve,get()]})
        before,_,count,after=linked["results"]
        assert count["resolved"]==2
        assert (before["data"]["tx"],before["data"]["ty"])==(2,3)
        for k,n in (("tx",13),("ty",24),("b",2),("c",1),("a",0),("d",0)):
            assert math.isclose(after["data"][k],n,rel_tol=0,abs_tol=1e-12),(k,n,after)
        removed=batch({"world":linked["world"],"ops":[{"op":"remove","entity":child,"type":"Transform2D"},resolve,get()]})
        assert removed["results"][-1]["data"] is None and removed["results"][1]["resolved"]==1
        detached=batch({"scene":scene,"ops":[updated,{"op":"remove","entity":child,"type":"Parent"},resolve,get()]})
        assert (detached["results"][-1]["data"]["tx"],detached["results"][-1]["data"]["ty"])==(2,3)
        expect_failure([set_(root_id,"Parent",child),resolve],"MR_ECS_TRANSFORM_INVALID",1,scene=scene)
        expect_failure([{"op":"destroy","entity":root_id},{"op":"spawn","as":"new"},resolve],
                       "MR_ECS_TRANSFORM_INVALID",2,scene=scene)
        expect_failure([{"op":"remove","entity":root_id,"type":"Transform2D"},resolve],
                       "MR_ECS_TRANSFORM_INVALID",1,scene=scene)
        expect_failure([set_(root_id,"Transform2D",{"x":1000000001,"y":0,"rotation_degrees":0,"sx":1,"sy":1}),resolve],
                       "MR_ECS_TRANSFORM_INVALID",1,scene=scene)
        chain={"version":1,"nodes":[{"id":str(i),**({"parent":str(i+1)} if i<1700 else {}),"local":{"position":[1,0]}} for i in range(1701)]}
        assert batch({"scene":chain,"ops":[resolve,get()]})["results"][-1]["data"]["tx"]==1701
        expect_failure([resolve]*42,"MR_ECS_LIMIT",41,scene=chain)
    print("ECS runtime: native and headless gameplay tick equality, identical snapshots, actual snapshot query, nested solve, stale/cyclic/invalid hierarchy and work bound.")

if __name__=="__main__":
    main()
