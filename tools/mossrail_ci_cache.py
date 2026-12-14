"""Exact-key native build cache. Integrity failures miss; staging never hardlinks."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat

from asset_inventory import InventoryError,file_fd,project_root
from mossrail_asset_cache import Cache,MAX_DECODED
from mossrail_build_artifacts import inspect_bytes
from mossrail_document import Fault,write_new

SCHEMA="mossrail.ci-cache/v1"
FIELDS={"profile","toolchain_sha256","source_sha256","recipe_sha256"}


def key(identity):
    if not (type(identity) is dict and set(identity)==FIELDS and type(identity["profile"]) is str and
            re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}",identity["profile"]) and
            all(type(identity[k]) is str and re.fullmatch(r"[a-f0-9]{64}",identity[k]) for k in FIELDS-{"profile"})):
        raise Fault("MR_CI_CACHE_IDENTITY","Expected exact CI profile, toolchain, source and recipe pins.")
    return sha256(json.dumps({"schema":SCHEMA,**identity},sort_keys=True,separators=(",",":")).encode()).hexdigest()


def _path(value):
    path=Path(value)
    if not path.is_absolute() or ".." in path.parts or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}",path.name):
        raise Fault("MR_CI_CACHE_PATH","Expected a safe explicit absolute artifact filename.")
    return path


def _native(raw):
    detail=inspect_bytes(raw)
    if detail["format"]!="elf" or detail["elf_type"] not in (2,3):
        raise Fault("MR_CI_CACHE_FORMAT","CI native cache only accepts ELF executables.")
    return detail


def _base(identity,raw):
    actual=_native(raw)
    return {"schema":SCHEMA,"identity":identity,"sha256":actual["sha256"],"bytes":actual["bytes"]}


def store(cache_root,identity,source):
    k=key(identity)
    try:
        path=_path(source)
        with project_root(path.parent) as folder, file_fd(folder,path.name) as (fd,info):
            if not 0<info.st_size<=MAX_DECODED or not info.st_mode&stat.S_IXUSR:
                return {"status":"miss","key":k,"reason":"unavailable"}
            with os.fdopen(os.dup(fd),"rb") as reader:
                raw=reader.read(info.st_size+1)
            if len(raw)!=info.st_size:
                return {"status":"miss","key":k,"reason":"unavailable"}
        meta=_base(identity,raw)
        with Cache(cache_root) as cache:
            first=cache.put(k,{"artifacts":{"engine":raw},"meta":meta})
        return {"status":"stored" if first else "present","key":k,"sha256":meta["sha256"],"bytes":meta["bytes"]}
    except (OSError,InventoryError,Fault,TypeError,ValueError):
        return {"status":"miss","key":k,"reason":"unavailable"}


def restore(cache_root,identity,destination):
    k=key(identity)
    try:
        path=_path(destination)
        with Cache(cache_root) as cache:
            result=cache.get(k)
        if result is None:
            return {"status":"miss","key":k,"reason":"absent"}
        if set(result["artifacts"])!={"engine"}:
            return {"status":"miss","key":k,"reason":"invalid"}
        raw=result["artifacts"]["engine"]
        meta=_base(identity,raw)
        if meta!=result["meta"]:
            return {"status":"miss","key":k,"reason":"invalid"}
        with project_root(path.parent) as folder:
            st=os.fstat(folder)
            if st.st_uid!=os.geteuid() or stat.S_IMODE(st.st_mode)!=0o700:
                return {"status":"miss","key":k,"reason":"target-not-private"}
            write_new(folder,path.name,raw,mode=0o700)
        return {"status":"hit","key":k,"sha256":meta["sha256"],"bytes":meta["bytes"]}
    except FileExistsError:
        return {"status":"miss","key":k,"reason":"target-exists"}
    except (OSError,InventoryError,Fault,TypeError,ValueError):
        return {"status":"miss","key":k,"reason":"unavailable"}
