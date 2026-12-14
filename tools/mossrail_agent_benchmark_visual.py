"""Runnable local art, HUD, audio and portable replay witnesses for the agent benchmark."""
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import wave

from asset_inventory import InventoryError
from mossrail_art_workflow import sprites
from mossrail_audio_mix import compose
from mossrail_document import Fault, Workspace, decode, encode
from mossrail_game_ui import run as game_ui
from portable_runtime.package_accessibility import verified_wasm

SCHEMA="mossrail.agent-benchmark-visual/v1"
BASE="build-arch75/ronda-neon"
GAME="demos/portable/ronda-neon"
SHEET="fixtures/workshop/courier-front.png"
SPRITE_PLAN="fixtures/art-workflow/courier.json"
UI="fixtures/game-ui/hud.json"
SCORE="fixtures/audio-mix/score.json"
MASKS={"left":1,"right":2,"up":4,"down":8,"jump":16,"interact":32}
TICKS=200
MAX_ROWS_BYTES=8*1024**2

_BROWSER=r"""
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {pathToFileURL}=require('node:url');
const [ui,game,masksPath,nativePath,executablePath]=process.argv.slice(1);
const emit=data=>process.stdout.write(JSON.stringify(data)+'\n');
let playwright;
try{playwright=require('playwright');}catch{emit({status:'blocked',reason:'playwright-unavailable'});}
if(playwright)(async()=>{
  let browser;
  try{browser=await playwright.chromium.launch({headless:true,executablePath:executablePath||undefined,
       args:['--no-sandbox','--disable-dev-shm-usage'],timeout:12000});}
  catch{emit({status:'blocked',reason:'chromium-headless-unavailable'});return;}
  const probes={};
  let stage='ui';
  try{
    const context=await browser.newContext({offline:true,viewport:{width:960,height:720},
       serviceWorkers:'block',acceptDownloads:false});
    let requests=0,errors=0;
    await context.route(/^(?:https?|wss?):/i,route=>route.abort());
    context.on('request',r=>{if(/^https?:/i.test(r.url()))requests++;});
    const page=await context.newPage();page.on('pageerror',()=>{errors++;});
    page.setDefaultTimeout(8000);
    await page.goto(pathToFileURL(ui).href,{timeout:12000});
    const modal=page.locator('[data-mrui-id="journal-modal"]');
    const button=page.locator('[data-mrui-id="open-map"]');
    assert.equal(await modal.isVisible(),false);
    await button.focus();await page.keyboard.press('Enter');
    await modal.waitFor({state:'visible'});
    assert.ok(await modal.evaluate(e=>e.contains(document.activeElement)));
    await page.keyboard.press('Escape');await modal.waitFor({state:'hidden'});
    assert.ok(await button.evaluate(e=>e===document.activeElement||e.contains(document.activeElement)));
    assert.equal(requests,0);assert.equal(errors,0);
    probes.ui={status:'passed',keyboard_open:true,escape_closed:true,focus_returned:true,
       attempted_http_requests:requests,page_errors:errors};
    stage='portability';
    await page.goto(pathToFileURL(game).href,{timeout:15000});
    await page.waitForFunction(()=>Boolean(globalThis.OficinaPortable));
    const mask=JSON.parse(fs.readFileSync(masksPath,'utf8'));
    const native=JSON.parse(fs.readFileSync(nativePath,'utf8'));
    const web=await page.evaluate(inputs=>OficinaPortable.replay(inputs),mask);
    assert.equal(web.length,mask.length);
    assert.deepEqual(web,native);
    assert.equal(requests,0);assert.equal(errors,0);
    probes.portability={status:'passed',ticks:web.length,offline:true,exact_state_rgba_pcm:true,
       final_goal:web.at(-1).state.goal,attempted_http_requests:requests,page_errors:errors};
    emit({status:'passed',chromium:browser.version(),probes});
  }catch{
    emit({status:'failed',reason:'benchmark-invariant',stage,probes});
  }finally{await browser.close();}
})().catch(()=>{process.exitCode=2;});
"""


def _sha(raw):
    return sha256(raw).hexdigest()


def _output(folder,name,raw):
    with (folder/name).open("xb") as stream:
        stream.write(raw)
    return {"file":name,"bytes":len(raw),"sha256":_sha(raw)}


def _need(ok,detail):
    if not ok:
        raise Fault("MR_AGENT_BENCHMARK_VISUAL",detail)


def _masks(document):
    _need(type(document) is dict and type(document.get("events")) is list,"Invalid reference input.")
    changed={}
    for row in document["events"]:
        n=row.get("frame")
        keys=row.get("keys")
        _need(type(n) is int and 0<=n<=10000 and n not in changed and type(keys) is list and
              all(type(k) is str and k in MASKS for k in keys) and len(keys)==len(set(keys)),"Invalid replay action.")
        changed[n]=sum(MASKS[k] for k in keys)
    result=[]
    mask=0
    for index in range(TICKS):
        mask=changed.get(index,mask)
        result.append(mask)
    return result


def _native(binary,masks,cwd):
    p=subprocess.run([str(binary)],cwd=cwd,input=("".join(f"{mask}\n" for mask in masks)).encode("ascii"),
                     capture_output=True,timeout=30,env={"PATH":os.defpath,"LANG":"C.UTF-8"})
    _need(p.returncode==0 and 0<len(p.stdout)<=MAX_ROWS_BYTES,"Native companion replay failed.")
    raw=p.stdout.splitlines()
    _need(len(raw)==len(masks),"Native companion replay count differs.")
    rows=[decode(line) for line in raw]
    _need(all(type(row) is dict and {"frame","audio","state"}<=row.keys() and type(row["state"]) is dict
              and type(row["state"].get("events")) is list for row in rows),"Native replay lacks real state/cues.")
    return rows


def _browser(root,stage):
    node=shutil.which("node")
    if not node:return {"status":"blocked","reason":"node-unavailable"}
    wrapper=Path("/tmp/mossrail-select-chromium")
    chrome=os.environ.get("CHROMIUM") or (str(wrapper) if wrapper.is_file() else shutil.which("chromium")) or ""
    result=subprocess.run([node,"-e",_BROWSER,"--",str(stage/"hud.html"),str(stage/"ronda.html"),
                           str(stage/"input-masks.json"),str(stage/"native-replay.json"),chrome],
                          cwd=root,stdin=subprocess.DEVNULL,capture_output=True,timeout=60)
    _need(result.returncode==0 and 0<len(result.stdout)<=65536,"Browser probe process failed.")
    return decode(result.stdout)


def run(root,engine,temp):
    """Run one scenario; keep its replay, HUD, atlas and WAV evidence in a controlled stage."""
    root,temp=Path(root).resolve(),Path(temp).resolve()
    base=root/BASE
    cases={}
    report={"schema":SCHEMA,"scope":"local-mossrail-no-cross-engine-quality-or-hardware-conclusions",
            "comparators":[],"cases":cases}
    if not all((base/k).is_file() for k in ("IDENTIDADE.json","index.html","oficina-replay")):
        return {**report,"status":"blocked","reason":"approved-wasm-build-unavailable"}
    stage=temp/"visual-benchmark"
    phase="stage"
    try:
        stage.mkdir(mode=0o700)
        report["evidence_directory"]="visual-benchmark"
        phase="art"
        with Workspace(root,engine,read_only=True) as ws:
            proof=decode(sprites(ws,SHEET,SPRITE_PLAN,"json"))
            atlas=sprites(ws,SHEET,SPRITE_PLAN,"png")
            art=proof["verification"]
            _need(art["exact"] is True and proof["png_sha256"]==_sha(atlas),"Atlas failed exact RGBA verification.")
            cases["art"]={"status":"passed","scope":"exact-source-crops-not-artistic-score",
                          "source_sha256":art["source_sha256"],"size":proof["size"],
                          "frames":len(art["frames"]),"matching_source_pixels":art["pixels"],
                          "openraster_sha256":proof["ora_sha256"],"atlas":_output(stage,"atlas.png",atlas)}
            phase="ui"
            hud=game_ui(ws,UI,"render")
            inspection=decode(game_ui(ws,UI,"inspect"))
            cases["ui"]={"status":"pending","artifact":_output(stage,"hud.html",hud),
                         "component_count":len(inspection["nodes"]),"scene_sha256":inspection["scene_sha256"]}
            mask_doc=decode(ws.read(GAME+"/input.json",64*1024)[0])
            score=decode(ws.read(SCORE,128*1024)[0])

        phase="portability"
        _,wasm_hash,_=verified_wasm(base)
        with Workspace(base,engine,read_only=True) as ws:
            html=ws.read("index.html",12*1024**2)[0]
            identity=decode(ws.read("IDENTIDADE.json",16*1024)[0])
            native=ws.read("oficina-replay",8*1024**2)[0]
        _need(identity["wasm_sha256"]==wasm_hash and identity["index_sha256"]==_sha(html),"Portable package changed.")
        portable_artifact=_output(stage,"ronda.html",html)
        _need(native.startswith(b"\x7fELF"),"Expected approved local ELF replay companion.")
        binary=stage/".native-reference"
        try:
            with binary.open("xb") as copied: copied.write(native)
            binary.chmod(0o700)
            inputs=_masks(mask_doc)
            replay=_native(binary,inputs,stage)
        finally:
            binary.unlink(missing_ok=True)
        masks=_output(stage,"input-masks.json",encode(inputs))
        transcript=_output(stage,"native-replay.json",encode(replay))
        cases["portability"]={"status":"pending","artifact":portable_artifact,"wasm_sha256":wasm_hash,
                              "native_companion_sha256":_sha(native),"input":masks,"native_transcript":transcript}

        phase="audio"
        timeline={"version":1,"fps":60,"frame_count":len(replay),
                  "frames":[{"frame":i,"events":row["state"]["events"]} for i,row in enumerate(replay)]}
        mix,wav=compose(score,timeline,root/"fixtures/workshop")
        with wave.open(BytesIO(wav),"rb") as verify:
            _need(verify.getnchannels()==2 and verify.getframerate()==mix["rate"] and
                  verify.getnframes()==mix["frames"] and verify.getsampwidth()==2,"Bad benchmark WAV metadata.")
            pcm=verify.readframes(verify.getnframes())
        _need(_sha(wav)==mix["wav_sha256"] and len(pcm)==4*mix["frames"] and
              0<mix["master"]["output_peak"]<=1 and mix["master"]["clipped_samples"]==0,"Bad benchmark audio output.")
        observed=[{"id":row["id"],"event_frame":row["event_frame"],"start_sample":row["start"]}
                  for row in mix["sources"]]
        _need(any(row["event_frame"] is not None for row in observed),"No real event triggered an audio cue.")
        cases["audio"]={"status":"passed","rate_hz":mix["rate"],"frames":mix["frames"],"channels":2,
                        "peak_ppm":round(mix["master"]["output_peak"]*1_000_000),
                        "clipped_samples":mix["master"]["clipped_samples"],"scheduled":observed,
                        "pcm_sha256":_sha(pcm),"artifact":_output(stage,"score.wav",wav)}

        phase="browser"
        browser=_browser(root,stage)
        for key,proof in browser.get("probes",{}).items():
            if key in ("ui","portability"):
                cases[key].update(proof)
        if browser["status"]=="passed":
            return {**report,"status":"passed","chromium":browser["chromium"]}
        status=browser["status"]
        for key in ("ui","portability"):
            if cases[key]["status"]=="pending": cases[key]["status"]=status
        return {**report,"status":status,"reason":browser["reason"],"stage":browser.get("stage","browser")}
    except ImportError:
        return {**report,"status":"blocked","stage":phase,"reason":"local-dependency-unavailable"}
    except (Fault,InventoryError,OSError,ValueError,TypeError,KeyError,subprocess.TimeoutExpired,wave.Error):
        return {**report,"status":"failed","stage":phase,"reason":"benchmark-invariant-or-artifact-error"}
