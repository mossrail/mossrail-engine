"""Defensive source scan and least-privilege checks for local GitHub Actions YAML."""
from pathlib import Path
import re
import stat

from mossrail_document import Workspace, Fault, address
from asset_inventory import descend,file_fd,InventoryError
import os

MAX_FILE=1024*1024
MAX_TOTAL=32*MAX_FILE
PIN=re.compile(r"[0-9a-f]{40}\Z")
PATTERNS=tuple((k,re.compile(v)) for k,v in {
    "PRIVATE_KEY":r"-----BEGIN (?:[A-Z0-9]+ )?PRIVATE KEY-----",
    "GITHUB_TOKEN":r"\b(?:gh[pousr]_[0-9A-Za-z]{36}|github_pat_[0-9A-Za-z_]{50,120})\b",
    "AWS_KEY_ID":r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b",
    "SLACK_TOKEN":r"\bxox[baprs]-[0-9A-Za-z-]{16,96}\b",
    "GOOGLE_API_KEY":r"\bAIza[0-9A-Za-z_-]{35}\b",
    "CREDENTIAL_URL":r"https?://[^/@\s]{1,64}:[^/@\s]{4,128}@[^/\s]+",
}.items())


def finding(code,path,line=1):
    return {"code":"MR_CI_SECURITY_"+code,"path":path,"line":line}


def audit_workflow(text,path):
    try:
        import yaml
    except ImportError:
        return [finding("YAML_UNAVAILABLE",path)]
    hits=[]
    depth=0
    def emit(code,node):
        hits.append(finding(code,path,node.start_mark.line+1 if node is not None else 1))
    def value(node):
        if not isinstance(node,yaml.ScalarNode):
            raise ValueError
        return node.value
    def mapping(node):
        if not isinstance(node,yaml.MappingNode):
            raise ValueError
        out={}
        for a,b in node.value:
            key=value(a)
            if key=="<<" or key in out:
                raise ValueError
            out[key]=b
        return out
    def walk(node):
        if isinstance(node,yaml.MappingNode):
            for v in mapping(node).values():
                walk(v)
        elif isinstance(node,yaml.SequenceNode):
            for v in node.value:
                walk(v)
    def permission(node):
        if isinstance(node,yaml.ScalarNode):
            t=value(node)
            if t not in ("read-all","write-all"):
                raise ValueError
            return t=="write-all"
        vals=[value(v) for v in mapping(node).values()]
        if any(x not in ("none","read","write") for x in vals):
            raise ValueError
        return "write" in vals
    def action(node,step):
        ref=value(node)
        if ref.startswith("./"):
            if not re.fullmatch(r"\./\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml",ref):
                address(ref[2:])
        else:
            repo,at,rev=ref.rpartition("@")
            if not at or not PIN.fullmatch(rev) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:/[\w./-]+)?",repo):
                emit("ACTION_PIN",node)
        if ref.lower().split("@",1)[0]=="actions/checkout":
            params=mapping(step["with"]) if "with" in step else {}
            if "persist-credentials" not in params or value(params["persist-credentials"]).lower()!="false":
                emit("CHECKOUT_CREDENTIALS",node)
            if "token" in params or "ssh-key" in params:
                emit("CHECKOUT_EXTERNAL_AUTH",node)
    try:
        if len(text.encode())>MAX_FILE:
            return [finding("YAML_LIMIT",path)]
        for i,ev in enumerate(yaml.parse(text,Loader=yaml.SafeLoader)):
            if i>=16384 or getattr(ev,"anchor",None) or getattr(ev,"tag",None):
                raise ValueError
            if isinstance(ev,(yaml.MappingStartEvent,yaml.SequenceStartEvent)):
                depth+=1
                if depth>24: raise ValueError
            elif isinstance(ev,(yaml.MappingEndEvent,yaml.SequenceEndEvent)):
                depth-=1
        document=yaml.compose(text,Loader=yaml.SafeLoader)
        walk(document)
        doc=mapping(document)
        trigger=doc["on"]
        events=([value(trigger)] if isinstance(trigger,yaml.ScalarNode) else
                [value(x) for x in trigger.value] if isinstance(trigger,yaml.SequenceNode)
                else list(mapping(trigger)))
        pr=bool({"pull_request","pull_request_target"}&set(events))
        if "pull_request_target" in events:
            emit("PR_TARGET",trigger)
        fallback=doc.get("permissions")
        if pr and fallback is not None and permission(fallback):
            emit("PR_WRITE",fallback)
        for node in mapping(doc["jobs"]).values():
            job=mapping(node)
            if pr:
                if "permissions" in job and permission(job["permissions"]):
                    emit("PR_WRITE",job["permissions"])
                elif fallback is None and "permissions" not in job:
                    emit("PR_PERMISSIONS_MISSING",node)
                if "runs-on" in job:
                    label=job["runs-on"]
                    if any("self-hosted" in value(x).lower() for x in
                           (label.value if isinstance(label,yaml.SequenceNode) else [label])):
                        emit("PR_SELF_HOSTED",label)
            if "uses" in job:
                action(job["uses"],job)
            if "steps" in job:
                if not isinstance(job["steps"],yaml.SequenceNode): raise ValueError
                for raw in job["steps"].value:
                    step=mapping(raw)
                    if "uses" in step:
                        action(step["uses"],step)
                    if "run" in step and re.search(r"\$\{\{\s*(secrets\.|github\.event\.)",value(step["run"])):
                        emit("SCRIPT_CONTEXT",step["run"])
    except (KeyError,ValueError,Fault,yaml.YAMLError,RecursionError):
        return [finding("YAML",path)]
    return hits


def scan(root,paths):
    """Read only explicit exported text paths; diagnostics omit matched content."""
    hits=[]; consumed=0; scanned=0
    if type(paths) not in (list,tuple) or len(paths)>4096 or any(type(p) is not str for p in paths):
        return {"passed":False,"files":0,"bytes":0,"findings":[finding("SCOPE",".")]}
    path=Path(root)
    with Workspace(path,path/"build/engine",read_only=True) as w:
        for name in sorted(set(paths)):
            try:
                if re.fullmatch(r"\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml",name):
                    parent=name.split("/")[:-1]
                    with descend(w.root,parent) as fd, file_fd(fd,name.split("/")[-1]) as (src,info):
                        if info.st_size>MAX_FILE:
                            raise ValueError
                        with os.fdopen(os.dup(src),"rb") as raw:
                            data=raw.read(MAX_FILE+1)
                        if info.st_size!=len(data):
                            raise ValueError
                else:
                    address(name)
                    data,_=w.read(name,MAX_FILE)
                consumed+=len(data)
                if consumed>MAX_TOTAL or len(hits)>=1024:
                    hits.append(finding("SCOPE_LIMIT","."));break
                text=data.decode("utf8")
                if "\x00" in text:
                    raise ValueError
                scanned+=1
                for i,line in enumerate(text.splitlines(),1):
                    for k,expression in PATTERNS:
                        if expression.search(line):
                            hits.append(finding(k,name,i))
                    if len(hits)>=1024:break
                if name.startswith(".github/workflows/") and name.endswith((".yml",".yaml")):
                    hits.extend(audit_workflow(text,name))
            except (OSError,UnicodeError,ValueError,Fault,InventoryError):
                hits.append(finding("SCOPE",name))
    return {"passed":not hits,"files":scanned,"bytes":consumed,"findings":hits[:1025]}


verify=scan
