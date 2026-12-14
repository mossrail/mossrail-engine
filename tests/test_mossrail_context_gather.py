#!/usr/bin/env python3
"""Exercise bounded gather through the official CLI with no writes to the workspace."""
import json
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]

def main():
    with tempfile.TemporaryDirectory(prefix="mossrail-context-gather-") as folder:
        root=Path(folder)
        plan=root/"plan.json"
        log=root/"diagnostics.jsonl"
        events=[{"code":"MR_TEST_PATH","severity":"error","message":"Private sentinel DO NOT RETURN",
                 "file":"/private/user/source-long-name","fields":{"data":"x"*600}} for i in range(105)]
        events.insert(30,{"code":"MR_TEST_LIMIT","severity":"warning"})
        log.write_text("".join(json.dumps(x)+"\n" for x in events))
        record={"schema":"mossrail.context-plan/v1","operations":[
            {"op":"tools","contains":"inspect","effect":"read"},
            {"op":"doc","path":"docs/AGENT-OPERATIONS.md","line":1,"lines":5},
            {"op":"diagnostics","path":"diagnostics.jsonl"}]}
        def go(data,budget,expected=0):
            plan.write_text(json.dumps(data))
            before={p.name:p.read_bytes() for p in root.iterdir() if p.is_file() and not p.is_symlink()}
            result=subprocess.run([ROOT/"mossrail","--workspace",root,"context","gather",
                                   "--plan","plan.json","--max-bytes",str(budget)],
                                   cwd=ROOT,capture_output=True,timeout=12)
            assert (result.returncode==0)==(expected==0),(result.returncode,result.stdout,result.stderr)
            assert {p.name:p.read_bytes() for p in root.iterdir() if p.is_file() and not p.is_symlink()}==before
            assert not any(p.is_dir() for p in root.iterdir())
            return result
        r=go(record,2048)
        assert len(r.stdout)<=2048 and b"DO NOT RETURN" not in r.stdout and b"/private" not in r.stdout
        data=json.loads(r.stdout)
        assert data["results"][0]["rows"][0][:2]==["scene.inspect","read"]
        doc=data["results"][1]; source=(ROOT/doc["path"]).read_text().splitlines()
        assert doc["first_line"]==1 and doc["lines"]==source[:5] and doc["next_line"]==6
        summary=data["results"][2]
        assert summary["rows"]==[["error","MR_TEST_PATH",105,1,106],["warning","MR_TEST_LIMIT",1,31,31]]
        assert summary["event_count"]==106 and summary["source_bytes"]==log.stat().st_size
        assert not go(record,512,2).stdout
        bad={"schema":record["schema"],"operations":[{"op":"doc","path":"../AGENTS.md"}]}
        assert b"MR_CONTEXT_DOC" in go(bad,2048,2).stderr
        bad["operations"]=[{"op":"run","path":"anything"}]
        assert b"MR_CONTEXT_ARGUMENT" in go(bad,2048,2).stderr
        (root/"link.jsonl").symlink_to(log)
        bad["operations"]=[{"op":"diagnostics","path":"link.jsonl"}]
        assert b"MR_PATH" in go(bad,2048,2).stderr
        print(json.dumps({"exact_bytes":len(r.stdout),"log_source_bytes":summary["source_bytes"],
                          "events":106,"groups":2,"doc_lines":5,"batch_ops":3,"write_free":True,
                          "no_raw_logs":True,"budget_and_paths_enforced":True}))
if __name__=="__main__":main()
