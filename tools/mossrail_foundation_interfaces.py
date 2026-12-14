"""Execute one real read and edit preview through the shipped local interfaces."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess

from mossrail_agent_sdk import RpcClient, SDKError
from mossrail_document import address, decode, fail, require_rev, revision

CLI = Path(__file__).resolve().parents[1] / "mossrail"
FIELDS = ["id", "local"]
RESULT_LIMIT = 512 * 1024


def need(ok, message):
    if not ok:
        fail("MR_FOUNDATION_INTERFACES", message)


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=True, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def req(id_, method, params):
    return {"jsonrpc": "2.0", "id": id_, "method": method, "params": params}


def program(root, arguments, requests=None):
    wire = None if requests is None else b"".join((json.dumps(x, separators=(",", ":")) + "\n").encode() for x in requests)
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LC_ALL": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        p = subprocess.run([str(CLI), "--workspace", str(root.path), "--engine", str(root.engine), *arguments],
                           cwd=CLI.parent, env=env, input=wire, capture_output=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        fail("MR_FOUNDATION_INTERFACES", "A trusted local interface did not start or finish.")
    need(p.returncode == 0 and not p.stderr and len(p.stdout) <= RESULT_LIMIT,
         "An interface did not return a bounded successful result.")
    return decode(p.stdout) if requests is None else [decode(line) for line in p.stdout.splitlines()]


def unwrap(response, id_):
    need(type(response) is dict and response.get("jsonrpc") == "2.0" and response.get("id") == id_
         and "result" in response and "error" not in response, "Unexpected local response envelope.")
    return response["result"]


def run(root, spec):
    need(type(spec) is dict and spec.keys() == {"scene", "operations", "expected_revision"},
         "Expected a scene, operations file and exact expected revision.")
    scene, ops_file = spec["scene"], spec["operations"]
    address(scene); address(ops_file)
    rev = revision(spec["expected_revision"])
    scene_bytes = root.read(scene)[0]
    require_rev(rev, sha256(scene_bytes).hexdigest())
    ops_bytes = root.read(ops_file, 128 * 1024)[0]
    ops = decode(ops_bytes)
    need(type(ops) is list and 1 <= len(ops) <= 256, "Expected a bounded nonempty typed edit list.")
    q = {"path": scene, "fields": FIELDS, "limit": 8, "offset": 0, "expected_revision": rev}
    edit = {"path": scene, "expected_revision": rev, "operations": ops, "actor": "foundation-audit"}
    dry = {**edit, "dry_run": True}

    # `--` prevents a path that resembles a CLI option from changing the command.
    cli_q = program(root, ["query", "--fields", ",".join(FIELDS), "--limit", "8", "--offset", "0",
                           "--expected-revision", rev, "--", scene])
    cli_edit = program(root, ["scene", "apply", "--expected-revision", rev, "--actor", edit["actor"],
                              "--ops=" + ops_file, "--dry-run", "--", scene])
    rpc = program(root, ["rpc"], [req(1, "scene.query", q), req(2, "scene.apply", dry),
                                 req(3, "scene.apply", {**edit, "dry_run": False})])
    need(len(rpc) == 3, "Missing RPC replies.")
    rpc_q, rpc_edit = unwrap(rpc[0], 1), unwrap(rpc[1], 2)
    rejected = rpc[2]
    need(rejected.get("id") == 3 and rejected.get("error", {}).get("data", {}).get("code") == "MR_PERMISSION",
         "Default local RPC did not reject write intent.")
    try:
        with RpcClient(root.path, cli=CLI, engine=root.engine, allow_write=False, timeout=15) as client:
            sdk_q = client.call("scene.query", q)
            sdk_edit = client.call("scene.apply", dry)
    except SDKError:
        fail("MR_FOUNDATION_INTERFACES", "The shipped consuming SDK could not perform the same dry-run.")
    mcp = program(root, ["mcp"], [req(1, "initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                                        "clientInfo": {"name": "foundation-audit", "version": "1"}}),
                                  {"jsonrpc": "2.0", "method": "notifications/initialized"},
                                  req(2, "tools/call", {"name": "scene_query", "arguments": q}),
                                  req(3, "tools/call", {"name": "scene_plan", "arguments": edit})])
    need(len(mcp) == 3 and unwrap(mcp[0], 1).get("protocolVersion") == "2025-11-25", "Invalid MCP handshake.")
    out = []
    for id_, message in enumerate(mcp[1:], 2):
        data = unwrap(message, id_)
        need(data.get("isError") is False and "structuredContent" in data and
             type(data.get("content")) is list and len(data["content"]) == 1 and
             digest(decode(data["content"][0]["text"].encode())) == digest(data["structuredContent"]),
             "MCP text and structured payloads disagree.")
        out.append(data["structuredContent"])
    mcp_q, mcp_edit = out

    interface_receipts = {name: {"query_sha256": digest(a), "dry_run_sha256": digest(b)}
                          for name, a, b in (("cli", cli_q, cli_edit), ("rpc", rpc_q, rpc_edit),
                                             ("python_sdk", sdk_q, sdk_edit), ("mcp", mcp_q, mcp_edit))}
    need(all(v == interface_receipts["cli"] for v in interface_receipts.values()),
         "The selected operation's semantic result differs across interfaces.")
    need(cli_edit.get("dry_run") is True and cli_edit.get("before") == rev and cli_edit.get("changed") is True,
         "The accepted edit preview must propose a real state change.")
    require_rev(rev, sha256(root.read(scene)[0]).hexdigest())
    need(root.read(ops_file, 128 * 1024)[0] == ops_bytes, "Edit input changed during the evaluation.")
    return {"schema": "mossrail.foundation-interfaces/v1", "ok": True, "scene": scene,
            "scene_revision": rev, "operations_sha256": sha256(ops_bytes).hexdigest(),
            "interfaces": interface_receipts, "query": cli_q, "dry_run": cli_edit,
            "default_write_denied": True, "scene_unchanged": True,
            "scope": "One selected scene query and real edit preview; no model/provider or graphical interaction required. Does not certify all editor or API operations."}
