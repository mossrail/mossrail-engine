"""Read-only bounded context bundles: selected discovery, document excerpts and grouped diagnostics."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re

from mossrail_document import Fault, encode, decode

SCHEMA="mossrail.context-plan/v1"
OUTPUT="mossrail.context-bundle/v1"
ROOT=Path(__file__).resolve().parents[1]
PLAN_BYTES=64*1024
DOC_BYTES=512*1024
LOG_BYTES=256*1024
LINE_CHARS=480
CODE=re.compile(r"[A-Z][A-Z0-9_]{2,62}\Z")
PATHS_LIMIT=80


def require(test,message,code="MR_CONTEXT_ARGUMENT"):
    if not test:
        raise Fault(code,message)


def keys(value, required, extra=()):
    require(type(value) is dict and set(required)<=value.keys()<=set(required)|set(extra),
            "Unexpected context-plan fields.")


def int_between(n,low,high):
    return type(n) is int and low<=n<=high


def pins(root):
    raw=(root/"docs/agent-docs.v1.json").read_bytes()
    require(len(raw)<=512*1024,"Documentation index exceeds the context budget.","MR_CONTEXT_DOC")
    index=json.loads(raw)
    require(index.get("schema")=="mossrail.agent-docs/v1","Expected a pinned agent documentation index.","MR_CONTEXT_DOC")
    selected=[item for section in index["sections"].values() for item in section]+list(index["module_guides"].values())
    require(len(selected)<=PATHS_LIMIT,"Too many pinned documentation entries.","MR_CONTEXT_DOC")
    return {r["path"]:r["sha256"] for r in selected if Path(r["path"]).suffix in (".md",".txt")}


def selected_tools(op, methods):
    keys(op,("op",),("names","contains","effect","limit"))
    names=op.get("names")
    hint=op.get("contains","")
    effect=op.get("effect")
    limit=op.get("limit",12)
    require(type(hint) is str and len(hint)<=100 and effect in (None,"read","write") and int_between(limit,1,50),
            "Invalid tool-selection filter.")
    require(names is None or type(names) is list and 1<=len(names)<=50 and all(type(n) is str and n in methods for n in names),
            "Unknown tool in explicit discovery selection.")
    rows=[(name,value) for name,value in sorted(methods.items())
          if (names is None or name in names) and hint.casefold() in name.casefold()
          and (effect is None or effect==value[2])]
    return {"columns":["method","effect","required","optional"],
            "rows":[[name,v[2],list(v[1]),[x for x in v[0] if x not in v[1]]] for name,v in rows[:limit]],
            "matched":len(rows),"omitted":max(0,len(rows)-limit)}


def docs(op,root,allow):
    keys(op,("op","path"),("line","lines"))
    path=op["path"]
    start,n=op.get("line",1),op.get("lines",12)
    require(type(path) is str and path in allow,"Documentation path is not in the text allowlist.","MR_CONTEXT_DOC")
    require(int_between(start,1,200000) and int_between(n,1,60),"Document excerpt requests 1–60 lines.")
    # Validate the indexed bytes before exposing an excerpt; never resolve arbitrary plan paths.
    target=root
    for part in Path(path).parts:
        target=target/part
        require(not target.is_symlink(),"Indexed document symlink refused.","MR_CONTEXT_DOC")
    require(target.is_file() and target.stat().st_size<=DOC_BYTES,"Indexed document is missing or too large.","MR_CONTEXT_DOC")
    body=target.read_bytes()
    require(len(body)<=DOC_BYTES and hashlib.sha256(body).hexdigest()==allow[path],
            "Indexed document changed; regenerate checked documentation first.","MR_CONTEXT_DOC")
    lines=body.decode("utf8").splitlines()
    require(start<=len(lines),"The requested start line is outside the document.","MR_CONTEXT_DOC")
    used=lines[start-1:start-1+n]
    return {"path":path,"sha256":allow[path],"first_line":start,
            "lines":[s[:LINE_CHARS] for s in used],"truncated_lines":[start+i for i,s in enumerate(used) if len(s)>LINE_CHARS],
            "next_line":start+len(used) if len(lines)>=start+len(used) else None,
            "source_bytes":len(body)}


def diagnostics(op,ws):
    keys(op,("op","path"),("limit",))
    require(type(op["path"]) is str and int_between(op.get("limit",20),1,100),
            "Invalid diagnostic grouping arguments.")
    raw=ws.read(op["path"],LOG_BYTES)[0]
    groups=defaultdict(list)
    total=0
    for line,value in enumerate(raw.splitlines(),1):
        if not value.strip():continue
        require(line<=4096,"Diagnostic log has too many lines.","MR_CONTEXT_LOG")
        row=decode(value)
        keys(row,("code","severity"),("message","detail","file","line","time","fields"))
        c,s=row["code"],row["severity"]
        require(type(c) is str and bool(CODE.fullmatch(c)) and s in ("error","warning","info"),
                "Invalid diagnostic code or severity.","MR_CONTEXT_LOG")
        groups[(s,c)].append(line)
        total+=1
    size=op.get("limit",20)
    selected=sorted(groups.items(),key=lambda pair:(-len(pair[1]),pair[0]))
    return {"path":op["path"],"source_sha256":hashlib.sha256(raw).hexdigest(),"source_bytes":len(raw),
            "event_count":total,"distinct":len(groups),"omitted_groups":max(0,len(groups)-size),
            "columns":["severity","code","count","first_line","last_line"],
            "rows":[[s,c,len(ls),ls[0],ls[-1]] for (s,c),ls in selected[:size]]}


def gather(ws,path,max_bytes,methods,root=ROOT):
    require(int_between(max_bytes,512,65536),"Context budget must be 512–65536 UTF-8 bytes.")
    req=decode(ws.read(path,PLAN_BYTES)[0])
    keys(req,("schema","operations"))
    require(req["schema"]==SCHEMA and type(req["operations"]) is list and 1<=len(req["operations"])<=12,
            "Expected a v1 plan with 1–12 operations.")
    out={"schema":OUTPUT,"max_bytes":max_bytes,"results":[]}
    indexed=None
    for op in req["operations"]:
        require(type(op) is dict,"Context operation must be an object.")
        verb=op.get("op")
        if verb=="tools":
            result=selected_tools(op,methods)
        elif verb=="doc":
            if indexed is None:indexed=pins(root)
            result=docs(op,root,indexed)
        elif verb=="diagnostics":
            result=diagnostics(op,ws)
        elif verb=="import-audit":
            from mossrail_import_boundary import (
                MAX_ARTIFACT_BYTES, MAX_SOURCE_BYTES, envelope, typed_envelope,
            )
            keys(op,("op","path"),("kind",))
            supplied=op["path"]
            kind=op.get("kind")
            suffixes={"text": {".md",".txt"}, "json": {".json"},
                      "png": {".png"}, "web-package": {".html"}}
            legacy="kind" not in op
            cap=MAX_ARTIFACT_BYTES if kind in ("png","web-package") else MAX_SOURCE_BYTES
            require(legacy or type(kind) is str and kind in suffixes,
                    "Import audit kind must be text, json, png or web-package.","MR_CONTEXT_IMPORT")
            require(type(supplied) is str and Path(supplied).suffix.lower() in suffixes["text" if legacy else kind],
                    "The explicit workspace file extension must match its import kind.","MR_CONTEXT_IMPORT")
            try:
                raw=ws.read(supplied,cap)[0]
                boundary=envelope(raw) if legacy else typed_envelope(raw,kind)
                result={"path":supplied,**boundary}
            except (TypeError, ValueError, UnicodeError) as exc:
                raise Fault("MR_CONTEXT_IMPORT","Imported data encoding, type or budget is invalid.") from exc
        else:
            raise Fault("MR_CONTEXT_ARGUMENT","Only tools, doc, diagnostics and import-audit context operations are supported.")
        out["results"].append({**result,"op":verb})
        require(len(encode(out))<=max_bytes,"Context would exceed its byte budget; request fewer lines or results.","MR_CONTEXT_BUDGET")
    return out
