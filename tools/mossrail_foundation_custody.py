"""Prove project-source custody using an editable, cold-reopened native Project Kit."""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import zipfile

from mossrail_cycle_stage import ALLOWED, MAX_BYTES, source_files, valid_dialogue
from mossrail_document import Fault, Workspace, address, decode, encode

SCHEMA = "mossrail.foundation-custody/v1"
PACKAGE_SCHEMA = "mossrail.editable-project-source/v1"
PACKAGE_INDEX = "source-package.json"
CORE_WITNESSES = ("core/run.cpp", "core/scene.cpp", "graphics/renderer.cpp", "cli/main.cpp")


def _require(ok, kind="SCHEMA"):
    if not ok:
        raise Fault("MR_FOUNDATION_CUSTODY_" + kind, "Editable project custody check failed.")


def _sha(raw):
    return sha256(raw).hexdigest()


def _native(engine, folder, *args):
    try:
        p = subprocess.run([str(engine), *map(str, args)], cwd=folder, stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30,
                           env={"PATH": os.defpath, "LANG": "C.UTF-8"})
    except (OSError, subprocess.TimeoutExpired):
        raise Fault("MR_FOUNDATION_CUSTODY_NATIVE", "Native Project Kit validation is unavailable.") from None
    _require(p.returncode == 0, "NATIVE")


def _inventory(files):
    return [{"path": k, "bytes": len(v), "sha256": _sha(v)} for k,v in sorted(files.items())]


def _bundle(files, parent_revision):
    package = {"schema": PACKAGE_SCHEMA, "entry": "project.json", "input": "input.json",
               "parent_source_sha256": parent_revision, "files": _inventory(files)}
    archive = BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as writer:
        for name, raw in sorted({**files, PACKAGE_INDEX: encode(package)}.items()):
            info = zipfile.ZipInfo(name, (1980,1,1,0,0,0))
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            writer.writestr(info, raw, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return archive.getvalue(), package


def _materialize(folder, files):
    folder.mkdir(mode=0o700)
    for name, raw in sorted(files.items()):
        address(name)
        out = folder/name
        out.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with out.open("xb") as stream:
            stream.write(raw)


def _reopen(blob, folder, expected):
    """Read back only the manifest-listed regular entries of our generated archive."""
    allowed = {r["path"]: r for r in expected["files"]}
    with zipfile.ZipFile(BytesIO(blob)) as archive:
        infos = archive.infolist()
        _require(len(infos) == len(allowed)+1 and {i.filename for i in infos} ==
                 allowed.keys() | {PACKAGE_INDEX}, "ARCHIVE")
        _require(decode(archive.read(PACKAGE_INDEX)) == expected, "ARCHIVE")
        restored = {}
        for info in infos:
            if info.filename == PACKAGE_INDEX:
                continue
            row = allowed[info.filename]
            _require(stat.S_ISREG(info.external_attr >> 16) and info.file_size == row["bytes"], "ARCHIVE")
            raw = archive.read(info)
            _require(len(raw) == row["bytes"] and _sha(raw) == row["sha256"], "ARCHIVE")
            restored[info.filename] = raw
    _materialize(folder, restored)
    return restored


def _replay(engine, folder, output, ticks):
    _native(engine, folder, "--project","project.json","--input","input.json",
            "--frames",ticks,"--headless",1,"--out",output)
    path=output/"telemetry.json"
    with path.open("rb") as stream:
        raw=stream.read(16*1024**2+1)
    _require(len(raw)<=16*1024**2, "REPLAY")
    report=decode(raw)
    frames=report.get("frames")
    _require(type(frames) is list and len(frames)==ticks and
             all(type(row) is dict and row.get("frame")==i and type(row.get("goal")) is bool
                 for i,row in enumerate(frames)), "REPLAY")
    return raw,{"frames":ticks,"goal":frames[-1]["goal"],"telemetry_sha256":_sha(raw)}


def build(root, spec):
    """Return the editable source ZIP and scoped verification report; no persistent writes."""
    if not isinstance(root, Workspace):
        with Workspace(root, Path(root)/"build/engine", read_only=True) as ws:
            return build(ws, spec)
    _require(type(spec) is dict and {"source","actor","dialogue"} <= spec.keys() <=
             {"source","actor","dialogue","ticks","include_design"})
    source, target, message = spec["source"], spec["actor"], spec["dialogue"]
    ticks, with_design = spec.get("ticks",200), spec.get("include_design",False)
    _require(type(source) is str and type(target) is str and re.fullmatch(r"[A-Za-z0-9_.:-]{1,64}",target)
             and valid_dialogue(message) and type(ticks) is int and 1<=ticks<=300 and type(with_design) is bool)
    address(source)
    _require(root.native_pin is None and root.native_budget is None, "MANAGED_UNSUPPORTED")
    from mossrail_build_identity import file_identity

    def core_digest():
        pins={path:_sha(root.read(path,1024**2)[0]) for path in CORE_WITNESSES}
        pins["selected-engine"]=file_identity(root.engine)["sha256"]
        return pins

    core_before = core_digest()
    data = source_files(root,source)
    _require(all(name.split("/",1)[0] in ALLOWED or name in ("project.json","input.json")
                 for name in data), "SOURCE")
    if with_design:
        design,_=root.read(f"{source}/game-design.json",256*1024)
        _require(type(decode(design)) is dict and sum(map(len,data.values()))+len(design)<=MAX_BYTES, "SOURCE")
        data["game-design.json"]=design
    original=decode(data["project.json"])
    _require(type(original) is dict and type(original.get("actors")) is list
             and all(type(actor) is dict for actor in original["actors"]), "SOURCE")
    matches=[i for i,a in enumerate(original["actors"]) if a.get("id")==target]
    _require(len(matches)==1 and original["actors"][matches[0]].get("dialogue")!=message,"EDIT")
    after=deepcopy(original)
    after["actors"][matches[0]]["dialogue"]=message
    patch={**data,"project.json":encode(after)}
    parent=_sha(encode(_inventory(data)))
    blob,manifest=_bundle(patch,parent)

    with tempfile.TemporaryDirectory(prefix="mossrail-custody-") as tmp:
        d=Path(tmp)
        before_dir,edit_dir,cold_dir=(d/name for name in ("before","edited","reopened"))
        _materialize(before_dir,data)
        _materialize(edit_dir,patch)
        reopened=_reopen(blob,cold_dir,manifest)
        _require(reopened==patch, "ARCHIVE")
        _native(root.engine,before_dir,"--validate","project.json","--input","input.json")
        native_a,result=_replay(root.engine,edit_dir,d/"edited-proof",ticks)
        native_b,replayed=_replay(root.engine,cold_dir,d/"reopened-proof",ticks)
        _require(native_a==native_b and result==replayed,"REPLAY")

    _require(core_before==core_digest() and all(
        root.read(f"{source}/{name}",MAX_BYTES)[0]==raw for name,raw in data.items()
    ),"CUSTODY")
    unchanged={k for k in data if data[k]==patch[k]}
    _require(unchanged==data.keys()-{"project.json"},"CUSTODY")
    return blob,{"schema":SCHEMA,"original_source_sha256":parent,
                 "edited_project_sha256":_sha(patch["project.json"]),
                 "package":{"kind":"editable-source-zip","bytes":len(blob),"sha256":_sha(blob),
                            "manifest":manifest},
                 "edit":{"artifact":"project.json","actor":target,"field":"dialogue"},
                 "unchanged_source_files":len(unchanged),"originals_unchanged":True,
                 "engine_and_selected_core_sources_unchanged":core_before,
                 "backend":{"backend":"native","validated_original":True,
                            "cold_replay_byte_identical":True,**result},
                 "scope":"source-only-no-runtime-no-deployment"}


def run(root, spec):
    return build(root,spec)[1]
