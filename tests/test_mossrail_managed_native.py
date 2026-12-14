#!/usr/bin/env python3
"""Verify opt-in pinned subprocess isolation through real RPC and MCP stdio."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "build/engine"


def exchange(args, lines):
    proc = subprocess.run(args, input="".join(json.dumps(x) + "\n" for x in lines),
                          text=True, capture_output=True, timeout=35)
    assert proc.returncode == 0, proc.stderr
    assert proc.stderr == "", proc.stderr
    return [json.loads(line) for line in proc.stdout.splitlines()]


def call(i, method, params):
    return {"jsonrpc":"2.0","id":i,"method":method,"params":params}


def main():
    with tempfile.TemporaryDirectory(prefix="mossrail-managed-native-") as work:
        home = Path(work)
        project = home / "project"
        project.mkdir()
        fixture = {"version":1,"nodes":[{"id":"A","collider2d":{
            "box":[0,0,2,2],"layer":1,"mask":1}}]}
        path = project / "room.json"
        body = json.dumps(fixture).encode()
        path.write_bytes(body)
        rev = hashlib.sha256(body).hexdigest()
        pin = hashlib.sha256(ENGINE.read_bytes()).hexdigest()
        policy = home / "policy.json"
        policy.write_text(json.dumps({"schema":"mossrail.access-policy/v1","rules":[{
            "project":"world","actor":"reviewer","directories":["."],"operations":["set_local"],
            "tools":["mossrail.capabilities","scene.inspect","scene.validate","scene.physics_preview","scene.apply"]
        }]}))
        cli = [str(ROOT/"mossrail"),"--workspace",str(project),"--engine",str(ENGINE)]
        managed = [*cli,"--access-policy",str(policy),"--project-id","world","--session-actor","reviewer"]
        inspect = {"path":"room.json"}
        probe = {**inspect,"expected_revision":rev,"probe":{"box":[-3,0,1,1],"velocity":[8,0],"ticks":24}}
        edit = {**inspect,"expected_revision":rev,"operations":[{"op":"set_local","id":"A","local":{"position":[1,0]}}],"dry_run":True}
        calls = [
            call(1,"mossrail.capabilities",{}),call(2,"scene.inspect",inspect),
            call(3,"scene.validate",inspect),call(4,"scene.physics_preview",probe),call(5,"scene.apply",edit)
        ]
        legacy = exchange([*managed,"rpc","--allow-write"],calls)
        pinned = [*managed,"--engine-sha256",pin]
        isolated = exchange([*pinned,"rpc","--allow-write"],calls)
        assert "native_isolation" not in legacy[0]["result"]
        assert isolated[0]["result"]["native_isolation"] == "pinned-linux-no-fallback"
        assert all(a == b and "result" in a for a,b in zip(isolated[1:],legacy[1:])), [(a,b) for a,b in zip(isolated[1:],legacy[1:]) if a != b]
        assert isolated[1]["result"]["colliders2d"] == 1
        assert any(row["contacts"] for row in isolated[3]["result"]["samples"])
        assert isolated[4]["result"]["changed"] and not (project/".mossrail").exists()

        mcp = [
            call(1,"initialize",{"protocolVersion":"2025-11-25","capabilities":{},
                                 "clientInfo":{"name":"test","version":"1"}}),
            {"jsonrpc":"2.0","method":"notifications/initialized"},
            call(2,"tools/call",{"name":"scene_physics_preview","arguments":probe}),
        ]
        reply = exchange([*pinned,"mcp"],mcp)[-1]
        assert reply["result"]["structuredContent"] == isolated[3]["result"], reply

        wrong = exchange([*managed,"--engine-sha256","0"*64,"rpc","--allow-write"],calls[1:])
        assert all(row["error"]["data"]["code"] == "MR_BOUND_PIN" for row in wrong), wrong
        denied = exchange([*managed,"--engine-sha256","0"*64,"rpc"],[
            call(1,"scene.query",inspect)
        ])[0]
        assert denied["error"]["data"]["code"].startswith("MR_POLICY_"),denied
        rejected = subprocess.run([*cli,"--engine-sha256",pin,"rpc"],
                                  text=True,capture_output=True,timeout=12)
        assert rejected.returncode == 2 and "MR_POLICY_SUBJECT" in rejected.stderr
        assert path.read_bytes() == body
    print("Managed native: RPC and MCP parity, bounded physics, dry-run, policy-first and wrong-pin fail-closed.")


if __name__ == "__main__":
    main()
