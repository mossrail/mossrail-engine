"""One integrated starter catalog, native replays and authoritative local checkpoint scenario."""
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from mossrail_genres import ordered,play
from mossrail_document import Workspace

COUNTS={"native":3,"2d":7,"3d-action":5,"3d-world":5,"strategy":8,"vehicles":5,"multiplayer":7}


def cli(work,*args,error=False):
    p=subprocess.run([str(ROOT/"mossrail"),"--workspace",str(work),"--engine",str(ROOT/"build/engine"),
                      "genres",*args],capture_output=True,text=True,cwd=ROOT,timeout=35)
    if error:
        assert p.returncode==2,(p.stdout,p.stderr)
        return json.loads(p.stderr or p.stdout)
    assert p.returncode==0,(p.stdout,p.stderr)
    return json.loads(p.stdout)


def scenario():
    data=cli(ROOT,"catalog")
    counter=dict(Counter(t["family"] for t in data["templates"]))
    assert counter==COUNTS and len(data["templates"])==40
    receipts={}
    with Workspace(ROOT,ROOT/"build/engine",read_only=True) as w:
        for record in data["templates"]:
            name,family=record["id"],record["family"]
            result=play(w,name,73)
            receipts[name]=result
            if family=="native":
                assert result["status"]=="native-validated" and result["ticks_requested"]==120
            else:
                assert result["status"]=="won",(name,result["state"])
                assert result["checkpoint"]["revision"]==len(result["trace"])>0
            if family.startswith("3d"):
                native=result["space3d"]["steps"]
                assert len(native)==len(result["trace"]) and any(s["position"]!=[0,0,0] for s in native),(name,native)
            if family=="multiplayer":
                assert result["transport"]["peers"]==2 and result["transport"]["kind"]=="AF_UNIX socketpair"
                assert {r["actor"] for r in result["transport"]["accepted"]}=={1,2}
    assert receipts["combate-veicular"]["state"]["targets_hit"]==2
    assert receipts["open-world"]["state"]["status"]=="won"
    assert len({r["checkpoint"]["sha256"] for r in receipts.values() if "checkpoint" in r})==37
    with TemporaryDirectory(prefix="mossrail-genres-accept-") as tmp:
        work=Path(tmp)
        out=cli(work,"scaffold","exploration","--directory","expedition")
        assert set(out["files"])=={"starter.json","start.json","input.json","space.json"}
        assert cli(work,"scaffold","exploration","--directory","expedition",error=True)["diagnostics"][0]["code"]=="MR_GENRE_EXISTS"
        assert cli(work,"run","exploration","--script","expedition/input.json")["status"]=="won"
        desc=ordered()["multiplayer-persistente"][1]["demo"]
        (work/"first.json").write_text(json.dumps({"actions":desc[:4]}))
        (work/"last.json").write_text(json.dumps({"actions":desc[4:]}))
        first=cli(work,"run","multiplayer-persistente","--script","first.json")
        (work/"save.json").write_text(json.dumps(first["checkpoint"],ensure_ascii=False))
        final=cli(work,"run","multiplayer-persistente","--script","last.json","--saved","save.json")
        assert final["checkpoint"]==receipts["multiplayer-persistente"]["checkpoint"]
        altered=first["checkpoint"]
        altered["state"]["world"]["stock"]=999
        (work/"save.json").write_text(json.dumps(altered))
        error=cli(work,"run","multiplayer-persistente","--script","last.json","--saved","save.json",error=True)
        assert error["diagnostics"][0]["code"]=="MR_GENRE_CHECKPOINT"
    return {"ok":True,"scenario":"mossrail-40-genre-starters","templates":COUNTS,
            "scripted_victories":37,"native_base_replays":3,"native_3d_spatial_replays":10,
            "local_multiplayer_templates":7,"checkpoint_exact_across_peer_sessions":True,
            "changed_checkpoint_rejected":True,"new_artwork":False,
            "physical_devices":False,"published":False}


if __name__=="__main__":
    print(json.dumps(scenario(),ensure_ascii=False,separators=(",",":")))
