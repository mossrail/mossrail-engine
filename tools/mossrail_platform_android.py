"""Inspect an existing signed local Android WebView package with official SDK tools."""
from hashlib import sha256
import io
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
from zipfile import BadZipFile,ZipFile

from asset_inventory import InventoryError,file_fd,project_root
from mossrail_build_artifacts import inspect_bytes
from mossrail_document import fail

CAP=32*1024**2
NAME=re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,127}")
PACKAGE=re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*){1,8}")
ABI={"arm64-v8a":("aarch64",64),"armeabi-v7a":("arm",32),"x86":("x86",32),"x86_64":("x86_64",64)}


def need(ok,msg):
    if not ok:fail("MR_PLATFORM_ANDROID",msg)


def parts(p):
    return type(p) is str and len(p)<=512 and all(NAME.fullmatch(q) for q in p.split("/"))


def _tool(temp,exe,*args):
    out=temp/(exe.name+".txt")
    with out.open("xb") as report:
        result=subprocess.run(["/usr/bin/prlimit","--cpu=20","--fsize=1048576","--core=0","--",exe,*args],
                              cwd=temp,env={"PATH":os.defpath,"LC_ALL":"C","HOME":str(temp),"TMPDIR":str(temp)},
                              stdin=subprocess.DEVNULL,stdout=report,stderr=subprocess.DEVNULL,timeout=30,check=False)
    need(result.returncode==0,"Official SDK verifier rejected the APK.")
    return out.read_text(encoding="utf8")


def inspect(apk,sdk,package,entry="index.html"):
    need(type(package) is str and len(package)<=100 and PACKAGE.fullmatch(package) and parts(entry)
         and entry.endswith(".html"),"Expected an exact package and local HTML entry.")
    try:
        sdk=Path(sdk).resolve(strict=True); tools=sdk/"build-tools/35.0.0"; android=sdk/"platforms/android-35"
        for p,value in ((tools/"source.properties","Pkg.Revision=35.0.0"),
                        (android/"source.properties","AndroidVersion.ApiLevel=35")):
            need(p.stat().st_size<=4096 and value in p.read_text().splitlines(),"Expected Android 35 SDK.")
        need((android/"android.jar").is_file(),"Android platform library does not exist.")
        apk=Path(apk).absolute()
        with project_root(apk.parent) as parent,file_fd(parent,apk.name) as (fd,info):
            need(0<info.st_size<=CAP,"APK exceeds byte budget.")
            with os.fdopen(os.dup(fd),"rb") as f: raw=f.read(info.st_size+1)
            need(len(raw)==info.st_size,"APK changed while reading.")
        with ZipFile(io.BytesIO(raw)) as z:
            entries=z.infolist()
            need(1<=len(entries)<=512 and sum(i.file_size for i in entries)<=2*CAP,"APK member limit.")
            names=set(); native=[]; assets=[]; sources=[]
            for item in entries:
                p=item.filename.rstrip("/") if item.is_dir() else item.filename
                need(parts(p) and p not in names and not item.flag_bits&1 and item.file_size<=16*1024**2
                     and stat.S_IFMT(item.external_attr>>16) in (0,stat.S_IFREG,stat.S_IFDIR),
                     "Invalid APK ZIP member.")
                names.add(p)
                if item.is_dir():continue
                if p.startswith("assets/game/"):
                    clear=z.read(item);assets.append({"path":p[12:],"bytes":len(clear),"sha256":sha256(clear).hexdigest()})
                    if p.endswith((".js",".css",".html")):sources.append(clear)
                if p.startswith("lib/"):
                    path=p.split("/")
                    need(len(path)==3 and path[1] in ABI and path[2].endswith(".so"),"Invalid native ABI path.")
                    elf=inspect_bytes(z.read(item)); arch,bits=ABI[path[1]]
                    need(elf["format"]=="elf" and elf["elf_type"]==3 and elf["machine"]==arch and
                         elf["bits"]==bits and elf["endian"]=="little","Native library contradicts ABI.")
                    native.append({"abi":path[1],"name":path[2],"sha256":elf["sha256"]})
            dex=z.read("classes.dex"); android_xml=z.read("AndroidManifest.xml")
            need(dex.startswith(b"dex\n") and android_xml.startswith(b"\x03\x00\x08\x00") and
                 "assets/game/"+entry in names,"APK engine payload is missing.")
        with tempfile.TemporaryDirectory(prefix="mossrail-android-probe-") as name:
            work=Path(name); snap=work/"test.apk"; snap.write_bytes(raw)
            badging=_tool(work,tools/"aapt2","dump","badging",snap)
            sign=_tool(work,tools/"apksigner","verify","--verbose",snap)
        need(re.search(r"^package: name="+re.escape(repr(package))+r" ",badging,re.M) and
             f"launchable-activity: name='{package}.MainActivity'" in badging and
             "android.permission.INTERNET" not in badging and
             "Verified using v2 scheme (APK Signature Scheme v2): true" in sign,
             "Mismatched launcher, package, network permission or signature.")
        def flag(*patterns):
            for expr in patterns:
                hit=re.search(expr,badging,re.M)
                if hit:return int(hit.group(1))
        versions={"min_sdk":flag(r"^(?:sdkVersion|minSdkVersion):'(\d+)'"),
                  "target_sdk":flag(r"^targetSdkVersion:'(\d+)'"),
                  "compile_sdk":flag(r"\bcompileSdkVersion='(\d+)'"),"build_tools":"35.0.0"}
        need((versions["min_sdk"],versions["target_sdk"],versions["compile_sdk"])==(23,35,35),"Unsupported Android SDK matrix.")
        touch=all(any(marker in source for source in sources) for marker in (b"pointerdown",b"pointerup",b"touch-action"))
        webview=b"Landroid/webkit/WebView;" in dex and b"setBlockNetworkLoads" in dex
        need(webview and touch,"The portable WebView/touch adapter is not in this artifact.")
        return {"schema":"mossrail.platform-android/v1","package":package,"sha256":sha256(raw).hexdigest(),
                "sdk":versions,"signed_v2":True,"internet_permission":False,"native_libraries":native,
                "assets":assets,"webview_in_dex":webview,"touch_handlers_present":touch,
                "render_path":"android-webview","device_tested":False,"vulkan_tested":False}
    except (OSError,InventoryError,ValueError,KeyError,TypeError,RuntimeError,BadZipFile,subprocess.TimeoutExpired):
        fail("MR_PLATFORM_ANDROID","Unable to verify the local APK via the Android SDK.")


verify=inspect
