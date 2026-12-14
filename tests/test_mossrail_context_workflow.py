#!/usr/bin/env python3
"""Check the bounded agent context workflow via the official CLI."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
SCENE="level.json"

def digest(b):
    return hashlib.sha256(b).hexdigest()

def main():
    with tempfile.TemporaryDirectory(prefix="mossrail-agent-context-") as dir:
        p=Path(dir)
        f=p/SCENE
        raw={"version":1,"nodes":[{"id":"Root","parent":None},*(
          {"id":f"tile-{i:03}","parent":"Root","local":{"position":[i,i]}} for i in range(24))]}
        f.write_text(json.dumps(raw))
        a=digest(f.read_bytes())
        def run(*args,group="context",ok=True):
            x=subprocess.run([ROOT/"mossrail","--workspace",p,group,*map(str,args)],cwd=ROOT,
                             capture_output=True,timeout=12)
            assert (x.returncode==0)==ok,(x.stdout,x.stderr,args)
            return (json.loads(x.stdout),len(x.stdout)) if ok else x.stderr
        query=[SCENE,"--parent","Root","--fields","id","--limit","10","--max-bytes","384"]
        first,sz=run("query",*query)
        assert first["fields"]==["id"] and first["rows"][0]==["tile-000"] and sz<=384
        c=first["next_cursor"]
        rest=list(first["rows"])
        while c:
            r,s=run("query",*query,"--cursor",c)
            assert s<=384 and r["revision"]==a
            rest.extend(r["rows"]);c=r["next_cursor"]
        assert rest==[[f"tile-{i:03}"] for i in range(24)]
        info,_=run("summary",SCENE,"--expected-revision",a,"--depth","1")
        assert info["revision"]==a and info["rows"]
        index,_=run("index","--source",SCENE,"--kind","node","--limit","1")
        assert index["rows"] and not index["index"].get("persistent_cache")
        cached,_=run("index","--source",SCENE,"--kind","node","--limit","1","--cache")
        warm,_=run("index","--source",SCENE,"--kind","node","--limit","1","--cache")
        assert warm["index"]["persistent_cache"]["hits"]>=1
        assert cached["rows"]==warm["rows"]==index["rows"]
        (p/"ops.json").write_text(json.dumps([{"op":"set_local","id":"tile-003","local":{"position":[3,108]}}]))
        x=subprocess.run([ROOT/"mossrail","--workspace",p,"scene","apply",SCENE,"--expected-revision",a,
                          "--ops","ops.json"],cwd=ROOT,capture_output=True,timeout=15)
        assert x.returncode==0,(x.stdout,x.stderr)
        b=digest(f.read_bytes())
        assert b!=a
        error=run("query",*query,"--cursor",first["next_cursor"],ok=False)
        assert b"MR_CONFLICT" in error,error
        diff,_=run("delta",SCENE,"--base-revision",a,"--expected-revision",b,"--fields","local")
        assert any(x["id"]=="tile-003" and x["kind"]=="changed" for x in diff["rows"]),diff
        print(json.dumps({"bounded_rows":len(rest),"first_page_bytes":sz,"stale_cursor_rejected":True,
                          "summary":True,"delta":True,"persistent_hit_across_cli_processes":True}))
if __name__=="__main__":main()
