"""Validate and order inert, revision-pinned local asset build plans."""
from heapq import heapify, heappop, heappush
from pathlib import PurePosixPath
import re
import unicodedata

from mossrail_document import Fault, address

SCHEMA="mossrail.asset-build/v1"
PLATFORMS={"desktop","web","android","server"}
KINDS={"image","media","data","model"}
ORIGINS={"authored","generated","licensed","user-supplied","derived"}
PROFILE={"platform","max_image_edge","thumb_edge","compression","audio_rate"}
ROW={"id","path","sha256","kind","deps","license","origin","author"}
ID=re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,63}")
PIN=re.compile(r"[0-9a-f]{64}")
LICENSE=re.compile(r"[A-Za-z0-9(][A-Za-z0-9.()+ :_-]{0,159}")
FORMAT=re.compile(r"[a-z0-9]{1,8}")
ALIASES={"jpeg":"jpg","tif":"tiff","yml":"yaml"}

def need(ok,message):
    if not ok:
        raise Fault("MR_ASSET_PLAN",message)

def integer(value,lo,hi):
    return type(value) is int and lo<=value<=hi

def matches(regex,value):
    return type(value) is str and regex.fullmatch(value) is not None

def text(value):
    return (type(value) is str and value==value.strip() and 1<=len(value)<=128
            and all(c.isprintable() for c in value) and len(value.encode("utf-8"))<=256)

def validate(raw, *, max_entries=64):
    """Return detached v1 data, dependency-first with lexical tie breaking."""
    need(type(raw) is dict and raw.keys()=={"schema","profile","assets"} and raw["schema"]==SCHEMA,
         "Expected the exact asset build v1 envelope.")
    profile=raw["profile"]
    need(type(profile) is dict and profile.keys()==PROFILE and type(profile["platform"]) is str
         and profile["platform"] in PLATFORMS and integer(profile["max_image_edge"],1,4096)
         and integer(profile["thumb_edge"],16,256) and integer(profile["compression"],0,9)
         and integer(profile["audio_rate"],8000,48000),"Expected a bounded asset profile.")
    assets=raw["assets"]
    need(integer(max_entries,1,512) and type(assets) is list and 1<=len(assets)<=max_entries,"Asset count exceeds the bounded profile.")
    rows,paths={},set()
    for row in assets:
        need(type(row) is dict and ROW<=row.keys()<=ROW|{"format"} and matches(ID,row["id"])
             and row["id"] not in rows and matches(PIN,row["sha256"]) and type(row["kind"]) is str
             and row["kind"] in KINDS and type(row["origin"]) is str and row["origin"] in ORIGINS
             and matches(LICENSE,row["license"]) and row["license"]==row["license"].strip() and text(row["author"]),
             "Invalid asset identity, pin, kind or provenance declaration.")
        need(type(row["path"]) is str,"Expected a workspace-relative asset path.")
        try:
            address(row["path"])
        except Fault:
            raise Fault("MR_ASSET_PLAN","Expected a workspace-relative asset path.") from None
        alias=unicodedata.normalize("NFC",row["path"]).casefold()
        need(alias not in paths,"Asset paths must be distinct across target filesystems.")
        paths.add(alias)
        if "format" in row:
            fmt=row["format"]
            suffix=PurePosixPath(row["path"]).suffix.casefold()[1:]
            need(matches(FORMAT,fmt) and ALIASES.get(fmt,fmt)==ALIASES.get(suffix,suffix),
                 "Explicit format must match the source suffix.")
        deps=row["deps"]
        need(type(deps) is list and len(deps)<=63 and all(matches(ID,k) for k in deps)
             and len(set(deps))==len(deps),"Expected unique dependency IDs.")
        rows[row["id"]]={**row,"deps":sorted(deps)}

    counts,children={}, {key:[] for key in rows}
    for key,row in rows.items():
        deps=row["deps"]
        need(all(dep in rows for dep in deps),"Asset dependency was not declared by the plan.")
        counts[key]=len(deps)
        for dep in deps:
            children[dep].append(key)
    ready=[key for key in rows if not counts[key]]
    heapify(ready)
    ordered=[]
    while ready:
        key=heappop(ready)
        ordered.append(rows[key])
        for child in children[key]:
            counts[child]-=1
            if not counts[child]:
                heappush(ready,child)
    need(len(ordered)==len(rows),"Asset dependencies contain a directed cycle.")
    return {"schema":SCHEMA,"profile":dict(profile),"assets":ordered}
