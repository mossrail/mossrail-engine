"""Regression oracles for the native authoring and playable production workflow."""
import copy
import json
from pathlib import Path
import shutil
import subprocess
import struct
import sys
import tempfile
import wave

ENGINE = str(Path(sys.argv[1]).resolve())
ROOT = Path(__file__).resolve().parents[1]


def run(*argv, reject=None):
    process = subprocess.run([ENGINE, *(str(a) for a in argv)], capture_output=True, text=True)
    if reject:
        assert process.returncode and reject in process.stderr, process
        return
    assert process.returncode == 0, process.stderr
    return json.loads(process.stdout)


def write(file, data):
    file.write_text(json.dumps(data, ensure_ascii=False, indent=2))


def lines(file):
    return [json.loads(row) for row in file.read_text().splitlines()]


def session(game, frame_dir, requests):
    frame_dir.mkdir(exist_ok=True)
    result = subprocess.run([ENGINE,"game","session","--in",str(game),"--out",str(frame_dir)],
                            input="".join(json.dumps(item)+"\n" for item in requests),
                            capture_output=True,text=True,check=True)
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    assert len(rows) == len(requests) and all(row["ok"] for row in rows), rows
    return [row["state"] for row in rows]


def stage(src, tmp):
    reports = {}
    for site in ("kiln","mill"):
        reports[site] = run("scene","render","--in",src/f"{site}.scene.json","--tick",23,
                            "--out",tmp/site,"--json")
        qa = reports[site]["composition"]
        assert qa["blocked_samples"] == 0 and qa["visible_samples"] > 100, qa["defects"]
        assert qa["contrast_checked_samples"] > 70 and qa["low_contrast_samples"] == 0, qa["defects"]
        assert all(zone["passed"] for zone in qa["density"])
    kiln, mill = tmp/"kiln", tmp/"mill"
    trace=lines(kiln/"trace.jsonl")
    lit = trace[-1]["composition"]["lights"][0]
    assert trace[7]["dialogue_ui"]["paused"] and trace[7]["dialogue_ui"]["visible_graphemes"]==trace[10]["dialogue_ui"]["visible_graphemes"]
    assert trace[11]["dialogue_ui"]["paused"] is False
    assert trace[16]["dialogue_ui"]["skipped"] and trace[16]["dialogue_ui"]["visible_graphemes"]>25
    assert lit["changed_pixels"] > 1000 and lit["blocked_pixels"] > 100
    for folder in (kiln,mill):
        png = (folder/"qa-stage-unlit.png").read_bytes()
        assert int.from_bytes(png[16:20],"big") == 320
        assert int.from_bytes(png[20:24],"big") == 180
    assert (kiln/"qa-stage-silhouette.png").read_bytes() != (mill/"qa-stage-silhouette.png").read_bytes()
    assert (kiln/"qa-stage-lit.png").read_bytes() != (kiln/"qa-stage-unlit.png").read_bytes()
    assert (mill/"qa-stage-lit.png").read_bytes() == (mill/"qa-stage-unlit.png").read_bytes()
    disabled = json.loads((src/"kiln.scene.json").read_text())
    disabled["composition"]["lighting"] = False
    disabled["audio"]["reduced"] = True
    write(src/"disabled.json",disabled)
    audio = run("scene","render","--in",src/"disabled.json","--tick",23,"--out",tmp/"without","--json")["audio"]
    assert (tmp/"without"/"qa-stage-lit.png").read_bytes() == (kiln/"qa-stage-unlit.png").read_bytes()
    assert audio["stems"]["ambience"]["peak_before_clamp"] < reports["kiln"]["audio"]["stems"]["ambience"]["peak_before_clamp"]*.25
    with wave.open(str(kiln/"ambience.wav")) as wav:
        assert wav.getnframes() == 24*800 and wav.getframerate() == 48000
    loop=copy.deepcopy(disabled)
    loop["ticks"]=122
    loop["effects"]=[]
    loop["audio"]["reduced"]=False
    write(src/"loop.json",loop)
    run("scene","render","--in",src/"loop.json","--tick",121,"--out",tmp/"loop","--json")
    with wave.open(str(tmp/"loop"/"ambience.wav")) as wav:
        pcm=struct.unpack("<"+"h"*wav.getnframes(),wav.readframes(wav.getnframes()))
    seam=48000-480
    assert pcm[seam-200:seam]==pcm[seam*2-200:seam*2]
    assert abs(pcm[seam]-pcm[seam-1])<64
    assert abs(pcm[seam*2]-pcm[seam*2-1])<64
    invalid=copy.deepcopy(disabled)
    variant=json.loads((src/"pear.json").read_text())
    variant["id"]="pear-repaint"
    variant["palette"][3]="#356c29"
    write(src/"pear-repaint.json",variant)
    invalid["composition"]["families"]["bankside"][1]="pear-repaint.json"
    write(src/"repaint.json",invalid)
    run("scene","render","--in",src/"repaint.json","--out",tmp/"repaint","--json",reject="structural silhouette")


def playable_stage(tmp):
    scene=ROOT/"demos/studio/posto-luz.scene.json"
    out=tmp/"playable-light"
    report=run("scene","render","--in",scene,"--tick",20,"--out",out,"--json")
    trace=lines(out/"trace.jsonl")
    assert report["kind"]=="gameplay" and trace[0]["camera"]==trace[0]["gameplay"]["camera"]
    assert trace[0]["gameplay"]["entities"][0]["pivot"]!=trace[-1]["gameplay"]["entities"][0]["pivot"]
    changed=trace[-1]["composition"]["lights"][0]["changed_pixels"]
    assert 0<changed<512, changed
    assert (out/"qa-stage-lit.png").read_bytes()!=(out/"qa-stage-unlit.png").read_bytes()


def interface(src,tmp):
    ui=src/"courier.interface.json"
    for w,h in [(320,180),(240,320),(768,1024),(1024,768)]:
        view=run("ui","inspect","--in",ui,"--view","menu","--size",f"[{w},{h}]","--input","next","--json")
        assert view["safe"] and view["tokens"]["focus"]=="start"
        assert next(n for n in view["nodes"] if n["id"]=="start")["state"]=="focus"
        x,y,*_=next(n for n in view["nodes"] if n["id"]=="continue")["rect"]
        hit=run("ui","inspect","--in",ui,"--view","menu","--size",f"[{w},{h}]","--input","touch","--at",f"[{x+3},{y+3}]","--json")
        assert hit["tokens"]["confirmed"]=="continue"
        detail=run("ui","inspect","--in",ui,"--view","dialogue","--size",f"[{w},{h}]","--tokens",
                   json.dumps({"speaker":"João da Oficina Grande da Outra Margem","story":"Ac\u0327a\u0303o.","visible":3,"clock":8}),"--json")
        assert detail["safe"]
        assert next(n for n in detail["nodes"] if n["id"]=="line")["resolved"]=="Açã"
        assert not next(n for n in detail["nodes"] if n["id"]=="speaker")["text_clipped"]
        assert next(n for n in detail["nodes"] if n["id"]=="portrait")["image"]=="alt"
    brand=run("ui","brand","--in",src/"brand.json","--out",tmp/"brand","--json")
    assert brand["mark_24"][1]==24
    assert (tmp/"brand"/"logo-4x.png").is_file() and (tmp/"brand"/"cover.png").is_file()


def gates(src,tmp):
    c=run("review","character","--in",src/"lino.review.json","--out",tmp/"character","--json")
    assert c["status"]=="passed" and c["contacts"][0]["max_slip"]==0
    assert (tmp/"character"/"pose-0.png").read_bytes() != (tmp/"character"/"pose-5.png").read_bytes()
    walk=run("review","character","--in",src/"lino-walk.review.json","--out",tmp/"walk","--json")
    assert len(walk["contacts"])==2 and all(item["max_slip"]==0 for item in walk["contacts"])
    def character_mask(name):
        art=json.loads((src/(name+"-front.json")).read_text())
        return [[c!="." for c in row] for row in art["cels"]["ink"]]
    lino,aldea=character_mask("lino"),character_mask("aldea")
    delta=sum(a!=b for row_a,row_b in zip(lino,aldea) for a,b in zip(row_a,row_b))
    assert delta>=55
    modified=json.loads((src/"lino.review.json").read_text())
    modified["travel"]=[12,0]
    write(src/"slide.json",modified)
    run("review","character","--in",src/"slide.json","--out",tmp/"slide","--json",reject="review gate failed")
    assert json.loads((tmp/"slide"/"review.json").read_text())["defects"][-1]["frame"]==12
    c=run("review","choices","--in",src/"direction.review.json","--out",tmp/"blind","--json")
    assert c["status"]=="passed" and len(c["pairs"])==3
    shutil.copyfile(ROOT/"agents"/"ARTE.md",src/"art.md")
    shutil.copyfile(ROOT/"agents"/"QA.md",src/"qa.md")
    write(src/"pipeline.json",{"version":1,"id":"workshop","brief":"art.md",
          "roles":{"art":"art.md","qa":"qa.md"},"require_choices":True,"steps":[
              {"id":"alternatives","kind":"choices","role":"art","file":"direction.review.json"},
              {"id":"stage","kind":"rig_scene","role":"qa","file":"kiln.scene.json","tick":5,"needs":["alternatives"]},
              {"id":"menu","kind":"ui","role":"qa","file":"courier.interface.json","view":"menu","needs":["alternatives"]},
          ]})
    args=("atelier","run","--in",src/"pipeline.json")
    first=run(*args,"--out",tmp/"one","--json")
    second=run(*args,"--out",tmp/"two","--cache",tmp/"one","--json")
    assert {s["status"] for s in second["steps"]}=={"verified_cache_hit"}
    assert first["steps"][1]["files"]==second["steps"][1]["files"]
    log=first["steps"][1]["inputs"]
    assert "bank-loop.wav" in log and "trade.json" in log
    altered=json.loads((src/"trade.json").read_text())
    altered["freq_end"]=1000
    write(src/"trade.json",altered)
    third=run(*args,"--out",tmp/"three","--cache",tmp/"one","--json")
    assert {s["id"]:s["status"] for s in third["steps"]}=={
        "alternatives":"verified_cache_hit","stage":"verified_execution","menu":"verified_cache_hit"}
    assert (tmp/"three"/"menu"/"tablet-landscape.png").is_file()


def campaign(tmp):
    source=ROOT/"games/lume/campaign.json"
    for name in ("minicampaign","failing"):
        run("game","scaffold","--in",source,"--out",tmp/name,"--id",name)
    doc=tmp/"failing"/"campaign.json"
    data=json.loads(doc.read_text())
    data["rules"]["attempt_limit"]=1
    write(doc,data)
    frames=tmp/"live"
    start=[{"action":"start"},{"action":"start"},{"action":"up"},{"action":"up"}]
    failed=session(doc,frames,start+[{"action":"checkpoint"}])
    assert failed[3]["mode"]=="failed" and failed[4]["event"]=="checkpoint_restored"
    assert failed[4]["save"]["version"]==2
    assert session(doc,frames,[{"restore":failed[4]["save"],"portrait":True}])[-1]==failed[4]
    doc=tmp/"minicampaign"/"campaign.json"
    solver=subprocess.run([sys.executable,str(ROOT/"games/lume/tools/replay.py"),ENGINE,str(tmp/"solved")],
                          check=True,capture_output=True,text=True)
    assert "both endings" in solver.stdout
    trace=json.loads((tmp/"solved"/"actions.json").read_text())
    replay=json.loads((tmp/"solved"/"replay.json").read_text())["timeline"]
    end=next(entry["index"] for entry in trace if entry["event"]=="chapter")
    complete=session(doc,frames,[{"action":item["action"],"animate":False} for item in replay[:end+1]]+
                     [{"action":"choice_1"},{"action":"new_plus"}])
    assert complete[-3]["mode"]=="ending" and complete[-2]["mode"]=="credits"
    assert complete[-1]["cycle"]==1 and complete[-1]["memories"]==3
    assert session(doc,frames,[{"restore":complete[-1]["save"]}])[-1]==complete[-1]
    write(tmp/"walking.json",{"version":1,"setup":["start","start"],
                              "timeline":[{"action":"up","ticks":8},{"action":"right","ticks":8}]})
    run("game","capture","--in",doc,"--replay",tmp/"walking.json","--out",tmp/"gameplay")
    shot={"id":"walk","source":"gameplay","in":0,"out":16,
          "hook":"O movimento altera a posição no mapa","wide":[0,0,320,180],"vertical":[56,25,216,126],"vertical_fit":True}
    edl={"version":1,"title":"Primeira luz","story":"Ação capturada na engine","require_gameplay":True,"shots":[shot]}
    write(tmp/"trailer.json",edl)
    output=run("trailer","render","--in",tmp/"trailer.json","--out",tmp/"trailer","--json")
    assert output["verified_gameplay_shots"]==1
    write(tmp/"static.json",{"version":1,"timeline":[{"ticks":16}]})
    run("game","capture","--in",doc,"--replay",tmp/"static.json","--out",tmp/"static")
    shot["source"]="static"
    write(tmp/"trailer.json",edl)
    run("trailer","render","--in",tmp/"trailer.json","--out",tmp/"rejected","--json",reject="verified gameplay action")


with tempfile.TemporaryDirectory(prefix="pixel-workshop-") as scratch:
    tmp=Path(scratch)
    src=tmp/"source"
    shutil.copytree(ROOT/"fixtures"/"workshop",src)
    stage(src,tmp)
    playable_stage(tmp)
    interface(src,tmp)
    gates(src,tmp)
    campaign(tmp)

print("Workshop: two readable sites, occlusion, loop and reduced mix, UI rotation, planted contact, blind gates, dependent cache and playable trailer.")
