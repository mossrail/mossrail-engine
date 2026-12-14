#!/usr/bin/env python3
"""Cumulative budget checks through actual pinned RPC/MCP stdio."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

from test_mossrail_managed_native import ENGINE, ROOT, call, exchange


class Fixture:
    def __init__(self, home):
        self.home = home
        self.project = home / "project"
        self.project.mkdir()
        self.room = self.project / "room.json"
        self.body = json.dumps({"version": 1, "nodes": [{"id": "A",
            "collider2d": {"box": [0, 0, 2, 2], "layer": 1, "mask": 1}}]}).encode()
        self.room.write_bytes(self.body)
        self.rev = hashlib.sha256(self.body).hexdigest()
        self.pin = hashlib.sha256(ENGINE.read_bytes()).hexdigest()
        self.policy = home / "policy.json"
        self.policy.write_text(json.dumps({"schema": "mossrail.access-policy/v1", "rules": [{
            "project": "world", "actor": "editor", "directories": ["."], "operations": ["set_local"],
            "tools": ["mossrail.capabilities", "scene.inspect", "scene.physics_preview"],
        }]}))
        self.cli = [str(ROOT / "mossrail"), "--workspace", str(self.project)]
        self.managed = ["--access-policy", str(self.policy), "--project-id", "world", "--session-actor", "editor"]
        self.inspect = {"path": "room.json"}
        self.probe = {**self.inspect, "expected_revision": self.rev,
                      "probe": {"box": [-3, 0, 1, 1], "velocity": [8, 0], "ticks": 24}}

    def args(self, budget, *, pin=None, explicit=True, protocol="rpc"):
        return [*self.cli, *(["--engine", str(ENGINE)] if explicit else []), *self.managed,
                "--engine-sha256", pin or self.pin, "--isolated-budget", str(budget), protocol]

    @staticmethod
    def raw(args, wire="", env=None):
        return subprocess.run(args, input=wire, text=True, capture_output=True,
                              env=env, timeout=60, cwd=ROOT)


def mcp_packets(probe):
    return [call(1, "initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                   "clientInfo": {"name": "test", "version": "1"}}),
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            call(2, "tools/call", {"name": "scene_physics_preview", "arguments": probe})]


def exercise(f, budget):
    requests = [call(1, "mossrail.capabilities", {}), call(2, "scene.inspect", f.inspect),
                call(3, "scene.physics_preview", f.probe)]
    unbudgeted = exchange([*f.cli, "--engine", str(ENGINE), *f.managed,
                           "--engine-sha256", f.pin, "rpc"], requests)
    rpc = exchange(f.args(budget), requests)
    assert "host_runtime_budget" not in unbudgeted[0]["result"]
    assert rpc[0]["result"]["host_runtime_budget"] == "cooperative-linux-v1"
    assert rpc[1:] == unbudgeted[1:]
    assert rpc[1]["result"]["colliders2d"] == 1
    assert any(row["contacts"] for row in rpc[2]["result"]["samples"])
    mcp = exchange(f.args(budget, protocol="mcp"), mcp_packets(f.probe))
    assert mcp[-1]["result"]["structuredContent"] == rpc[-1]["result"]

    # The 129th frame is terminal regardless of invalid JSON in the preceding
    # 128 frames, and no subsequent valid request is dispatched.
    cap = call(999, "mossrail.capabilities", {})
    for wire_protocol in ("rpc", "mcp"):
        result = f.raw(f.args(budget, protocol=wire_protocol), "{\n" * 129 + json.dumps(cap) + "\n")
        frames = [json.loads(line) for line in result.stdout.splitlines()]
        assert len(frames) == 129, (result.returncode, result.stderr, len(frames))
        assert all("error" in row and row.get("id") is None for row in frames)
        assert result.returncode == 2 and not result.stderr, result.stderr
        assert frames[-1]["error"]["code"] == -32002
        assert frames[-1]["error"]["data"]["code"] == "MR_BUDGET_FRAMES"
        assert all(row["error"]["code"] == -32700 for row in frames[:-1])

    calls = [call(i, "scene.inspect", f.inspect) for i in range(1, 34)]
    replies = exchange(f.args(budget), calls)
    assert len(replies) == 33
    assert all("result" in answer for answer in replies[:32]), replies[:32]
    assert replies[-1]["error"]["data"]["code"] == "MR_BUDGET_NATIVE_CALLS", replies[-1]
    assert f.room.read_bytes() == f.body and not (f.project / ".mossrail").exists()


def provision(f):
    budget = f.home / "budget"
    budget.mkdir(mode=0o700)
    identity = f.project.stat()
    for name in ("slot-0.lock", "slot-1.lock"):
        (budget / name).touch(mode=0o600)
    config = budget / "project.json"
    config.write_text(json.dumps({"schema": "mossrail.native-slots/v1", "project": "world",
                     "workspace_device": identity.st_dev, "workspace_inode": identity.st_ino}))
    config.chmod(0o600)
    return budget


def check_launch_gates(f, budget):
    request = call(1, "scene.inspect", f.inspect)
    wrong_pin = exchange(f.args(budget, pin="0" * 64), [request])
    assert wrong_pin[0]["error"]["data"]["code"] == "MR_BOUND_PIN", wrong_pin
    cli = f.args(budget)
    no_pin = cli.copy()
    idx = no_pin.index("--engine-sha256")
    del no_pin[idx:idx + 2]
    no_policy = cli.copy()
    idx = no_policy.index("--access-policy")
    del no_policy[idx:idx + len(f.managed)]
    wrong_binding = cli.copy()
    wrong_binding[wrong_binding.index("--project-id") + 1] = "another"
    not_rpc = [*cli[:-1], "capabilities"]
    for args in (no_pin, no_policy, wrong_binding, not_rpc, f.args(budget, explicit=False)):
        refused = f.raw(args, json.dumps(request) + "\n", env={**os.environ, "MOSSRAIL_ENGINE": str(ENGINE)})
        assert refused.returncode == 2 and not refused.stdout, (args, refused)
        assert json.loads(refused.stderr)["diagnostics"][0]["code"] == "MR_BUDGET_CONFIG", refused.stderr
    assert f.room.read_bytes() == f.body


def main():
    with tempfile.TemporaryDirectory(prefix="mossrail-budget-cli-") as work:
        fixture = Fixture(Path(work))
        budget = provision(fixture)
        exercise(fixture, budget)
        check_launch_gates(fixture, budget)
    print("Managed budget CLI: pinned RPC/MCP parity, cumulative frame/native limits and fail-closed launch.")


if __name__ == "__main__":
    main()
