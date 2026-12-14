"""Verify shipped discoverability contracts without executing catalog commands."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from mossrail_document import address, decode, fail

INSTALL = Path(__file__).resolve().parents[1]
REPORT = "mossrail.architecture-contracts/v1"
LIMIT = 2 * 1024 * 1024


def need(ok, message):
    if not ok:
        fail("MR_ARCH_CONTRACT", message)


def select(spec, field, inventory):
    values = spec.get(field, sorted(inventory))
    need(type(values) is list and 1 <= len(values) <= 128 and all(type(x) is str and x in inventory for x in values)
         and len(set(values)) == len(values), f"Unknown, duplicate or out-of-scope {field} selector.")
    return sorted(values)


def probe(root, args, requests=None):
    payload = None if requests is None else b''.join((json.dumps(x)+'\n').encode() for x in requests)
    # Run only the bundled trusted frontend, never a workspace command or catalog entrypoint.
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LC_ALL": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        p = subprocess.run([sys.executable, "-B", "-E", "-s", str(INSTALL / "tools/mossrail_agent.py"),
                            "--workspace", str(root.path), *args], cwd=INSTALL, env=env,
                           input=payload, capture_output=True, timeout=12)
    except (OSError, subprocess.TimeoutExpired):
        fail("MR_ARCH_CONTRACT", "Trusted local discovery entrypoint failed to start or timed out.")
    need(p.returncode == 0 and not p.stderr and len(p.stdout) <= LIMIT, "Unexpected local discovery result.")
    return decode(p.stdout) if requests is None else [decode(line) for line in p.stdout.splitlines()]


def rpc_request(id_, method, **params):
    return {"jsonrpc": "2.0", "id": id_, "method": method, "params": params}


def result(rows, expected):
    need(len(rows) == len(expected) and all(type(x) is dict and x.get("id") == y and "result" in x
                                          for x, y in zip(rows, expected)), "Discovery protocol handshake failed.")
    return [x["result"] for x in rows]


def run(root, spec):
    need(type(spec) is dict and spec.keys() <= {"methods", "modules", "tools", "components", "extension_plan"},
         "Unknown architecture-contract selector fields.")
    files = {}

    def read(name):
        if name not in files:
            need(len(files) < 512, "Too many referenced source files.")
            raw = root.read(name, LIMIT)[0]
            need(bool(raw), "A discovered source reference is empty.")
            files[name] = (sha256(raw).hexdigest(), raw)
        return files[name][1]

    def resolve(ref):
        need(type(ref) is str and ref.startswith("schemas/"), "Expected a local schema reference.")
        name, _, ptr = ref.partition('#')
        tree = decode(read(name))
        need(not ptr or ptr.startswith('/'), "Invalid schema pointer.")
        if ptr:
            for key in ptr[1:].split('/'):
                key = key.replace('~1', '/').replace('~0', '~')
                need(type(tree) is dict and key in tree, "Catalog schema pointer does not resolve.")
                tree = tree[key]
        need(type(tree) is dict, "Reference does not identify a schema object.")
        return tree

    api = probe(root, ["api", "describe"])
    rpc, = result(probe(root, ["rpc"], [rpc_request(1, "mossrail.capabilities")]), [1])
    hello, listing = result(probe(root, ["mcp"], [rpc_request(1, "initialize", protocolVersion="2025-11-25",
                                                            capabilities={}, clientInfo={"name": "arch-check", "version": "1"}),
                                                 {"jsonrpc": "2.0", "method": "notifications/initialized"},
                                                 rpc_request(2, "tools/list")]), [1, 2])
    need(api.get("schema") == "mossrail.agent-api/v1" and hello.get("protocolVersion") == api["protocol"]["mcp"]
         and api.get("session_write_enabled") is False and rpc.get("session_write_enabled") is False,
         "Unexpected API version or discovery write policy.")
    methods = api["methods"]
    need(methods.keys() == rpc["methods"].keys(), "CLI and RPC API catalogs disagree.")
    mcp_rows = listing["tools"]
    mcp = {x["name"]: x for x in mcp_rows}
    def toolname(method):
        return ("scene_plan" if method == "scene.apply" else method.replace('.', '_'))
    need(len(mcp_rows) == len(mcp) and set(mcp) == {toolname(m) for m in methods if m != "scene.revert"},
         "Unexpected read-only MCP tool exposure.")
    method_report = {}
    for method in select(spec, "methods", methods):
        row = methods[method]
        require = set(row["required"])
        params = set(row["parameters"])
        need(all(row[k] == rpc["methods"][method][k] for k in ("parameters", "required", "effect")) and
             params == require | set(row["optional"]) and not require & set(row["optional"]),
             "Method parameter or effect metadata disagree.")
        refs = [row[k]["$ref"] for k in ("inputSchema", "responseSchema")]
        inp = resolve(refs[0]); resolve(refs[1])
        need(set(inp.get("properties", {})) == params and set(inp.get("required", [])) == require,
             "Method declaration and wire schema disagree.")
        name = None if method == "scene.revert" else toolname(method)
        if name is not None:
            exposed = mcp[name]; s = exposed["inputSchema"]
            allowed = params - {"dry_run"} if name == "scene_plan" else params
            need(set(s.get("properties", {})) == allowed and set(s.get("required", [])) == require
                 and exposed.get("annotations", {}).get("readOnlyHint") is True,
                 "Read-only MCP parameter/effect contract mismatch.")
            if name == "scene_plan":
                ops = s["properties"].get("operations", {})
                need("$id" not in ops and "$defs" in s and "items" in ops,
                     "Inline MCP operation schema must keep its local reference base.")
        method_report[method] = {"effect": row["effect"], "refs": refs, "mcp_read_only": name}

    for path in api["links"].values():
        read(path)
    for resource in api["resources"].values():
        read(resource["docs"])
    catalog = decode(read(api["links"]["interface_catalog"]))
    need(catalog.get("schema") == "mossrail.interface-catalog/v1", "Unexpected interface catalog schema.")
    for row in catalog["contracts"]:
        name = "schemas/" + row["file"]
        need(decode(read(name)).get("$id") == row["schema_id"], "Interface catalog schema ID mismatch.")
        resolve(name + row["selector"])

    engine = decode(read("engine.layout.json"))
    need(engine.get("schema") == "mossrail.engine-layout/v1", "Unexpected engine layout schema.")
    modules = {m["namespace"]: m for m in engine["modules"]}
    need(len(modules) == len(engine["modules"]) and "plugins" in modules, "Missing or duplicate engine namespace.")
    module_report = {}
    for name in select(spec, "modules", modules):
        row = modules[name]
        paths = row["paths"]
        need(type(paths) is list and 1 <= len(paths) <= 128 and len(set(paths)) == len(paths), "Invalid module source inventory.")
        for path in paths:
            read(path)
        descriptor = row.get("descriptor")
        maturity = None
        if descriptor:
            d = decode(read(descriptor))
            need(d.get("namespace") == name and d.get("paths") == paths and all(e.get("path") in paths for e in d["entrypoints"]),
                 "Engine module descriptor and inventory disagree.")
            maturity = d.get("maturity")
        module_report[name] = {"descriptor": descriptor, "maturity": maturity, "source_files": len(paths)}
    plugin = decode(read(modules["plugins"]["descriptor"]))
    need(plugin.get("maturity") == "reserved" and all(x.get("kind") == "document" for x in plugin["entrypoints"]),
         "Unexpected executable plugin registration.")

    tools = probe(root, ["specialized", "catalog"])
    need(tools.get("schema") == "mossrail.specialized-catalog/v1", "Unexpected specialized tool catalog.")
    tool_index = {x["id"]: x for x in tools["tools"]}
    need(len(tool_index) == len(tools["tools"]), "Duplicate specialized tool ID.")
    tool_report = {}
    for key in select(spec, "tools", tool_index):
        entry = tool_index[key]
        need(entry["job"]["tool"] == key and entry["job"]["parameters"].keys() == entry["parameters"].keys(),
             "Tool descriptor and discovery parameter contract differ.")
        tool_report[key] = {"group": entry["group"], "format": entry["format"], "parameters": sorted(entry["parameters"])}

    common_tools = probe(root, ["tool", "list"])
    need(common_tools.get("schema") == "mossrail.tool-catalog/v1", "Unexpected general CLI tool catalog.")
    cli_tools = {}
    for item in common_tools["tools"]:
        key = item["name"]
        need(key not in cli_tools and item["mode"] in ("runnable", "delegate") and
             item["effects"] in ("read-only", "explicit-local-write"), "Invalid tool discovery effect or mode.")
        cli_tools[key] = {"mode": item["mode"], "effect": item["effects"]}

    extension = spec.get("extension_plan")
    base = probe(root, ["components", "catalog"])
    custom = {}
    if extension is not None:
        address(extension)
        raw = read(extension)
        custom = probe(root, ["components", "catalog", "--plan", extension])
        need(root.read(extension, LIMIT)[0] == raw, "Extension definitions changed during discovery.")
        need(base["module_sha256"] == custom["module_sha256"] and all(custom["components"].get(k) == v for k,v in base["components"].items()),
             "Declarative extension replaced a shipped component or module.")
    registry = custom or base
    entries = registry["components"]
    for family, pin in registry["module_sha256"].items():
        stem = family if family.startswith("mossrail_components") else "mossrail_components_" + family
        src = "tools/" + stem + ".py"
        read(src)
        need(files[src][0] == pin, "Declared component module hash differs from the inspected source.")
    component_report = {k: {"family": entries[k]["family"], "actions": entries[k]["actions"]}
                        for k in select(spec, "components", entries)}
    return {"schema": REPORT, "ok": True, "methods": method_report, "modules": module_report,
            "specialized_tools": tool_report, "cli_tools": cli_tools, "components": component_report,
            "interface_contracts": len(catalog["contracts"]), "reserved_native_plugins": True,
            "extension_plan": extension, "file_sha256": {k: v[0] for k, v in sorted(files.items())},
            "scope": "Fixed discovery entrypoints and referenced files only. No arbitrary CLI execution, operation semantics proof or native plugin loading."}
