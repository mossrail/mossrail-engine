"""Fixed read-only CLI adapters and precise handoffs to artifact-producing tools."""
from copy import deepcopy
import math
import os
from pathlib import Path
import re
import selectors
import subprocess
import tempfile
import time

from mossrail_document import Fault, address, decode, encode

CATALOG = "mossrail.tool-catalog/v1"
SCHEMA = "mossrail.tool-schema/v1"
RESULT = "mossrail.tool-result/v1"
MAX_SOURCE = 4 * 1024 * 1024
MAX_NATIVE_OUTPUT = 1024 * 1024
NATIVE_SECONDS = 8
MAX_UI_FILES = 51
MAX_UI_PIXELS = 4 * 1024 * 1024
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
P = {"type":"string","description":"Relative workspace file; no absolute, parent, symlink or hardlink path."}
UINT = lambda maximum: {"type":"integer","minimum":0,"maximum":maximum}


def request_schema(props, required):
    return {"type":"object","properties":props,"required":list(required),"additionalProperties":False}


PATH = request_schema({"path":P}, ("path",))
SIZE = {"type":"array","minItems":2,"maxItems":2,"items":{"type":"integer","minimum":1,"maximum":1920}}
FILTERS = ["sprite","motion","collider2d"]
TOOLS = {
    "asset.png.inspect":("asset","Inspect PNG container metadata and source digest, not decoded pixels.",
        "mossrail context gather --plan PLAN (import-audit kind png)", "docs/FRONTEIRAS-IMPORTACAO.md",PATH),
    "material.grade.validate":("material","Validate normalized material grade parameters without applying them.",
        "mossrail art-direction render --profile PROFILE --preset PRESET --out NEW_DIR",
        "docs/DIRECAO-ARTISTICA.md",request_schema({"outputs":request_schema({
            "strength_ppm":UINT(1000000),"saturation_pct":UINT(200),"contrast_pct":UINT(200),
            "r":UINT(255),"g":UINT(255),"b":UINT(255)},("strength_ppm","saturation_pct","contrast_pct","r","g","b"))},
            ("outputs",))),
    "shader.check":("shader","Compile/link a local GLSL pair through the dedicated preflight.",
        "python3 tools/mossrail_shader_quality.py --root WORKSPACE --vertex VERTEX.glsl --fragment FRAGMENT.glsl","docs/SHADER-QUALITY.md",None),
    "animation.pose.inspect":("animation","Sample one real native 3D pose clip in scratch.",
        "engine pose3d sample --in CLIP.json --time SECONDS","docs/AGENT-SURFACE.md",
        request_schema({"path":P,"time":{"type":"number","minimum":0,"maximum":86400}},("path","time"))),
    "physics.query":("physics","Run bounded native collision and overlap queries; no simulation writes.",
        "engine physics-query QUERY.json","docs/SCENE-PHYSICS-PREVIEW.md",PATH),
    "audio.score.validate":("audio","Validate a project with its authored music and sound dependencies.",
        "engine --validate PROJECT","docs/generated/CLI-REFERENCE.md",None),
    "ui.inspect":("ui","Inspect one native UI view with declared, staged font/PNG dependencies.",
        'engine ui inspect --in INTERFACE.json --view VIEW --size "[W,H]" --json',
        "docs/CONTRATOS-INTERFACE.md",request_schema({"path":P,"view":{"type":"string","pattern":NAME.pattern},
            "size":SIZE},("path","view","size"))),
    "input.script.validate":("input","Validate the bounded native input-event contract without running the game.",
        "engine --validate PROJECT --input INPUT.json","docs/REPLAY-WORKFLOW.md",PATH),
    "terrain.blockout.validate":("terrain","Assemble a technical blockout topology; write no staged terrain.",
        "mossrail level blockout --spec SPEC.json","docs/LEVEL-BLOCKOUT.md",PATH),
    "navigation.path":("navigation","Run the native A* route checker on a staged JSON grid.",
        "engine navigation path GRID.json","docs/LEVEL-DESIGN-CHECK.md",PATH),
    "script.graph.validate":("script","Inspect an actual typed declarative visual graph without executing events.",
        "mossrail visual-script inspect GRAPH.json","docs/VISUAL-SCRIPT.md",PATH),
    "entity.scene.inspect":("entity","Resolve an actual native scene graph and summarize entities.",
        "mossrail inspect SCENE.json","docs/AGENT-SURFACE.md",PATH),
    "component.scene.query":("component","Select typed component fields from an actual native scene.",
        "mossrail query SCENE.json --has COMPONENT","docs/COMPACT-SCENE-QUERY.md",
        request_schema({"path":P,"has":{"enum":FILTERS},"limit":{"type":"integer","minimum":1,"maximum":100}},
                       ("path","has"))),
    "test.trace.validate":("test","Validate a bounded native telemetry envelope and report observed counts.",
        "python3 tools/gameplay_check.py --trace TRACE.json --rules RULES.json",
        "docs/GAMEPLAY-CHECK.md",PATH),
    "simulate.gameplay":("simulate","Run the opt-in native framework on a trusted project.",
        "engine gameplay-framework run PROFILE.json --project PROJECT --frames N [--input INPUT]",
        "docs/generated/CLI-REFERENCE.md",None),
    "capture.feedback":("capture","Persist selected native screenshots and technical overlays to a new directory.",
        "mossrail feedback capture --project PROJECT --input INPUT --frames TICKS --out NEW_DIR",
        "docs/FEEDBACK-VISUAL.md",None),
    "profile.metrics":("profile","Aggregate explicit measured event rows without inventing resource timings.",
        "mossrail metrics report --events EVENTS.json","docs/METRICAS-DE-PRODUCAO.md",PATH),
    "build.cycle":("build","Review a complete local production cycle, then export with the exact reviewed digest.",
        "mossrail cycle review --recipe RECIPE; mossrail cycle export --recipe RECIPE --out NEW_ARCHIVE --approve-sha SHA256",
        "docs/CICLO-DE-PRODUCAO.md",None),
    "export.replay":("export","Explicitly write a privacy-minimized replay into a new local output.",
        "mossrail replay share --input INPUT --frames FRAMES --out NEW_SHARE",
        "docs/REPLAY-SHARE.md",None),
    "package.portable":("package","Compile and package a trusted project for local WebAssembly; requires a WASI toolchain.",
        "python3 tools/build_portable_runtime.py PROJECT --wasi-sysroot SYSROOT --out NEW_DIR",
        "docs/GUIAS-AGENTES.md",None),
}
WRITING_DELEGATES = {"capture.feedback","build.cycle","export.replay","package.portable"}


def need(ok, message, code="MR_TOOL_SCHEMA"):
    if not ok:
        raise Fault(code,message)


def details(name):
    need(type(name) is str and name in TOOLS,"Unknown Mossrail tool name.","MR_TOOL_UNKNOWN")
    family,summary,entrypoint,documentation,expected = TOOLS[name]
    return {"name":name,"family":family,"summary":summary,"mode":"runnable" if expected else "delegate",
            "effects":"explicit-local-write" if name in WRITING_DELEGATES else "read-only",
            "entrypoint":entrypoint,"documentation":documentation}


def catalog():
    return {"schema":CATALOG,"tools":[details(name) for name in sorted(TOOLS)]}


def schema(name):
    return {"schema":SCHEMA,**details(name),"request":deepcopy(TOOLS[name][-1])}


def validate(value, contract):
    typ = contract.get("type")
    if "enum" in contract:
        need(value in contract["enum"],"Value is not in the tool's supported option set.")
    if typ=="object":
        props = contract["properties"]
        need(type(value) is dict and set(contract["required"]) <= value.keys() <= props.keys(),
             "Unexpected or missing tool request fields.")
        for field,item in value.items():
            validate(item,props[field])
    elif typ=="array":
        need(type(value) is list and contract["minItems"] <= len(value) <= contract["maxItems"],
             "Unexpected tool request array shape.")
        for item in value:
            validate(item,contract["items"])
    elif typ=="string":
        need(type(value) is str and 1 <= len(value) <= 512,"Expected bounded tool request text.")
        if "pattern" in contract:
            need(re.fullmatch(contract["pattern"],value) is not None,"Invalid tool identifier.")
    elif typ in ("integer","number"):
        need((type(value) is int or typ=="number" and type(value) is float and math.isfinite(value))
             and contract["minimum"] <= value <= contract["maximum"],"Tool number is outside its supported bounds.")


def checked_path(path):
    address(path)
    return path


def document(workspace,path,cap=MAX_SOURCE):
    raw,_ = workspace.read(checked_path(path),cap)
    return raw,decode(raw)


def native(workspace,tokens,directory):
    need(getattr(workspace,"native_pin",None) is None and getattr(workspace,"native_budget",None) is None,
         "This adapter cannot bypass a managed native executor; use its authorized entrypoint.","MR_TOOL_NATIVE")
    deadline = time.monotonic()+NATIVE_SECONDS
    try:
        with subprocess.Popen([str(workspace.engine),*tokens],cwd=directory,stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as process:
            try:
                stdout = bytearray()
                with selectors.DefaultSelector() as selector:
                    selector.register(process.stdout,selectors.EVENT_READ)
                    while True:
                        remaining = deadline-time.monotonic()
                        if remaining <= 0 or not selector.select(remaining):
                            raise Fault("MR_TOOL_TIMEOUT","Native read-only adapter exceeded its time budget.")
                        block = os.read(process.stdout.fileno(),min(65536,MAX_NATIVE_OUTPUT+1-len(stdout)))
                        if not block:
                            break
                        stdout.extend(block)
                        need(len(stdout)<=MAX_NATIVE_OUTPUT,"Native output exceeds its byte budget.","MR_TOOL_LIMIT")
                wait = max(0,deadline-time.monotonic())
                need(process.wait(timeout=wait)==0,"Native adapter rejected its staged input.","MR_TOOL_NATIVE")
                try:
                    result = decode(bytes(stdout))
                except Fault:
                    raise Fault("MR_TOOL_NATIVE","Native adapter did not return valid JSON.") from None
                need(type(result) is dict,"Expected a native JSON object.","MR_TOOL_NATIVE")
                return result
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
    except subprocess.TimeoutExpired:
        raise Fault("MR_TOOL_TIMEOUT","Native read-only adapter exceeded its time budget.") from None
    except OSError:
        raise Fault("MR_TOOL_NATIVE","Could not launch the trusted local native engine.") from None


def load_ui(workspace,path,root):
    from mossrail_import_boundary import typed_envelope
    used = {}
    total = pixels = 0

    def stage(relative,fmt):
        nonlocal total,pixels
        relative = checked_path(relative)
        if relative in used:
            need(used[relative][0]==fmt,"One UI dependency has incompatible declared types.")
            return used[relative][1]
        need(len(used)<MAX_UI_FILES,"Too many UI dependencies.","MR_TOOL_LIMIT")
        raw,_ = workspace.read(relative,min(MAX_SOURCE,MAX_SOURCE-total))
        total += len(raw)
        if fmt=="json":
            data = decode(raw)
            need(type(data)is dict,"UI declarations must be JSON objects.")
        else:
            try:
                data = typed_envelope(raw,"png")["summary"]
            except ValueError:
                raise Fault("MR_TOOL_SCHEMA","Invalid UI PNG dependency.") from None
            pixels += data["width"]*data["height"]
            need(pixels<=MAX_UI_PIXELS,"UI dependency pixel limit exceeded.","MR_TOOL_LIMIT")
        destination = root.joinpath(*address(relative))
        destination.parent.mkdir(parents=True,exist_ok=True)
        destination.write_bytes(raw)
        used[relative]=(fmt,data)
        return data

    def dependency(file,ref):
        checked_path(ref)
        parent = file.rpartition("/")[0]
        return f"{parent}/{ref}" if parent else ref

    interface = stage(path,"json")
    font = dependency(path,interface.get("font"))
    font_doc = stage(font,"json")
    stage(dependency(font,font_doc.get("atlas")),"png")
    images,skins=interface.get("images",{}),interface.get("skins",{})
    need(type(images)is dict and len(images)<=32 and type(skins)is dict and len(skins)<=16,
         "Invalid native UI resource inventory.")
    for ref in images.values():
        stage(dependency(path,ref),"png")
    for row in skins.values():
        need(type(row)is dict,"Invalid native UI skin.")
        stage(dependency(path,row.get("file")),"png")


def inspect_input(doc):
    keys = ("left","right","up","down","jump","interact")
    need(type(doc)is dict and doc.keys()=={"events"} and type(doc["events"])is list and len(doc["events"])<=4096,
         "Expected an input manifest of at most 4096 events.")
    prior = None
    for row in doc["events"]:
        need(type(row)is dict and row.keys()=={"frame","keys"} and type(row["frame"])is int
             and 0<=row["frame"]<=1_000_000 and (prior is None or row["frame"]>prior)
             and type(row["keys"])is list and len(row["keys"])<=len(keys)
             and all(type(key)is str and key in keys for key in row["keys"])
             and len(set(row["keys"]))==len(row["keys"]),"Invalid ordered native input event.")
        prior=row["frame"]
    return {"event_count":len(doc["events"]),"last_frame":prior}


def run(name, request, workspace):
    row = details(name)
    expected = TOOLS[name][-1]
    if not expected:
        raise Fault("MR_TOOL_DELEGATE","Use the dedicated entrypoint; no artifact was created.",
                    entrypoint=row["entrypoint"],documentation=row["documentation"])
    validate(request,expected)
    path = checked_path(request["path"]) if "path" in request else None
    if name=="material.grade.validate":
        from mossrail_visual_profile_scene import material_rules
        result = material_rules(request["outputs"])
    elif name=="asset.png.inspect":
        from mossrail_import_boundary import MAX_ARTIFACT_BYTES,typed_envelope
        need(path.lower().endswith(".png"),"Asset inspector expects an exact .png path.")
        raw,_ = workspace.read(path,MAX_ARTIFACT_BYTES)
        try:
            result = typed_envelope(raw,"png")
        except ValueError:
            raise Fault("MR_TOOL_SCHEMA","Invalid or oversized PNG asset.") from None
    elif name=="entity.scene.inspect":
        result = workspace.inspect(path)
    elif name=="component.scene.query":
        kind=request["has"]
        selected={"sprite":["has_sprite"],"motion":["has_motion"],
                  "collider2d":["collider2d","collider2d_world"]}[kind]
        result = workspace.query(path,has=kind,fields=["id","parent",*selected],
                                 limit=request.get("limit",30))
    elif name=="profile.metrics":
        from mossrail_metrics import report
        result = report(workspace,path)
    elif name in ("terrain.blockout.validate","test.trace.validate","script.graph.validate","input.script.validate"):
        _,doc = document(workspace,path)
        if name=="terrain.blockout.validate":
            from mossrail_level_blockout_grid import assemble
            result = assemble(doc)
        elif name=="input.script.validate":
            result = inspect_input(doc)
        elif name=="test.trace.validate":
            from gameplay_check import Invalid,trace_frames
            try:
                frames,_ = trace_frames(doc)
            except Invalid:
                raise Fault("MR_TOOL_SCHEMA","Invalid native telemetry frame series.") from None
            result = {"frame_count":len(frames),"goal":frames[-1]["goal"]}
        else:
            from mossrail_visual_script import Graph,GraphError
            try:
                result = Graph(doc).inspect()
            except GraphError as exc:
                raise Fault(exc.diagnostic["code"],exc.diagnostic["message"]) from None
    else:
        with tempfile.TemporaryDirectory(prefix="mossrail-tool-") as temp:
            root=Path(temp)
            if name=="ui.inspect":
                load_ui(workspace,path,root)
                argv=["ui","inspect","--in",path,"--view",request["view"],"--size",
                      encode(request["size"]).decode().strip(),"--json"]
            else:
                raw,doc = document(workspace,path)
                need(type(doc)is dict,"Expected a native JSON input object.")
                (root/"input.json").write_bytes(raw)
                argv={"physics.query":["physics-query","input.json"],
                      "navigation.path":["navigation","path","input.json"],
                      "animation.pose.inspect":["pose3d","sample","--in","input.json","--time",
                                                str(request.get("time",0))]}[name]
            result=native(workspace,argv,root)
    payload = {"schema":RESULT,"tool":name,"result":result}
    need(len(encode(payload))<=MAX_NATIVE_OUTPUT,"Tool result exceeds its byte budget.","MR_TOOL_LIMIT")
    return payload
