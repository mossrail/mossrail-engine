"""Native workshop geometry, authoring and motion regression tests."""
from pathlib import Path
import copy
import json
import shutil
import subprocess
import sys
import wave
import base64
import urllib.request
import urllib.error
from PIL import Image
from tempfile import TemporaryDirectory

ENGINE=Path(sys.argv[1]).resolve()
SRC=Path(__file__).resolve().parents[1]/"fixtures"/"oficina"

def call(*args, status=0, stdin=None):
    result=subprocess.run([str(ENGINE), *map(str,args)],capture_output=True,text=True,input=stdin)
    assert result.returncode==status,(args,result.stdout,result.stderr)
    return result.stdout

def put(file,d):
    file.write_text(json.dumps(d))

def get(file): return json.loads(file.read_text())

def rows(file): return [json.loads(x) for x in file.read_text().splitlines()]

def replay(root,world,script,out,status=0):
    return json.loads(call("workshop","replay","--in",root/world,"--input",root/script,"--out",root/out,status=status))

with TemporaryDirectory() as name:
    root=Path(name)
    shutil.copytree(SRC,root,dirs_exist_ok=True)
    assert replay(root,"bridge.json","bridge.replay.json","bridge-proof")["ticks"]==208
    bridge=rows(root/"bridge-proof"/"trace.jsonl")
    assert all(not b["hit"] for b in bridge)
    assert [b["link"] for b in bridge if b["link"]]==["up-west","down-east","up-east","down-west"]
    assert bridge[21]["anchors"]["face"]!=bridge[22]["anchors"]["face"]
    assert bridge[0]["pose"]=="e-0" and bridge[5]["pose"]=="e-1" and bridge[104]["pose"]=="w-0"
    assert (root/"bridge-proof"/bridge[0]["geometry"]).is_file()
    assert replay(root,"shelter.json","shelter.replay.json","shelter-proof")["ok"]
    srows=rows(root/"shelter-proof"/"trace.jsonl")
    assert srows[36]["occlusion_candidates"]==["roof"] and not srows[36]["hit"]
    full=get(root/"shelter.json")
    narrow=copy.deepcopy(full)
    # Reduce opening to six pixels against the actual seven-pixel footprint.
    next(s for s in narrow["volumes"] if s["id"]=="front-left")["rect"]=[48,49,25,5]
    next(s for s in narrow["volumes"] if s["id"]=="front-right")["rect"]=[79,49,37,5]
    put(root/"narrow.json",narrow)
    fail=replay(root,"narrow.json","shelter.replay.json","narrow-proof",2)
    assert fail["defects"] and any(r["hit"]=="front-right" for r in rows(root/"narrow-proof"/"trace.jsonl"))
    wrong=copy.deepcopy(full)
    next(s for s in wrong["volumes"] if s["id"]=="roof")["kind"]="solid"
    put(root/"blocked.json",wrong)
    assert not replay(root,"blocked.json","shelter.replay.json","blocked-proof",2)["ok"]
    shifted=get(root/"bridge.json")
    next(s for s in shifted["volumes"] if s["id"]=="deck")["rect"][1]=51
    put(root/"shifted.json",shifted)
    assert not replay(root,"shifted.json","bridge.replay.json","shifted-proof",2)["ok"]

    # Session and replay exercise exactly the same native step function.
    out=call("workshop","session","--in",root/"bridge.json","--out",root/"session",
            stdin='{"move":"e","capture":true}\n'*24)
    assert json.loads(out.splitlines()[0])["ready"]
    for i,line in enumerate(out.splitlines()[1:]):
        actual=json.loads(line); actual.pop("frame")
        expected={k:v for k,v in bridge[i].items() if k not in ("frame","geometry")}
        assert actual==expected
    call("workshop","poses","--in",root/"bridge.json","--out",root/"poses")
    assert len(get(root/"poses"/"poses.json"))==24

    # Edit the actual asset used by the bridge, and prove unchanged traversal.
    source=root/"shore.json"
    rev=json.loads(call("asset","inspect","--in",source,"--json"))["revision"]
    op={"op":"replace","frame":"bank","layer":"ink","region":[0,0,18,20],"match":"2","color":"1",
        "protect":[[0,2,18,18]]}
    patch={"version":1,"base_revision":rev,"operations":[op]}
    put(root/"patch.json",patch)
    call("asset","patch","--in",source,"--patch",root/"patch.json","--out",root/"shore-repainted.json","--json")
    a=get(source)["cels"]["bank"]
    new=get(root/"shore-repainted.json")
    b=new["cels"][new["frames"][0]["cels"]["ink"]]
    assert a[:2]!=b[:2] and a[2:]==b[2:]
    palette_id="0123"
    for name,kwargs in [
        ("curve",dict(**{"from":[0,0],"control":[8,19],"to":[17,0]})),
        ("dither",dict(alternate="0",density=8)),
        ("edge",dict(match="2",alternate="3")),
    ]:
        p={"version":1,"base_revision":rev,"operations":[dict(op=name,frame="bank",layer="ink",region=[0,0,18,20],color=palette_id[1],**kwargs)]}
        put(root/"other.json",p)
        call("asset","patch","--in",source,"--patch",root/"other.json","--out",root/(name+".json"),"--json")
    variant=get(root/"bridge.json")
    variant["decals"][0]["asset"]="shore-repainted.json"
    put(root/"bridge-edited.json",variant)
    c=json.loads(call("workshop","compare","--before",root/"bridge.json","--in",root/"bridge-edited.json",
                      "--input",root/"bridge.replay.json","--out",root/"compare"))
    assert c["changed_render_pixels"]>0 and c["different_movement_ticks"]==0 and c["different_pose_ticks"]==0
    assert c["changed_region"][1]==62

    # Holding interact is one logical button press; releasing allows a second.
    hands=get(root/"shelter.json")
    hands["player"]["at"]=[88,27]
    put(root/"held-world.json",hands)
    put(root/"held.json",{"steps":[{"move":"interact","ticks":4},{"move":"idle","ticks":1},{"move":"interact","ticks":1}]})
    replay(root,"held-world.json","held.json","held")
    triggers=rows(root/"held"/"trace.jsonl")
    assert [x["tick"] for x in triggers if x["interaction"] and x["interaction"]["event"]]==[0,5]

    # Atlas tiles are placed in native coordinates without changing the floor.
    atlas=get(root/"bridge.json")
    atlas["tile_layers"]=[{"id":"tiny-atlas","atlas":"bridge-proof/before.png","tile":[8,8],"at":[3,72],
        "level":0,"tiles":{"g":[72,16],"a":[52,9]},"rows":["ga","a."]}]
    put(root/"atlas.json",atlas)
    results=json.loads(call("workshop","compare","--before",root/"bridge.json","--in",root/"atlas.json",
        "--input",root/"bridge.replay.json","--out",root/"atlas-proof"))
    assert results["variant_ok"] and results["changed_render_pixels"]>0 and results["different_movement_ticks"]==0
    atlas["tile_layers"][0]["rows"][0]="gx"
    put(root/"atlas-bad.json",atlas)
    err=subprocess.run([str(ENGINE),"workshop","inspect","--in",str(root/"atlas-bad.json")],capture_output=True,text=True)
    assert err.returncode==1 and json.loads(err.stderr)["path"]=="/tile_layers/rows/0/1"

    # Drive the existing native IK rig with the same real player positions.
    rigSrc=SRC.parent/"workshop"
    rigName="lino-walk.rig.json"
    shutil.copyfile(rigSrc/rigName,root/rigName)
    palette=[]
    for dep in get(root/rigName)["assets"].values():
        shutil.copyfile(rigSrc/dep,root/dep)
        for c in get(root/dep)["palette"]:
            if c not in palette: palette.append(c)
    rigworld=get(root/"bridge.json")
    rigworld["player"]["rig"]={"asset":rigName,"palette":palette,"origin":[0,-10],"clips":{"e":"walk"}}
    put(root/"rig-world.json",rigworld)
    result=replay(root,"rig-world.json","bridge.replay.json","rig-proof")
    rigRows=rows(root/"rig-proof"/"trace.jsonl")
    assert rigRows[0]["pose"]=="rig:walk" and rigRows[1]["rig"]["cursor"]==1
    assert all(rigRows[i]["at"]==bridge[i]["at"] and rigRows[i]["level"]==bridge[i]["level"] for i in range(len(bridge)))
    assert "near" in rigRows[0]["anchors"] and "near-knee" in rigRows[0]["rig"]["bones"]
    assert (root/"rig-proof"/rigRows[0]["frame"]).read_bytes()!=(root/"bridge-proof"/bridge[0]["frame"]).read_bytes()

    # Mix a cue and feed the new native capture to the real EDL verifier.
    put(root/"foot.json",{"wave":"triangle","freq_start":260,"freq_end":96,"decay":0.015,"gain":0.15})
    media={"capture_edl":True,"capture_every":6,"cues":{"step":"foot.json"},"steps":[{"move":"e","ticks":12}]}
    put(root/"media.json",media)
    replay(root,"bridge.json","media.json","capture")
    manifest=get(root/"capture"/"scene.json")
    assert manifest["timebase"]==[1,60] and len(manifest["frames"])==12
    with wave.open(str(root/"capture"/"sfx.wav")) as wav:
        assert wav.getframerate()==48000 and wav.getnframes()==9600 and any(wav.readframes(9600))
    shot={"id":"walk","source":"capture","in":0,"out":12,"hook":"Avatar se move na ponte",
          "wide":[0,0,320,180],"vertical":[80,0,160,180],"vertical_fit":True}
    edl={"version":1,"title":"Oficina","story":"Travessia real","require_gameplay":True,"shots":[shot]}
    put(root/"edl.json",edl)
    res=json.loads(call("trailer","render","--in",root/"edl.json","--out",root/"trailer","--json"))
    assert res["verified_gameplay_shots"]==1
    media["steps"][0]["move"]="idle"; put(root/"static.json",media)
    replay(root,"bridge.json","static.json","static")
    shot["source"]="static";put(root/"edl.json",edl)
    rejected=subprocess.run([str(ENGINE),"trailer","render","--in",str(root/"edl.json"),"--out",str(root/"reject"),"--json"],capture_output=True,text=True)
    assert rejected.returncode and "verified gameplay action" in rejected.stderr

    # A hard metric checks a declared plant; review status remains pending.
    r={"steps":[{"move":"idle","ticks":5}],"contacts":[{"id":"plant","anchor":"left_foot","from":0,"through":4,
       "target":[22,46],"max_error":0}]}
    put(root/"plant.json",r)
    report=replay(root,"bridge.json","plant.json","plant-proof")
    assert report["contacts"]==[dict(id="plant",anchor="left_foot",error_max=0,failed_ticks=0)]
    assert report["artistic_review"]=="pending"
    r["steps"][0]["move"]="e"; put(root/"slide.json",r)
    report=replay(root,"bridge.json","slide.json","slide-proof",2)
    assert report["contacts"][0]["failed_ticks"]==5

    # Small geometry-only oracles, not art examples.
    model={"version":1,"size":[32,32],"pixels_per_unit":4,"light":[0,1,1],
      "materials":{"mud":["#333344","#886644","#CCA874"],"blue":["#002244","#004488","#288EDA"]},
      "boxes":[{"min":[-2,-1,-1],"max":[2,1,1],"material":"mud"},
               {"min":[-1,-0.5,-2],"max":[1,0.5,-1.25],"material":"blue"}],
      "meshes":[{"vertices":[[-1,-0.5,0],[0,-0.5,0],[0,0,0]],"triangles":[[0,1,2]],"material":"blue"}],
      "anchors":{"rear":[0,0,-2.1]},
      "views":[{"id":"front","yaw":0,"pitch":0},{"id":"side","yaw":90,"pitch":0},{"id":"back","yaw":180,"pitch":0}]}
    put(root/"model.json",model)
    result=json.loads(call("workshop","maquette","--in",root/"model.json","--out",root/"maquette"))
    assert result["pixels_per_unit"]==4 and result["triangles"]==25
    report={x["id"]:x for x in result["views"]}
    assert report["front"]["bounds"]==[8,12,16,8] and report["front"]["anchors"]["rear"]["occluded"]
    assert report["back"]["bounds"]==[8,12,16,8] and not report["back"]["anchors"]["rear"]["occluded"]
    assert report["side"]["bounds"][2] < report["front"]["bounds"][2]
    model["meshes"][0]["triangles"]=[[0,1,1]]
    put(root/"bad-model.json",model)
    call("workshop","maquette","--in",root/"bad-model.json","--out",root/"invalid-maquette",status=1)
    assert not (root/"invalid-maquette").exists()


    # A polygon uses the very same sampled silhouette for collision and paint.
    shaped=get(root/"bridge.json")
    shaped["volumes"].append({"id":"wedge","level":0,"kind":"solid","polygon":[[29,36],[48,36],[48,57]],"color":"#9E745A"})
    put(root/"polygon.json",shaped)
    rectangular=copy.deepcopy(shaped)
    rectangular["volumes"][-1].pop("polygon")
    rectangular["volumes"][-1]["rect"]=[29,36,19,21]
    put(root/"box.json",rectangular)
    put(root/"polygon.replay.json",{"steps":[{"move":"e","ticks":15}],"capture_every":6})
    replay(root,"polygon.json","polygon.replay.json","poly")
    replay(root,"box.json","polygon.replay.json","rect")
    diag=rows(root/"poly"/"trace.jsonl")
    side=rows(root/"rect"/"trace.jsonl")
    assert diag[-1]["at"][0]>side[-1]["at"][0] and side[-1]["hit"]=="wedge"
    broken=shaped
    broken["volumes"][-1]["polygon"]=[[29,36],[48,57],[29,57],[48,36]]
    put(root/"broken-poly.json",broken)
    call("workshop","inspect","--in",root/"broken-poly.json",status=1)
    hollow=get(root/"bridge.json")
    hollow["player"]["at"]=[24,46]
    hollow["volumes"].append({"id":"hollow","level":0,"kind":"solid","polygon":[[10,34],[39,34],[39,58],[10,58]],
                              "holes":[[[18,40],[31,40],[31,52],[18,52]]],"color":"#9E745A"})
    put(root/"hollow.json",hollow)
    replay(root,"hollow.json","polygon.replay.json","hole")
    assert rows(root/"hole"/"trace.jsonl")[-1]["hit"]=="hollow"


    # Planner produces an executable input script with exact movement parity.
    put(root/"target.json",{"target":[130,46],"level":0,"diagonal":False})
    nav=json.loads(call("workshop","path","--in",root/"bridge.json","--input",root/"target.json","--out",root/"nav"))
    assert nav["ok"] and nav["exportable"] and nav["ticks"]==106
    navtest=replay(root,"bridge.json","nav/replay.json","nav-proof")
    assert navtest["ok"] and any(n["level"]==1 for n in get(root/"nav"/"route.json"))
    put(root/"water-target.json",{"target":[80,46],"level":0})
    denied=json.loads(call("workshop","path","--in",root/"bridge.json","--input",root/"water-target.json","--out",root/"nav-water",status=2))
    assert denied["blocker"]=="river" and not (root/"nav-water"/"replay.json").exists()

    # Stage consumes the same world and replay; one real event drives three departments.
    workshop=SRC.parent/"workshop"
    shutil.copytree(workshop,root/"stagefiles")
    native=get(root/"shelter.replay.json")
    native["steps"]=native["steps"][:3]
    native.pop("assert")
    put(root/"stage-replay.json",native)
    material_world=get(root/"shelter.json")
    next(s for s in material_world["volumes"] if s["id"]=="grass")["step"]="grass_step"
    put(root/"staged-shelter.json",material_world)
    stage={"version":1,"ticks":68,"scale":1,"capture":4,"palette":get(workshop/"lino-walk-body.json")["palette"],
           "workshop":{"world":"staged-shelter.json","input":"stage-replay.json","palette_mode":"nearest",
             "dialogue_events":{"lantern_checked":{"speaker":"Nilo","text":"Luz na mão.","ticks":4,"reveal":2}}},
           "dialogue_ui":{"interface":"stagefiles/courier.interface.json","view":"dialogue"},
           "audio":{"cues":{"lamp":[{"bus":"sfx","sfx":"foot.json","gain":1}]}},
           "event_cues":{"lantern_checked":"lamp"},
           "actors":[{"id":"witness","rig":"stagefiles/lino-walk.rig.json","clip":"walk","at":[30,30],
               "event_inputs":{"lantern_checked":{"witnessed":True}},
               "behavior":{"initial":"before","blackboard":{"witnessed":False},"states":{
                   "before":{"transitions":[{"id":"act","to":"after","if":[{"var":"witnessed","value":True}]}]},
                   "after":{"clip":"walk"}}}}]}
    put(root/"integrated.scene.json",stage)
    capture=json.loads(call("scene","render","--in",root/"integrated.scene.json","--out",root/"integrated",
                    "--tick",67,"--json"))
    assert capture["kind"]=="gameplay" and capture["dependencies"][1]["kind"]=="workshop_world"
    report=rows(root/"integrated"/"trace.jsonl")
    for i in range(63):
        assert [report[i]["gameplay"][key] for key in ("at","body","hit","pose","level","interaction")]==[
                srows[i][key] for key in ("at","body","hit","pose","level","interaction")]
    assert report[62]["camera"]==[-80,-42]
    assert report[0]["events"][0]["key"]=="grass_step"
    assert report[62]["actors"]["witness"]["trace"]["decision"]=="act" and "dialogue_ui" not in report[61]
    assert report[62]["dialogue_ui"]["binding"]=="lantern_checked" and "dialogue_ui" not in report[66]
    assert report[62]["dialogue_ui"]["visible_graphemes"]==1 and report[64]["dialogue_ui"]["visible_graphemes"]==2
    assert report[62]["events"][0]["sample"]==62*800
    with wave.open(str(root/"integrated"/"sfx.wav")) as wav:
        pcm=wav.readframes(wav.getnframes())
        assert not any(pcm[:62*1600]) and any(pcm[62*1600:])
    stage["workshop"]["camera"]="authored";stage["camera"]=[{"tick":0,"at":[3,7]}]
    put(root/"authored.scene.json",stage)
    call("scene","render","--in",root/"authored.scene.json","--out",root/"authored","--tick",1,"--json")
    assert rows(root/"authored"/"trace.jsonl")[1]["camera"]==[3,7]
    stage["workshop"]["palette_mode"]="exact"
    put(root/"mismatch.scene.json",stage)
    failure=subprocess.run([str(ENGINE),"scene","render","--in",str(root/"mismatch.scene.json"),"--out",str(root/"mismatch"),"--tick","0","--json"],capture_output=True,text=True)
    assert failure.returncode and "absent from the stage palette" in failure.stderr and not (root/"mismatch").exists()

    # Earlier choice is ignored while text is being revealed; real choice emits a single typed signal.
    branch=copy.deepcopy(stage)
    branch.pop("camera")
    branch["ticks"]=70
    branch["workshop"].update(camera="follow",palette_mode="nearest",input="choices-replay.json")
    first=branch["workshop"]["dialogue_events"]["lantern_checked"]
    first.update(ticks=8,choices=[{"label":"Sim","signal":"yes","next":"accepted"},{"label":"Não","signal":"no"}])
    branch["workshop"]["dialogue_events"]["accepted"]={"text":"Muito bem.","ticks":5}
    custom=get(root/"stagefiles"/"courier.interface.json")
    custom["views"]["dialogue"].append({"id":"choice1","kind":"text","bind":"choice1","when":"choice1_visible","color":"lead","x":"center","y":"end","at":[20,-47],"size":[100,8],"lines":1})
    put(root/"stagefiles"/"branch.interface.json",custom)
    branch["dialogue_ui"]["interface"]="stagefiles/branch.interface.json"
    inputs=copy.deepcopy(native)
    inputs["steps"]+=[{"move":"choice_1","ticks":1},{"move":"dialogue_next","ticks":1},
                      {"move":"choice_1","ticks":2},{"move":"dialogue_skip","ticks":1}]
    put(root/"choices-replay.json",inputs)
    put(root/"branch.scene.json",branch)
    call("scene","render","--in",root/"branch.scene.json","--out",root/"branch","--tick",69,"--json")
    turns=rows(root/"branch"/"trace.jsonl")
    assert turns[63]["dialogue_ui"]["choices"]==[] and not turns[63]["events"]
    assert turns[64]["dialogue_ui"]["choices"]==["Sim","Não"]
    assert turns[65]["dialogue_ui"]["binding"]=="accepted" and turns[65]["events"][0]["key"]=="yes"
    assert not turns[66]["events"] and "dialogue_ui" not in turns[67]

    # A real client supplies commands, then the authored renderer reproduces the same run.
    def packet(action,ticks,**options): return {"action":action,"ticks":ticks,"audio":True,**options}
    packets=[packet("invalid",1),packet("n",37),packet("e",25),packet("interact",1),
             packet("choice_1",1),packet("dialogue_next",1),packet("choice_1",2),packet("dialogue_skip",1)]
    stream="".join(json.dumps(p)+"\n" for p in packets)
    sessionOutput=call("scene","session","--in",root/"branch.scene.json","--out",root/"live-log",stdin=stream)
    ready,*answers=[json.loads(line) for line in sessionOutput.splitlines()]
    assert ready["protocol"]==1 and ready["audio_hz"]==48000
    assert not answers[0]["ok"] and answers[0]["next_tick"]==0
    answers=answers[1:]
    assert answers[-1]["next_tick"]==68
    states=rows(root/"live-log"/"trace.jsonl")
    assert states==turns[:68]
    branch["workshop"]["input"]="live-log/replay.json"
    put(root/"recorded.scene.json",branch)
    call("scene","render","--in",root/"recorded.scene.json","--out",root/"recorded","--tick",67,"--json")
    assert rows(root/"recorded"/"trace.jsonl")==states
    rg=[bytes([*row,255]) for row in ready["palette"]]
    last=base64.b64decode(answers[-1]["indexed_frame"])
    with Image.open(root/"recorded"/"screenshot.png") as picture:
        assert picture.convert("RGBA").tobytes()==b"".join(rg[i] for i in last)
    with wave.open(str(root/"recorded"/"audio.wav")) as wav:
        assert wav.readframes(wav.getnframes())==b"".join(base64.b64decode(a["pcm_s16le"]) for a in answers)

    # Save in an open choice dialogue and resume in a completely new native process.
    slots=root/"checkpoints"
    slots.mkdir()
    def live(name, packets, *extra):
        data="".join(json.dumps(p)+"\n" for p in packets)
        return [json.loads(line) for line in call("scene","session","--in",root/name,"--saves",slots,
                                                 *extra,stdin=data).splitlines()]
    start=packets[1:6]
    saved=live("branch.scene.json",start+[{"inspect":True},{"save":"slot-1"},
                                        {"action":"s","ticks":5},{"save":"slot-2"}])
    assert saved[0]["checkpoint_storage"] and saved[6]["next_tick"]==65
    assert not saved[6]["events"] and saved[6]["indexed_frame"]==saved[5]["indexed_frame"]
    assert saved[6]["state"]["dialogue_ui"]["choices"]==["Sim","Não"]
    assert saved[7]["saved"]=="slot-1" and saved[9]["saved"]=="slot-2"
    reopened=live("branch.scene.json",[{"load":"slot-1"}]+packets[6:]+[
        {"load":"slot-2"},{"load":"slot-3"},{"inspect":True}], "--out",root/"restored-log")
    assert reopened[1]["loaded"]=="slot-1" and reopened[1]["indexed_frame"]==saved[5]["indexed_frame"]
    assert reopened[1]["state"]==saved[5]["state"]
    assert reopened[2:4]==answers[5:], "restored choice, image or audio differs from uninterrupted session"
    assert reopened[4]["loaded"]=="slot-2" and not reopened[5]["ok"]
    assert reopened[6]["state"]==reopened[4]["state"]
    assert len(rows(root/"restored-log"/"trace.jsonl"))==70
    # An interrupted write is not simulated. Verify replacement, malformed files and incompatible assets.
    checkpoint=slots/"oficina-slot-1.json"
    original=checkpoint.read_bytes()
    verify=live("branch.scene.json",[{"save":"slot-1"},{"action":"e","ticks":3},{"save":"slot-1"},{"load":"slot-1"}])
    assert verify[-1]["next_tick"]==3 and len(list(slots.glob("*.json")))==2
    checkpoint.write_bytes(original)
    damaged=json.loads(original);damaged["runs"][0]["move"]="s";put(checkpoint,damaged)
    failure=live("branch.scene.json",[{"action":"e","ticks":2},{"load":"slot-1"},{"inspect":True}])
    assert not failure[2]["ok"] and "checksum" in failure[2]["error"]
    assert failure[3]["state"]==failure[1]["state"]
    checkpoint.write_bytes(original)
    asset=root/"stagefiles"/"branch.interface.json"
    snapshot=asset.read_bytes()
    asset.write_bytes(snapshot+b"\n")
    failure=live("branch.scene.json",[{"load":"slot-1"}])
    assert not failure[1]["ok"] and "revision" in failure[1]["error"]
    asset.write_bytes(snapshot)
    noPath=live("branch.scene.json",[{"save":"../forbidden"},{"load":"/etc/passwd"},{"inspect":True}])
    assert not noPath[1]["ok"] and not noPath[2]["ok"] and noPath[3]["next_tick"]==0

    cli=Path(__file__).resolve().parents[1]/"tools"/"oficina_player.py"
    server=subprocess.Popen([sys.executable,str(cli),"--engine",str(ENGINE),"--scene",str(root/"branch.scene.json"),"--saves",str(slots)],
                             stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
        url=server.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:")
        def request(path, data=None, headers=None):
            with urllib.request.urlopen(urllib.request.Request(url+path,data=data,headers=headers or {}),timeout=10) as res:
                return res.read()
        assert b"canvas" in request("")
        hello=json.loads(request("info"))
        assert hello["protocol"]==1
        data=b'{"action":"n","ticks":2,"audio":true}'
        for headers in ({},{"Origin":"https://example.com","X-Oficina-Session":hello["token"]}):
            try: request("input",data,headers);raise AssertionError("should reject")
            except urllib.error.HTTPError as e: assert e.code==403
        result=json.loads(request("input",data,{"X-Oficina-Session":hello["token"],"Content-Type":"application/json"}))
        assert result["next_tick"]==2 and result["state"]["gameplay"]["at"]==[76,62]
        headers={"X-Oficina-Session":hello["token"],"Content-Type":"application/json"}
        send=lambda obj:json.loads(request("input",json.dumps(obj).encode(),headers))
        assert send({"save":"auto"})["saved"]=="auto"
        assert send({"inspect":True})["next_tick"]==2
        send({"action":"n","ticks":6})
        checkpoint_reply=send({"load":"auto"})
        assert checkpoint_reply["next_tick"]==2 and checkpoint_reply["indexed_frame"]==result["indexed_frame"]
        assert send({"inspect":True})["state"]==result["state"]
    finally:
        server.send_signal(__import__("signal").SIGINT)
        server.communicate(timeout=10)
        assert server.returncode==0

    # Dimension-plane rotation: a W axis becomes the X axis in 4D.
    nd={"version":1,"dimensions":4,"size":[32,32],"scale":4,"axes":[0,1,2],
        "rotations":[{"plane":[0,3],"degrees":90}],"vertices":[[0,0,0,-2],[0,0,0,2],[0,1,0,0]],
        "edges":[{"from":0,"to":1,"color":"#F0D984"},{"from":1,"to":2,"color":"#64A8CA"}]}
    put(root/"nd.json",nd)
    ndout=json.loads(call("workshop","nd-view","--in",root/"nd.json","--out",root/"nd"))
    assert [v["screen"] for v in ndout["vertices"]]==[[24.0,16.0],[8.0,16.0],[16.0,12.0]]
    with Image.open(root/"nd"/"projection.png") as im:
        assert im.size==(32,32) and im.getpixel((20,16))==(240,217,132,255)
    nd["rotations"][0]["plane"]=[1,1]
    put(root/"bad-nd.json",nd)
    call("workshop","nd-view","--in",root/"bad-nd.json","--out",root/"bad-nd",status=1)

    # The tile animator selects the native crop at the requested tick.
    alt=get(root/"atlas.json")
    alt["tile_layers"][0]["tiles"]["g"]={"frames":[[72,16],[52,9]]}
    alt["tile_layers"][0]["period"]=2
    put(root/"anim-tiles.json",alt)
    put(root/"anim-steps.json",{"steps":[{"move":"idle","ticks":3}],"capture_every":1})
    replay(root,"anim-tiles.json","anim-steps.json","anim-tiles")
    assert (root/"anim-tiles/frames/0.png").read_bytes()==(root/"anim-tiles/frames/1.png").read_bytes()
    assert (root/"anim-tiles/frames/0.png").read_bytes()!=(root/"anim-tiles/frames/2.png").read_bytes()

print("Oficina: bridge/levels, roof vs physics, session parity, protected edit, A/B replay and contact checks, native EDL/audio and orthographic model projection, PNG atlas, polygon/holes, route replay, stage/behavior/UI/audio parity, branching dialogue, live frame/PCM, loopback client, 4D wire projection, tile animation and persistent scene checkpoints")

