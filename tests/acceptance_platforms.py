"""One offline platform delivery scenario; no target is certified by an export alone."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
BASE=Path(os.environ.get("MOSSRAIL_TEST_PORTABLE_BASE",ROOT/"build-arch75/ronda-neon"))
CHROME=os.environ.get("CHROMIUM","/tmp/mossrail-select-chromium")
APK=Path(os.environ.get("MOSSRAIL_ANDROID_APK",ROOT.parent/"Oficina_Ronda_Neon_Teste.apk"))
SDK=Path(os.environ.get("MOSSRAIL_ANDROID_SDK","/tmp/oficina-android06"))
sys.path.insert(0,str(ROOT/"tools"))
from mossrail_platform_desktop import plan

BROWSER=r"""
const {chromium}=require('playwright');const {pathToFileURL}=require('node:url');
(async()=>{const [path,bin]=process.argv.slice(1);
const browser=await chromium.launch({executablePath:bin,headless:true,args:['--no-sandbox'],timeout:12000});
try {
 const cx=await browser.newContext({offline:true,serviceWorkers:'block'});
 const page=await cx.newPage();let outbound=0;
 await cx.route(/^(https?|wss?):/i,r=>r.abort());
 cx.on('request',req=>{if(/^(https?|wss?):/i.test(req.url()))outbound++});
 await page.goto(pathToFileURL(path).href+'?presenter=canvas2d',{timeout:12000});
 await page.waitForFunction(()=>globalThis.MossrailWebGPU&&MossrailWebGPU.inspect().canvas_writes>0);
 const f=await page.evaluate(async()=>{
   const snap=await MossrailWebGPU.readback();
   const stats=MossrailWebGPU.inspect();
   return {backend:stats.backend,width:snap.width,height:snap.height,kind:snap.kind,
           length:snap.bytes.byteLength,
           canvas_writes:stats.canvas_writes,hardware_verified:stats.physical_acceleration_verified};
 });
 console.log(JSON.stringify({...f,outbound}));
}finally{await browser.close();}
})().catch(e=>{console.error(String(e));process.exitCode=1});
"""


def js(*argv,timeout=35):
    return json.loads(subprocess.check_output(argv,cwd=ROOT,timeout=timeout))


def cli(work,*args):
    return js(str(ROOT/"mossrail"),"--workspace",str(work),"--engine",str(ROOT/"build/engine"),"platforms",*args)


def scenario():
    matrix=cli(ROOT,"catalog")
    assert len(matrix["targets"])==9 and all(c["requires_platform_holder_access"] and
                    not c["searched"] and not c["built"] for c in matrix["consoles"])
    real=cli(ROOT,"probe")
    assert real["linux"]["format"]=="elf" and real["linux"]["machine"]=="x86_64"
    assert real["vulkan"]["status"]=="passed" and real["vulkan"]["transfer"]["bytes"]==64
    assert real["vulkan"]["selected"]!=None and not real["openxr"]["session_created"]
    apk=cli(ROOT,"inspect-android","--apk",str(APK),"--sdk",str(SDK),"--package","br.oficina.rondaneonteste")
    assert apk["signed_v2"] and apk["touch_handlers_present"] and not apk["internet_permission"]
    assert not apk["device_tested"] and not apk["vulkan_tested"] and not apk["native_libraries"]
    with TemporaryDirectory(prefix="mossrail-platform-accept-") as tmp:
        work=Path(tmp)
        shutil.copytree(BASE,work/"base")
        shutil.copyfile(ROOT/"build/engine",work/"engine")
        linux_p=sha256((work/"engine").read_bytes()).hexdigest()
        (work/"linux.json").write_text(json.dumps({"target":"linux-headless","arch":"x86_64",
                      "artifact":{"path":"engine","sha256":linux_p}}))
        linux=cli(work,"desktop","--spec","linux.json","--out","linux.zip")
        with ZipFile(work/"linux.zip") as z:
            assert sha256(z.read("engine")).hexdigest()==linux_p
        assert linux["artifact"]["machine"]=="x86_64"
        web=cli(work,"web","--base","base","--out","web.html")
        rendered=js("node","-e",BROWSER,"--",str(work/"web.html"),CHROME)
        assert rendered["backend"]=="canvas2d" and rendered["canvas_writes"]>0 and rendered["outbound"]==0
        assert rendered["length"]==320*180*4 and not rendered["hardware_verified"],rendered
        a11y=js(sys.executable,str(ROOT/"tools/portable_runtime/package_accessibility.py"),
                str(work/"base"),"--out",str(work/"deck.html"))
        assert a11y["ok"] and a11y["wasm_sha256"]==web["wasm_sha256"]
        for target in ("steam-deck","windows"):
            browser={"target":target,"arch":"x86_64","mode":"offline-web",
                     "artifact":{"path":"deck.html","sha256":sha256((work/"deck.html").read_bytes()).hexdigest()}}
            (work/"browser.json").write_text(json.dumps(browser))
            report=cli(work,"desktop","--spec","browser.json")
            assert report["artifact"]["gamepad_bridge"] and report["artifact"]["format"]=="offline-html-wasm"
        apple=cli(work,"apple","--base","base","--out","apple.zip")
        assert len(apple["entries"])>=7 and not apple["native_apple_build_verified"]
        assert any(x.endswith(".pbxproj") for x in apple["entries"])
        assert apple["source_game_sha256"]==json.loads((work/"base/IDENTIDADE.json").read_text())["index_sha256"]
        pose={"position":[0,1.5,0],"orientation":[0,0,0,1],"position_valid":True,"orientation_valid":True}
        (work/"pose.json").write_text(json.dumps({"mode":"ar","time_ns":25,"extensions":["XR_FB_passthrough"],
              "views":[pose],"controllers":[{"hand":"right","pose":pose,"select":True,"squeeze":.5}]}))
        xr=cli(work,"xr","--snapshot","pose.json")
        assert xr["passthrough_declared"] and not xr["passthrough_active"] and xr["controllers"][0]["select"]
        arm=plan("linux","aarch64")
        assert arm["arch"]=="aarch64" and arm["native_build"]["argv"]
        assert plan("windows-headless","aarch64")["native_import_format"]=="pe"
    return {"ok":True,"scenario":"mossrail-platform-delivery","local_linux_elf_sha256":linux_p,
            "web":rendered,"web_wasm_sha256":web["wasm_sha256"],"vulkan_transfer":real["vulkan"]["transfer"],
            "android_apk_sha256":apk["sha256"],"android_signature":"v2","apple_source_sha256":apple["sha256"],
            "steam_deck_browser_controller_bridge":True,"openxr_loader":real["openxr"],
            "platform_hardware_verified":False,"native_windows_verified":False,"apple_build_verified":False,
            "consoles_certified":False,"published":False}


if __name__=="__main__":
    print(json.dumps(scenario(),ensure_ascii=False,separators=(",",":")))
