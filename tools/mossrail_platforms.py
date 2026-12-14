"""Platform delivery matrix with explicit built, measured and gated capabilities."""
from hashlib import sha256
from pathlib import Path
import json
import platform
import subprocess
import tempfile

from mossrail_build_artifacts import inspect_bytes
from mossrail_document import decode,fail
from mossrail_platform_xr import console_handoff,map_state,probe as probe_xr

MATRIX=(
 {"target":"windows","arch":["x86_64","aarch64"],"goal":["DirectX","Vulkan"],
  "route":"Windows artifact validation and portable Web/WASM fallback","requires":["Microsoft toolchain for native","Windows for DirectX/Vulkan proof"]},
 {"target":"linux","arch":["x86_64","aarch64"],"goal":["Vulkan"],
  "route":"Native ELF/headless plus independent Vulkan transfer capability","requires":["target sysroot for ARM64 full build"]},
 {"target":"macos","arch":["aarch64"],"goal":["Metal"],
  "route":"Xcode source handoff using offline Apple WebView shell and SDK capability check","requires":["Apple SDK","macOS host"]},
 {"target":"android","arch":["aarch64"],"goal":["touch","Vulkan"],
  "route":"Existing signed portable WebView APK plus local package inspection","requires":["physical Android for touch verification","NDK/backend for native Vulkan"]},
 {"target":"ios-ipados","arch":["aarch64"],"goal":["Metal","touch"],
  "route":"iOS/iPadOS offline WebView source handoff","requires":["Xcode","official app signing and device"]},
 {"target":"web","arch":["wasm32"],"goal":["WASM","WebGPU","fallback"],
  "route":"Standalone existing WASM with optional WebGPU display/upload bridge and Canvas2D fallback","requires":["browser for playback","supported WebGPU runtime for GPU path"]},
 {"target":"steam-deck","arch":["x86_64"],"goal":["Linux","controllers"],
  "route":"Linux package handoff and portable Gamepad API presentation","requires":["physical Deck for compatibility verification"]},
 {"target":"servers","arch":["x86_64","aarch64"],"goal":["Linux headless","Windows headless"],
  "route":"Headless ELF packaging and externally built console PE validation","requires":["Windows-native runtime artifact for native Windows run"]},
 {"target":"vr-ar","arch":["xr-runtime"],"goal":["OpenXR","adapters"],
  "route":"OpenXR extension enumeration and tracking/controller normalization","requires":["vendor OpenXR runtime, permissions and real device for session"]},
)


def catalog():
    return {"schema":"mossrail.platforms/v1","targets":list(MATRIX),
            "consoles":[console_handoff(k) for k in ("playstation","xbox","nintendo")],
            "certification_claimed":False}


def probe_host(workspace):
    engine=Path(workspace.engine)
    need(engine.is_file(),"Expected the existing native build.")
    native=inspect_bytes(engine.read_bytes())
    need(native["format"]=="elf","The local probe expects Linux ELF.")
    proc=subprocess.run([str(engine),"--help"],capture_output=True,cwd=workspace.path,
                        stdin=subprocess.DEVNULL,timeout=8)
    need(proc.returncode==0 and len(proc.stdout)<65536 and b"pixel-engine" in proc.stdout,
         "The pinned local native executable did not report its engine version.")
    return {"schema":"mossrail.platform-local/v1","host":{"os":platform.system(),"architecture":platform.machine()},
            "linux":native,"engine_version":proc.stdout.splitlines()[0].decode("ascii"),
            "openxr":probe_xr(),"external_builds_or_physical_hardware_assumed":False}


def need(ok,msg):
    if not ok:
        fail("MR_PLATFORM",msg)


def prepare_portable(workspace,base,out,prefer_webgpu):
    from mossrail_platform_web import package
    return package(workspace.path,base,out,prefer_webgpu=prefer_webgpu)


def xr_read(workspace,source):
    try:
        return map_state(decode(workspace.read(source,64*1024)[0]))
    except ValueError as exc:
        fail("MR_PLATFORM_XR",str(exc))


def apple_sdk_receipt():
    """No auto-launch, install or SDK credentials. Only local command discovery."""
    apple=platform.system()=="Darwin" and platform.machine()=="arm64"
    installed=Path("/usr/bin/xcodebuild").is_file() if apple else False
    return {"apple_silicon_host":apple,"xcodebuild_found":installed,
            "signed":False,"metal_hardware_verified":False}


def web_bundle(workspace,base,out,prefer_webgpu):
    from mossrail_document import address
    base=workspace.path.joinpath(*address(base))
    out=workspace.path.joinpath(*address(out))
    return prepare_portable(workspace,base,out,prefer_webgpu)


def desktop(workspace,spec,out=None):
    from mossrail_platform_desktop import package,run
    from mossrail_document import write_new
    doc=decode(workspace.read(spec,512*1024)[0])
    if out is None:
        return run(workspace,doc)
    need(out.endswith(".zip"),"Desktop package must end in .zip.")
    blob,report=package(workspace,doc)
    with workspace.file(out) as (folder,name):
        write_new(folder,name,blob,mode=0o644)
    return report


def apple_bundle(workspace,base,out,appid="online.mossrail.game"):
    from io import BytesIO
    from zipfile import ZIP_DEFLATED,ZipFile,ZipInfo
    from mossrail_document import address,Workspace,write_new
    from mossrail_platform_apple import scaffold
    need(out.endswith(".zip"),"Apple source handoff must end in .zip.")
    source=workspace.path.joinpath(*address(base))
    with Workspace(source,workspace.engine,read_only=True) as w:
        html=w.read("index.html",4*1024**2)[0]
        identity=decode(w.read("IDENTIDADE.json",16*1024)[0])
    need(identity.get("index_sha256")==sha256(html).hexdigest(),"Apple handoff needs a pinned portable game.")
    try:
        files=scaffold("Mossrail", "index.html", {"index.html":html},appid)
    except ValueError as exc:
        fail("MR_PLATFORM_APPLE",str(exc))
    output=BytesIO()
    with ZipFile(output,"w") as bundle:
        for k,v in sorted(files.items()):
            entry=ZipInfo(k)
            entry.compress_type=ZIP_DEFLATED
            entry.external_attr=0o644<<16
            bundle.writestr(entry,v)
    blob=output.getvalue()
    with workspace.file(out) as (folder,name):
        write_new(folder,name,blob,mode=0o644)
    return {"schema":"mossrail.apple-source-receipt/v1","out":out,"sha256":sha256(blob).hexdigest(),
            "entries":sorted(files),"source_game_sha256":identity["index_sha256"],
            "workbench_sdk_observation":apple_sdk_receipt(),
            "native_apple_build_verified":False,"physical_device_verified":False}
