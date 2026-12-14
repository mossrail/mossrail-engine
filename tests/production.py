"""Check authored replays, planted contacts, board rules, mixing and the EDL."""
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import wave

from PIL import Image

DEMO = Path(__file__).resolve().parent.parent / "demos" / "studio"


def read(path):
    return json.loads(path.read_text())


def trace(path):
    return [json.loads(line) for line in (path / "trace.jsonl").read_text().splitlines()]


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False))


def run(binary, out, with_mp4=False):
    root = out / "studio"
    shutil.copytree(DEMO, root)

    def cmd(*args, error=None):
        p = subprocess.run([binary, *map(str,args), "--json"], capture_output=True, text=True, timeout=210)
        assert p.returncode == (0 if error is None else 1), (p.args, p.stdout, p.stderr)
        if error is not None:
            packet = json.loads(p.stderr)
            assert error in packet["diagnostics"][0]["message"], packet
            return packet["diagnostics"][0]
        return json.loads(p.stdout)

    style = cmd("review", "style", "--in",root/"estilo.json","--out",out/"style")
    assert not style["fallback_glyphs"]
    assert all(Image.open(out/"style"/f"icons-{n}.png").height==n for n in (24,32,40))

    def scene(name, opts=(), dest=None):
        target = out/(dest or name)
        report = cmd("scene", "render", "--in",root/(name+".scene.json"),"--out",target,*opts)
        return report, trace(target)

    bridge, frames = scene("ponte")
    contacts = [
        contact for frame in frames for actor in frame["actors"].values() for contact in actor["contacts"]]
    assert len(contacts)>250 and all(c["within_one_pixel"] for c in contacts)
    assert [f["tick"] for f in frames if any(e.get("id")=="harpia-contact" for e in f["events"])]==[39]
    assert frames[39]["actors"]["harpia"]["trace"]["decision"]=="begin-brake"
    assert frames[59]["actors"]["harpia"]["clip"]=="rest"
    assert frames[90]["actors"]["harpia"]["cursor"]==frames[103]["actors"]["harpia"]["cursor"]
    assert max(f["water_particles"] for f in frames)>3 and all(not f["warnings"] for f in frames)
    seek, seek_frames = scene("ponte",("--tick","71"),"seek")
    assert seek["frames"][0]["sha256"]==bridge["frames"][71]["sha256"] and seek_frames[-1]==frames[71]
    debug, _ = scene("ponte",("--tick","71","--debug"),"debug")
    assert debug["frames"][0]["sha256"]!=seek["frames"][0]["sha256"]
    assert seek["audio"]["samples"]==72*800
    assert bridge["audio"]["master"]["clipped_samples"]==0

    forest, fauna = scene("coracao")
    assert all(not f["warnings"] for f in fauna)
    for game in ("farol","posto"):
        captured, gameplay=scene(game)
        assert captured["kind"]=="gameplay" and gameplay[-1]["gameplay"]["goal"], (game,gameplay[-1])
        assert any(d["kind"]=="gameplay_asset" for d in captured["dependencies"] if "kind" in d)
        assert any(f["gameplay"]["events"] for f in gameplay)

    game, rounds=scene("trinca-piloto",dest="trinca")
    assert game["kind"]=="gameplay_pilot"
    assert rounds[-1]["board"]["ties"]==2 and rounds[-1]["board"]["done"]
    events=[e for f in rounds for e in f["events"]]
    assert [e["type"] for e in events].count("token_earned")==1
    assert [e["damage"] for e in events if e["type"]=="impact"]==[4,3,3]
    assert len([f for f in rounds if f["actors"]["guardiao"]["trace"]["decision"]=="impacto"])==3
    assert game["audio"]["master"]["clipped_samples"]==0 and .45<game["audio"]["master"]["peak_before_clamp"]<1
    changed=read(root/"trinca-piloto.scene.json")
    changed["ticks"]=changed["board"]["moves"][-1]["tick"]+10
    changed["dialogue"]=[key for key in changed["dialogue"] if key["until"]<=changed["ticks"]]
    changed["prefabs"]["guardiao"]["behavior"]["states"]["strike"]["transitions"][0]["after"]=4
    write(root/"short-clip.scene.json",changed)
    _,short=scene("short-clip",("--tick",str(changed["ticks"]-1)))
    assert short[-1]["board"]==rounds[-1]["board"]
    assert [e for f in short for e in f["events"] if e["type"]=="impact"]==[e for e in events if e["type"]=="impact"]

    saturating=copy.deepcopy(changed)
    saturating["event_cues"]["move"]="impact"
    saturating["audio"]["buses"]["sfx"]=4
    for layer in saturating["audio"]["cues"]["impact"]:
        layer["gain"]=4
    write(root/"peak.scene.json",saturating)
    peak,_=scene("peak",("--tick","16"))
    assert peak["audio"]["master"]["clipped_samples"]>0 and peak["audio"]["master"]["peak_before_clamp"]>1

    bad=read(root/"trinca-piloto.scene.json")
    bad["board"]["moves"][1]["cell"]=bad["board"]["moves"][0]["cell"]
    write(root/"bad.scene.json",bad)
    detail=cmd("scene","render","--in",root/"bad.scene.json","--out",out/"bad",error="occupied cell")
    assert detail["tick"]==bad["board"]["moves"][1]["tick"] and not (out/"bad").exists()

    shutil.copyfile(root/"arco.edl.json",out/"arco.edl.json")
    trailer=cmd("trailer","render","--in",out/"arco.edl.json","--out",out/"trailer",*(("--mp4",) if with_mp4 else ()))
    assert trailer["ticks"]==322 and trailer["samples"]==322*800
    assert {s["kind"] for s in trailer["shots"]}=={"gameplay","gameplay_pilot","directed_scene"}
    assert "00:00:01,250" in (out/"trailer/captions.srt").read_text()
    for layout,dims in (("wide",(640,360)),("vertical",(360,640))):
        frames=sorted((out/"trailer"/layout).glob("frame-*.png"))
        assert len(frames)==trailer["ticks"] and Image.open(frames[-1]).size==dims
        if with_mp4:
            assert all(v["status"]=="verified" for v in trailer["formats"][layout]["video"].values())
    with wave.open(str(out/"trailer/audio.wav")) as audio:
        assert audio.getnframes()==trailer["samples"]
    print("Production: PNG, rigs, UTF-8, sequenced gameplay, duck/stems, overflow diagnostic, EDL timing")


if __name__ == "__main__":
    engine = str(Path(sys.argv[1]).resolve())
    if len(sys.argv)>2:
        out = Path(sys.argv[2]).resolve()
        out.mkdir()
        run(engine,out,"--mp4" in sys.argv[3:])
    else:
        with tempfile.TemporaryDirectory() as tmp:
            run(engine,Path(tmp))
