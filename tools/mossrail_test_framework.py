"""One operational QA scenario across native, web, local transport and hardware evidence."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic_ns
import wave

from mossrail_document import Fault,fail

SCHEMA="mossrail.test-framework/v1"
GROUPS={
 "native-regression":{"claims":["native","unit","integration","systems","components","scenes","gameplay"]},
 "pixels-and-audio":{"claims":["render","audio","headless"]},
 "physics-and-properties":{"claims":["physics","seed","properties","defensive-validation","determinism"],
                           "module":"mossrail_test_properties"},
 "web-interface":{"claims":["ui","locale","accessibility","web"],"module":"mossrail_test_visual_ui"},
 "unix-and-checkpoint":{"claims":["transport","persistence"],"module":"mossrail_test_network_save"},
 "performance-stress":{"claims":["performance","memory","loading","stress"],"module":"mossrail_test_stress"},
 "native-coverage":{"claims":["coverage","native-unit"],"module":"mossrail_test_coverage"},
 "device-observation":{"claims":["physical-device","host-platform"],"module":"mossrail_test_devices"},
}


def catalog():
    return {"schema":SCHEMA,"groups":[{"id":k,"claims":g["claims"]} for k,g in GROUPS.items()]}


def _command(args,output,cwd,timeout=40):
    with output.open("x+b") as log:
        p=subprocess.run(args,cwd=cwd,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.DEVNULL,
                         timeout=timeout,check=False)
    if p.returncode!=0 or output.stat().st_size>16*1024**2:
        raise Fault("MR_TEST_RUNNER","Known QA command failed or exceeded its output budget.")
    return output.read_bytes()


def native(root,engine,temp):
    data=json.loads(_command([sys.executable,str(root/"tools/native_benchmark.py"),"--engine",str(engine)],
                             temp/"benchmark.json",root))
    names={x["id"] for x in data["cases"] if x["ok"]}
    if not data["ok"] or names!={"navigation-clareira","physics-sensors","ronda-neon-replay"}:
        fail("MR_TEST_NATIVE","The pinned native regression oracles changed.")
    return {"status":"passed","native_invocations":data["native_invocations_succeeded"],
            "cases":[{"id":r["id"],"proof":r["proof"],"stable":r["deterministic"]}
                     for r in data["cases"]]}


def pixels(root,engine,temp):
    scene=root/"demos/portable/ronda-neon"
    out=temp/"render"
    _command([str(engine),"--project",str(scene),"--input",str(scene/"input.json"),
              "--frames","40","--capture","20","--scale","1","--out",str(out)],temp/"render.log",root)
    from PIL import Image
    with Image.open(out/"screenshot.png") as picture:
        if not picture.width or not picture.height or len(picture.convert("RGB").getcolors(8192) or [])<2:
            fail("MR_TEST_RENDER","Native raster is missing visible content.")
        size=list(picture.size)
        rgb=picture.convert("RGB").tobytes()
    with wave.open(str(out/"audio.wav")) as pcm:
        samples=pcm.readframes(pcm.getnframes())
        if not samples or len(set(samples))<3 or pcm.getnframes()<1000:
            fail("MR_TEST_AUDIO","Native audio did not contain nontrivial PCM.")
        stats={"frames":pcm.getnframes(),"rate":pcm.getframerate(),"channels":pcm.getnchannels()}
    return {"status":"passed","size":size,"rgb_sha256":sha256(rgb).hexdigest(),
            "pcm_sha256":sha256(samples).hexdigest(),"pcm":stats}


def run(workspace):
    root,engine=Path(workspace.path).resolve(),Path(workspace.engine).resolve()
    if not engine.is_file():
        fail("MR_TEST_ENGINE","Build the native engine before running the QA scenario.")
    engine_pin=sha256(engine.read_bytes()).hexdigest()

    def check(item, path):
        group,declared=item
        folder=path/group
        folder.mkdir(mode=0o700)
        start=monotonic_ns()
        try:
            if "module" in declared:
                execute=import_module(declared["module"]).run
            else:
                execute=native if group=="native-regression" else pixels
            facts=execute(root,engine,folder)
            if type(facts) is not dict:
                fail("MR_TEST_PROBE","Probe did not return a structured result.")
            code=facts.get("status")
            if code not in ("passed","failed","blocked"):
                code=("passed" if facts.get("passed") is True else "blocked" if group=="device-observation"
                      else "failed")
            if group=="device-observation" and not (facts.get("physical_device_tested") and facts.get("passed")):
                code="blocked"
        except ModuleNotFoundError:
            code="blocked";facts={"reason":"probe dependency unavailable"}
        except Fault as e:
            code="failed";facts={"code":e.data["code"],"message":e.data["message"]}
        except (OSError,ValueError,KeyError,RuntimeError,AssertionError,subprocess.TimeoutExpired) as e:
            code="failed";facts={"reason":type(e).__name__}
        return {"id":group,"claims":declared["claims"],"status":code,
                "duration_ns":monotonic_ns()-start,"facts":facts}

    with TemporaryDirectory(prefix="mossrail-qa-") as stage:
        path=Path(stage)
        with ThreadPoolExecutor(max_workers=3) as pool:
            tasks=[pool.submit(check,item,path) for item in GROUPS.items()]
            reports=[task.result() for task in tasks]
    passed=[r["id"] for r in reports if r["status"]=="passed"]
    blocked=[r["id"] for r in reports if r["status"]=="blocked"]
    failed=[r["id"] for r in reports if r["status"]=="failed"]
    local_ok=not failed and not any(k!="device-observation" for k in blocked)
    physical=not blocked and not failed
    return {"schema":SCHEMA,"profile":"integrated-headless","engine_sha256":engine_pin,
            "local_ok":local_ok,"physical_device_verified":physical,
            "framework_ready":local_ok and physical,
            "passed":passed,"blocked":blocked,"failed":failed,"groups":reports}
