#!/usr/bin/env python3
"""Check generated files against running executables and both stdio modes."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
GEN = ROOT/"tools/mossrail_agent_reference.py"
REF = ROOT/"docs/generated"
CLI = ROOT/"mossrail"
ENGINE = (Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/"build/engine").resolve()
FILES = ("CLI-REFERENCE.md","CLI-REFERENCE.json","RPC-MCP-REFERENCE.md","RPC-MCP-REFERENCE.json")
ENV = dict(os.environ, COLUMNS="96", TERM="dumb", LC_ALL="C", PYTHONUTF8="1", NO_COLOR="1", PYTHON_COLORS="0")


def command(*words, text="", status=0):
    result=subprocess.run(list(map(str,words)),cwd=ROOT,env=ENV,input=text,capture_output=True,
                          text=True,timeout=70)
    assert (result.returncode, result.stderr)==(status,""),(words,result.returncode,result.stdout,result.stderr)
    return result.stdout


def rows(objects):
    return "".join(json.dumps(row,separators=(",",":"))+"\n" for row in objects)


def read(path):
    return json.loads(path.read_bytes())


def verify_mcp(rpc, scratch):
    ver=next(x[10:] for x in rpc["sessions"]["read_only"]["rpc"]["transport"] if x.startswith("mcp-stdio-"))
    cap=json.loads(command(CLI,"capabilities"))
    for mode, write in (("read_only",False),("opt_in_write",True)):
        shared=(CLI,"--workspace",scratch)
        flag=("--allow-write",) if write else ()
        out=command(*shared,"rpc",*flag,text='{"jsonrpc":"2.0","id":17,"method":"mossrail.capabilities"}\n')
        actual=json.loads(out)["result"]
        tracked=rpc["sessions"][mode]
        assert tracked["rpc"]==actual=={**cap,"session_write_enabled":write}
        initialization={"jsonrpc":"2.0","id":11,"method":"initialize",
                        "params":{"protocolVersion":ver,"clientInfo":{"name":"independent-gate","version":"1"},"capabilities":{}}}
        ready={"jsonrpc":"2.0","method":"notifications/initialized"}
        listing={"jsonrpc":"2.0","id":19,"method":"tools/list"}
        replies=[json.loads(line) for line in command(*shared,"mcp",*flag,text=rows([initialization,ready,listing])).splitlines()]
        assert [item["id"] for item in replies]==[11,19]
        assert replies[0]["result"]==tracked["initialize"]
        tools=replies[1]["result"]["tools"]
        assert tools==tracked["tools"]
        exported={r["name"]:r for r in tools}
        if write:
            assert exported["scene_apply"]["annotations"]=={"readOnlyHint":False,"destructiveHint":True}
            assert exported["scene_revert"]["annotations"]["destructiveHint"] is True
            assert "scene_plan" not in exported
        else:
            assert "scene_apply" not in exported and "scene_revert" not in exported
            assert exported["scene_plan"]["annotations"]["readOnlyHint"] is True
            schema=exported["scene_plan"]["inputSchema"]
            assert "dry_run" not in schema["properties"] and "$defs" in schema


def main():
    cli=read(REF/"CLI-REFERENCE.json")
    rpc=read(REF/"RPC-MCP-REFERENCE.json")
    assert cli["schema"]=="mossrail.agent-cli-reference/v1"
    assert rpc["schema"]=="mossrail.agent-rpc-mcp-reference/v1"
    assert cli["scope"]==rpc["scope"]=="implemented-and-discovered"
    agents={tuple(row["path"]):row for row in cli["agent"]}
    assert () in agents and ("docs","index") in agents
    assert ("replay","travel") in agents and ("prefab","materialize") in agents
    assert len(agents)==len(cli["agent"])
    reachable={()}
    for row in cli["agent"]:
        path=tuple(row["path"])
        assert path in reachable
        text=command(CLI,*path,"--help").strip().replace("\noptional arguments:\n","\noptions:\n")
        assert text==row["help"],path
        for sub in row["subcommands"]:
            reachable.add((*path,sub))
    assert set(agents)==reachable
    for row in cli["native"]:
        assert row["help"]==command(ENGINE,*row["path"],"--help").strip()
    lines = set(cli["native_invocations"])
    assert {"engine rigid-2d SCENE.json", "engine rigid-shape-2d SCENE.json",
            "engine schema [--json]"} <= lines
    assert lines == {line.strip() for help_row in cli["native"] for line in help_row["help"].splitlines()
                     if re.fullmatch(r" {0,2}engine .+",line)}
    assert cli["modules"]==json.loads(command(CLI,"capabilities"))["modules"]
    assert all((ROOT/item["docs"]).is_file() for item in cli["modules"].values())
    for name in ("CLI-REFERENCE.md","RPC-MCP-REFERENCE.md"):
        text=(REF/name).read_text()
        for link in re.findall(r"\]\(([^()]+)\)",text):
            assert (REF/link).is_file(),(name,link)
    with tempfile.TemporaryDirectory(prefix="mossrail-agent-reference-check-") as tmp:
        temp=Path(tmp)
        verify_mcp(rpc,temp)
        out=temp/"documents"
        args=(sys.executable,GEN,"--engine",ENGINE,"--out",out)
        assert json.loads(command(*args))["ok"]
        assert all((REF/name).read_bytes()==(out/name).read_bytes() for name in FILES)
        assert json.loads(command(*args,"--check"))=={"ok":True,"different":[]}
        stale=out/"CLI-REFERENCE.md"
        stale.write_bytes(stale.read_bytes()+b"\nmanual drift\n")
        snapshot={p:p.read_bytes() for p in out.iterdir()}
        assert json.loads(command(*args,"--check",status=1))=={"ok":False,"different":["CLI-REFERENCE.md"]}
        assert all(p.read_bytes()==before for p,before in snapshot.items())
    print(f"Agent reference: {len(agents)} actual CLI paths, {len(cli['native'])} native help topics, "
          f"{len(cli['modules'])} module guides, both RPC/MCP permission modes, deterministic files and stale detection.")


if __name__=="__main__":
    main()
