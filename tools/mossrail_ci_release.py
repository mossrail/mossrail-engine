"""Create and verify a deterministic, local-only CI release bundle."""
from hashlib import sha256
import gzip
from io import BytesIO
from pathlib import Path
import re
import tarfile
import zlib

from asset_inventory import PRIVATE_NAMES, PRIVATE_SUFFIXES
from mossrail_document import Fault, Workspace, address, decode, write_new
from source_release import RELEASE_ROOT

SCHEMA = "mossrail.ci-release/v1"
MAX_ARTIFACTS = 16
MAX_FILE = 64 * 1024**2
MAX_TOTAL = 128 * 1024**2
MAX_ARCHIVE = MAX_TOTAL + 2 * 1024**2
MAX_SOURCE_TAR = 256 * 1024**2
MAX_SOURCE_FILES = 8192
MAX_CHANGELOG = 128 * 1024
_VERSION = re.compile(r"(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}"
                      r"(?:-[-0-9A-Za-z]+(?:\.[-0-9A-Za-z]+)*)?(?:\+[-0-9A-Za-z]+(?:\.[-0-9A-Za-z]+)*)?")
_PIN = re.compile(r"[0-9a-f]{64}")
_COMMIT = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}")


def _need(ok, code="SCHEMA"):
    if not ok:
        raise Fault("MR_CI_RELEASE_" + code, "Invalid release declaration, artifact, or integrity evidence.")


def _sha(raw):
    return sha256(raw).hexdigest()


def _wire(doc):
    import json
    return json.dumps(doc,ensure_ascii=True,sort_keys=True,allow_nan=False,
                      separators=(",",":")).encode("ascii")+b"\n"


def _version(value):
    _need(type(value) is str and len(value)<=64 and _VERSION.fullmatch(value))
    # SemVer disallows zero-padded numeric identifiers in the prerelease.
    version_without_build=value.split("+",1)[0]
    if "-" in version_without_build:
        tail=version_without_build.split("-",1)[1]
        _need(all(not (x.isdigit() and len(x)>1 and x.startswith("0")) for x in tail.split(".")))
    return "mossrail-"+value


def _artifact_name(value):
    return type(value) is str and _NAME.fullmatch(value) and not value.endswith(".")


def _pin(value):
    return type(value) is str and _PIN.fullmatch(value)


def _reference(row, fields):
    _need(type(row) is dict and row.keys()==fields|{"path","sha256"} and _pin(row["sha256"]))
    address(row["path"])
    parts=Path(row["path"]).parts
    _need(not any(p.casefold() in PRIVATE_NAMES or Path(p).suffix.lower() in PRIVATE_SUFFIXES
                  for p in parts))


def _read(workspace, ref, maximum):
    _need(maximum>0,"LIMIT")
    raw,_=workspace.read(ref["path"],maximum)
    _need(len(raw)>0 and ref["sha256"]==_sha(raw),"PIN")
    return raw


def _changelog(raw):
    try:
        text=raw.decode("utf-8")
    except UnicodeError:
        raise Fault("MR_CI_RELEASE_CHANGELOG", "Changelog must be UTF-8 text.") from None
    _need(0<len(raw)<=MAX_CHANGELOG and text.strip() and
          not any(ord(c)<32 and c not in "\n\r\t" or 127<=ord(c)<=159 for c in text),"CHANGELOG")


def _inflate(blob, maximum):
    _need(type(blob) is bytes and len(blob)>0,"ARCHIVE")
    try:
        g=zlib.decompressobj(31)
        raw=g.decompress(blob,maximum+1)
        _need(g.eof and not g.unused_data and len(raw)<=maximum,"ARCHIVE")
        return raw
    except zlib.error:
        raise Fault("MR_CI_RELEASE_ARCHIVE", "Invalid or excessive gzip artifact.") from None


def _source_name(path):
    parts=path.split("/")
    _need(len(path)<=512 and 1<=len(parts)<=24 and all(
        p not in ("",".","..") and "\\" not in p and ":" not in p and
        all(ord(c)>=32 and ord(c)!=127 for c in p) and p.casefold() not in PRIVATE_NAMES and
        Path(p).suffix.lower() not in PRIVATE_SUFFIXES for p in parts),"SOURCE")


def _source(raw):
    """Validate the byte and entry index written by the existing source_release tool."""
    packed=_inflate(raw,MAX_SOURCE_TAR)
    index_name="OFICINA-MANIFEST.sha256"
    prefix=RELEASE_ROOT+"/"
    manifest=None
    entries={}
    tail=0
    try:
        with tarfile.open(mode="r:",fileobj=BytesIO(packed)) as nested:
            for item in nested:
                _need(item.type==tarfile.REGTYPE and item.name.startswith(prefix) and
                      0<=item.size<=MAX_FILE and len(entries)<MAX_SOURCE_FILES,"SOURCE")
                name=item.name.removeprefix(prefix)
                _source_name(name)
                _need(name not in entries and (name!=index_name or manifest is None),"SOURCE")
                file=nested.extractfile(item)
                _need(file is not None,"SOURCE")
                with file:
                    if name==index_name:
                        _need(item.size<=2*1024**2,"SOURCE")
                        manifest=file.read()
                    else:
                        digest=sha256()
                        while chunk:=file.read(256*1024):
                            digest.update(chunk)
                        entries[name]=digest.hexdigest()
                tail=max(tail,item.offset_data+((item.size+511)//512)*512)
    except (tarfile.TarError,OSError,EOFError,ValueError):
        raise Fault("MR_CI_RELEASE_SOURCE", "Source release tar could not be validated.") from None
    _need(tail>0 and not any(memoryview(packed)[tail:]) and manifest is not None and bool(entries),"SOURCE")
    listed={}
    try:
        for line in manifest.decode("utf-8").splitlines():
            digest,sep,name=line.partition("  ")
            _need(sep and _pin(digest) and name not in listed,"SOURCE")
            listed[name]=digest
    except UnicodeError:
        raise Fault("MR_CI_RELEASE_SOURCE", "Source release manifest must be UTF-8.") from None
    _need(listed==entries,"SOURCE")
    return "source-release-tar-gzip"


def _format(kind, raw):
    if kind=="source":
        return _source(raw)
    _need(kind=="binary","ARTIFACT")
    if len(raw)>=52 and raw[:4]==b"\x7fELF" and raw[4] in (1,2) and raw[5] in (1,2) and raw[6]==1:
        return "elf"
    if raw.startswith(b"\0asm\x01\0\0\0") and len(raw)>8:
        return "wasm"
    if len(raw)>=64 and raw.startswith(b"MZ"):
        pos=int.from_bytes(raw[60:64],"little")
        if 64<=pos<=len(raw)-24 and raw[pos:pos+4]==b"PE\0\0":
            return "pe"
    if len(raw)>=28 and raw[:4] in (b"\xfe\xed\xfa\xce",b"\xce\xfa\xed\xfe",b"\xfe\xed\xfa\xcf",b"\xcf\xfa\xed\xfe"):
        return "mach-o"
    raise Fault("MR_CI_RELEASE_ARTIFACT", "No recognized binary signature; artifact was not executed.")


def _sums(files):
    return "".join(f"{_sha(raw)}  {name}\n" for name,raw in sorted(files.items())).encode("ascii")


def _archive(prefix, files, executable):
    packed=BytesIO()
    with gzip.GzipFile(fileobj=packed,mode="wb",filename="",mtime=0,compresslevel=9) as compression:
        with tarfile.open(mode="w|",fileobj=compression,format=tarfile.USTAR_FORMAT) as tar:
            for name,raw in sorted(files.items()):
                row=tarfile.TarInfo(prefix+"/"+name)
                row.size=len(raw)
                row.mode=0o755 if name in executable else 0o644
                tar.addfile(row,BytesIO(raw))
    return packed.getvalue()


def package(workspace,out,spec):
    """Use pinned existing artifact bytes and exclusively create a local release archive."""
    if not isinstance(workspace,Workspace):
        with Workspace(workspace,Path(workspace)/"build/engine",read_only=False) as ws:
            return package(ws,out,spec)
    _need(not workspace.read_only, "READ_ONLY")
    _need(type(out) is str and out.endswith(".tar.gz"))
    address(out)
    _need(type(spec) is dict and {"version","changelog","artifacts"}<=spec.keys()<=
          {"version","changelog","artifacts","commit"})
    version, changelog, inputs=(spec[k] for k in ("version","changelog","artifacts"))
    prefix=_version(version)
    _reference(changelog,set())
    _need(changelog["path"].lower().endswith((".txt",".md")),"CHANGELOG")
    _need("commit" not in spec or type(spec["commit"]) is str and _COMMIT.fullmatch(spec["commit"]))
    _need(type(inputs) is list and 1<=len(inputs)<=MAX_ARTIFACTS)
    seen=set()
    for item in inputs:
        _reference(item,{"name","kind"})
        _need(_artifact_name(item["name"]) and item["kind"] in ("source","binary") and
              item["name"].casefold() not in seen,"ARTIFACT")
        seen.add(item["name"].casefold())
    text=_read(workspace,changelog,MAX_CHANGELOG)
    _changelog(text)
    files={"CHANGELOG.md":text}
    manifest={"schema":SCHEMA,"version":version,"changelog":{
              "path":"CHANGELOG.md","bytes":len(text),"sha256":_sha(text)},"artifacts":[]}
    if "commit" in spec: manifest["declared_source_commit"]=spec["commit"]
    total=0
    for item in sorted(inputs,key=lambda ref:ref["name"]):
        raw=_read(workspace,item,min(MAX_FILE,MAX_TOTAL-total))
        total+=len(raw)
        name="artifacts/"+item["name"]
        format_=_format(item["kind"],raw)
        files[name]=raw
        manifest["artifacts"].append({"path":name,"kind":item["kind"],"format":format_,
                                      "bytes":len(raw),"sha256":_sha(raw)})
    files["release.json"]=_wire(manifest)
    files["SHA256SUMS"]=_sums(files)
    executable={item["path"] for item in manifest["artifacts"] if item["kind"]=="binary"}
    result=_archive(prefix,files,executable)
    _need(len(result)<=MAX_ARCHIVE,"LIMIT")
    try:
        with workspace.file(out) as (fd,name):
            write_new(fd,name,result,mode=0o644)
    except FileExistsError:
        raise Fault("MR_CI_RELEASE_EXISTS", "Requested release path already exists; nothing replaced.") from None
    except OSError:
        raise Fault("MR_CI_RELEASE_OUTPUT", "Could not create the requested local release file.") from None
    return {"schema":"mossrail.ci-release-receipt/v1","version":version,"path":out,
            "sha256":_sha(result),"bytes":len(result),"manifest":manifest,"published":False}


def verify(workspace,path,expected_sha256=None):
    """Verify a pinned outer archive, nested source index and every member; never extract or run it."""
    if not isinstance(workspace,Workspace):
        with Workspace(workspace,Path(workspace)/"build/engine",read_only=True) as ws:
            return verify(ws,path,expected_sha256)
    _need(type(path) is str and path.endswith(".tar.gz") and
          (expected_sha256 is None or _pin(expected_sha256)))
    blob,_=workspace.read(path,MAX_ARCHIVE)
    digest=_sha(blob)
    _need(expected_sha256 is None or digest==expected_sha256,"PIN")
    packed=_inflate(blob,MAX_ARCHIVE)
    files={}
    executable=set()
    prefix=None
    tail=0
    try:
        with tarfile.open(mode="r:",fileobj=BytesIO(packed)) as tar:
            for row in tar:
                root,sep,name=row.name.partition("/")
                _need(sep and (prefix is None or root==prefix) and row.type==tarfile.REGTYPE and
                      not row.pax_headers and row.mode in (0o644,0o755) and not row.mtime and not row.uid and not row.gid and
                      len(files)<MAX_ARTIFACTS+3 and name not in files and 0<row.size<=MAX_FILE and
                      (name in ("CHANGELOG.md","release.json","SHA256SUMS") or
                       name.startswith("artifacts/") and _artifact_name(name.removeprefix("artifacts/"))),"ARCHIVE")
                if row.mode==0o755: executable.add(name)
                prefix=root
                file=tar.extractfile(row)
                _need(file is not None,"ARCHIVE")
                with file: files[name]=file.read()
                tail=row.offset_data+((row.size+511)//512)*512
    except (tarfile.TarError,OSError,EOFError,ValueError):
        raise Fault("MR_CI_RELEASE_ARCHIVE", "Local release archive could not be read.") from None
    _need(tail>0 and not any(memoryview(packed)[tail:]) and
          {"release.json","SHA256SUMS","CHANGELOG.md"}<=files.keys(),"ARCHIVE")
    _need(files.pop("SHA256SUMS")==_sums(files),"CHECKSUM")
    declaration=files.pop("release.json")
    manifest=decode(declaration)
    _need(type(manifest) is dict and manifest.keys() in ({"schema","version","changelog","artifacts"},
          {"schema","version","changelog","artifacts","declared_source_commit"}) and manifest["schema"]==SCHEMA and
          prefix==_version(manifest["version"]) and _wire(manifest)==declaration,"MANIFEST")
    _need("declared_source_commit" not in manifest or type(manifest["declared_source_commit"]) is str and
          _COMMIT.fullmatch(manifest["declared_source_commit"]),"MANIFEST")
    changelog=files.pop("CHANGELOG.md")
    _changelog(changelog)
    expected={"path":"CHANGELOG.md","bytes":len(changelog),"sha256":_sha(changelog)}
    _need(manifest["changelog"]==expected and type(manifest["artifacts"]) is list and
          1<=len(manifest["artifacts"])==len(files)<=MAX_ARTIFACTS and
          sum(map(len,files.values()))<=MAX_TOTAL,"MANIFEST")
    seen=[]
    for row in manifest["artifacts"]:
        _need(type(row) is dict and row.keys()=={"path","kind","format","bytes","sha256"} and
              type(row["path"]) is str and row["path"] in files,"MANIFEST")
        name=row["path"]
        raw=files[name]
        _need(row["bytes"]==len(raw) and row["sha256"]==_sha(raw) and
              row["format"]==_format(row["kind"],raw),"MANIFEST")
        seen.append(name)
    _need(seen==sorted(files) and len({n.casefold() for n in seen})==len(seen) and
          executable=={row["path"] for row in manifest["artifacts"] if row["kind"]=="binary"},"MANIFEST")
    return {"schema":"mossrail.ci-release-verification/v1","version":manifest["version"],
            "path":path,"sha256":digest,"bytes":len(blob),"manifest":manifest,
            "verified":True,"published":False}
