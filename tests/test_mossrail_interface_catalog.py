"""Validate real C++, CLI, RPC and MCP examples against the offline v1 catalog."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

try:
    from jsonschema import Draft202012Validator, ValidationError
except ImportError:
    raise SystemExit("Install python3-jsonschema (Draft 2020-12 support) to run this gate.") from None
try:
    from referencing import Registry, Resource
except ImportError:
    Registry = Resource = None
    from jsonschema import RefResolver

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demos/portable/ronda-neon"
SCHEMAS = ROOT / "schemas"


def read(path):
    return json.loads(path.read_bytes())


def write(path, doc):
    path.write_text(json.dumps(doc, ensure_ascii=False) + "\n", encoding="utf-8")


class Catalog:
    def __init__(self):
        catalog = read(SCHEMAS / "interface-catalog.v1.json")
        assert catalog["schema"] == "mossrail.interface-catalog/v1"
        self.rows = {row["id"]: row for row in catalog["contracts"]}
        assert len(self.rows) == len(catalog["contracts"]) == 18
        self.documents = {}
        for row in self.rows.values():
            filename = row["file"]
            assert Path(filename).name == filename, filename
            uri = row["schema_id"]
            doc = read(SCHEMAS / filename)
            Draft202012Validator.check_schema(doc)
            assert doc.get("$id", uri) == uri
            self.documents[uri] = doc
            if row["selector"]:
                assert row["selector"].startswith("#/$defs/")
                assert row["selector"].split("/")[-1] in doc["$defs"]
        for schema in self.documents.values():
            pending = [schema]
            while pending:
                node = pending.pop()
                if isinstance(node, list):
                    pending.extend(node)
                elif isinstance(node, dict):
                    if "$ref" in node:
                        address = node["$ref"]
                        assert address.startswith("#/") or address.split("#", 1)[0] in self.documents, address
                    pending.extend(node.values())
        for command in catalog["commands"]:
            assert command["inputs"] and command["outputs"]
            assert all(name in self.rows for name in command["inputs"] + command["outputs"])
        if Registry:
            self.registry = Registry().with_resources((uri, Resource.from_contents(schema))
                                                       for uri, schema in self.documents.items())
        else:
            # Older jsonschema uses urljoin for fragments of a URN, which can
            # lose the resource base. All catalog resources are known here.
            self.absolute_store = {uri: self.absolute_references(value, uri)
                                   for uri, value in self.documents.items()}
        self.cache = {}

    @staticmethod
    def absolute_references(doc, uri):
        if isinstance(doc, list):
            return [Catalog.absolute_references(item, uri) for item in doc]
        if isinstance(doc, dict):
            return {key: (uri + value if key == "$ref" and value.startswith("#")
                          else Catalog.absolute_references(value, uri)) for key, value in doc.items()}
        return doc

    def rule(self, name):
        if name not in self.cache:
            row = self.rows[name]
            uri, suffix = row["schema_id"], row["selector"]
            ref = {"$ref": uri + suffix}
            backend = {"registry": self.registry} if Registry else {
                "resolver": RefResolver.from_schema(ref, store=self.absolute_store,
                                                     handlers={"http": self.no_network, "https": self.no_network})}
            self.cache[name] = Draft202012Validator(ref, **backend)
        return self.cache[name]

    @staticmethod
    def no_network(_uri):
        raise AssertionError("schema gate uses only packaged JSON resources")

    def valid(self, name, doc):
        try:
            self.rule(name).validate(doc)
        except ValidationError as err:
            raise AssertionError(f"real {name} failed at {err.json_path}: {err.message}") from err

    def invalid(self, name, doc):
        assert not self.rule(name).is_valid(doc), (name, doc)


def cli(args, rc=0, body=None, json_output=True):
    p = subprocess.run(
        [*map(str, args)], input=body, capture_output=True, text=True, timeout=30)
    assert p.returncode == rc, (args, p.stdout, p.stderr)
    return json.loads(p.stdout) if json_output and p.stdout.strip() else p


def request(i, method, **params):
    return {"jsonrpc": "2.0", "id": i, "method": method, "params": params}


def wire(args, requests):
    p = cli(args, body="".join(json.dumps(item) + "\n" for item in requests), json_output=False)
    return [json.loads(line) for line in p.stdout.splitlines()]


def author_and_transports(engine, root, catalog):
    scene = {"version": 1, "nodes": [
        {"id": "Entrada", "local": {"position": [105, 124]}},
        {"id": "Mesa", "parent": "Entrada", "local": {"rotation_degrees": 14, "scale": [2, 1]},
         "collider2d": {"box": [-1, -2, 12, 8], "layer": 4, "mask": 1}},
    ]}
    path = root / "aula.scene.json"
    write(path, scene)
    before = path.read_bytes()
    catalog.valid("scene.graph", scene)
    catalog.valid("scene.staticCollider2d", scene["nodes"][1]["collider2d"])
    resolved = cli([engine, "scene-graph", "resolve", path])
    catalog.valid("scene.graph.resolved", resolved)
    assert len(resolved["nodes"]) == 2 and resolved["nodes"][1]["collider2d_world"]["layer"] == 4
    agent = [ROOT / "mossrail", "--workspace", root, "--engine", engine]
    inspect = cli([*agent, "inspect", path.name])
    catalog.valid("sceneInspect", inspect)
    rev = inspect["revision"]
    catalog.valid("sceneValidate", cli([*agent, "validate", path.name]))
    operations = [{"op": "set_local", "id": "Mesa", "local": {"position": [4, 4]}}]
    write(root / "ops.json", operations)
    catalog.valid("scene.operations", operations)
    plan = cli([*agent, "scene", "apply", path.name, "--expected-revision", rev, "--ops", "ops.json", "--dry-run"])
    catalog.valid("sceneDryRun", plan)
    assert plan["before"] == rev and plan["after"] != rev

    # Confirm the catalog's required/property set against the live RPC registry.
    calls = [
        request(1, "mossrail.capabilities"),
        request(2, "scene.inspect", path=path.name), request(3, "scene.validate", path=path.name),
        request(4, "scene.query", path=path.name, has="collider2d", fields=["id", "collider2d_world"], limit=2),
        request(5, "scene.apply", path=path.name, expected_revision=rev, operations=operations, dry_run=True),
    ]
    for item in calls:
        catalog.valid("rpcRequest", item)
    catalog.valid("rpcBatch", calls)
    response = wire([*agent, "rpc"], [calls])
    assert len(response) == 1 and len(response[0]) == len(calls)
    catalog.valid("rpcBatchResponse", response[0])
    for item in response[0]:
        catalog.valid("rpcResponse", item)
    protocol = catalog.documents[catalog.rows["rpcRequest"]["schema_id"]]["$defs"]
    methods = response[0][0]["result"]["methods"]
    assert len(methods) == len(protocol["rpcRequest"]["oneOf"])
    for name, method in methods.items():
        params = protocol["rpc_" + name.replace(".", "_")]
        assert set(method["required"]) == set(params["required"])
        assert set(method["parameters"]) == set(params["properties"])
    catalog.valid("sceneInspect", response[0][1]["result"])
    catalog.valid("sceneValidate", response[0][2]["result"])
    assert response[0][3]["result"]["rows"][0]["id"] == "Mesa"
    assert response[0][4]["result"] == plan

    init = request(10, "initialize", protocolVersion="2025-11-25",
                   clientInfo={"name": "mossrail-contract-proof", "version": "1"}, capabilities={})
    ready = {"jsonrpc": "2.0", "method": "notifications/initialized"}
    listing = request(11, "tools/list")
    tool = request(12, "tools/call", name="scene_plan",
                   arguments={"path":path.name,"expected_revision":rev,"operations":operations})
    for row in (init, ready, listing, tool):
        catalog.valid("mcpRequest", row)
    results = wire([*agent, "mcp"], [init, ready, listing, tool])
    assert len(results) == 3 and results[0]["result"]["protocolVersion"] == "2025-11-25"
    for row in results:
        catalog.valid("mcpResponse", row)
    mcp_names = {row["name"] for row in results[1]["result"]["tools"]}
    writable = {"scene_apply", "scene_revert"}
    assert "scene_plan" in mcp_names and not (writable & mcp_names)
    for row in results[1]["result"]["tools"]:
        shape = protocol["mcp_"+row["name"]]
        assert set(shape["required"]) == set(row["inputSchema"]["required"])
        assert set(shape["properties"]) == set(row["inputSchema"]["properties"])
    payload = results[2]["result"]
    catalog.valid("mcpToolPayload", payload)
    assert not payload["isError"] and payload["structuredContent"] == plan
    assert json.loads(payload["content"][0]["text"]) == plan

    bad_graph = deepcopy(scene)
    bad_graph["nodes"][1]["collider2d"]["box"][2] = 0
    bad_file = root / "invalid.scene.json"
    write(bad_file,bad_graph)
    catalog.invalid("scene.graph", bad_graph)
    cli([engine, "scene-graph", "resolve", bad_file],rc=1)
    cyclic = deepcopy(scene)
    cyclic["nodes"][0]["parent"] = "Mesa"
    write(bad_file,cyclic)
    catalog.valid("scene.graph", cyclic) # Cross-row constraints are native runtime checks.
    cli([engine, "scene-graph", "resolve", bad_file],rc=1)

    bad_path = request(13, "scene.inspect", path="../aula.scene.json")
    catalog.invalid("rpcRequest", bad_path)
    rs = wire([*agent,"rpc"],[bad_path])[0]
    catalog.valid("rpcResponse",rs)
    assert rs["error"]["data"]["code"] == "MR_PATH"
    bad_revision = request(14,"scene.apply",path=path.name,expected_revision="latest",
                           operations=operations,dry_run=True)
    catalog.invalid("rpcRequest",bad_revision)
    assert wire([*agent,"rpc"],[bad_revision])[0]["error"]["data"]["code"] == "MR_REVISION"
    bad_plan = request(15,"tools/call",name="scene_plan",arguments={
        "path":path.name,"expected_revision":rev,"operations":operations,"dry_run":False})
    catalog.invalid("mcpRequest",bad_plan)
    obs = wire([*agent,"mcp"],[init,ready,bad_plan])[-1]
    catalog.valid("mcpResponse",obs)
    assert obs["error"]["code"] == -32602
    assert path.read_bytes() == before and not (root / ".mossrail").exists()


def native_replay(engine, root, catalog):
    project = shutil.copytree(DEMO, root / "neon")
    controls = project / "input.json"
    input_doc = read(controls)
    catalog.valid("runtime.input", input_doc)
    project_doc = read(project / "project.json")
    project_doc["collision_scene"] = "areas.scene.json"
    write(project / "project.json", project_doc)
    write(project / "areas.scene.json", {"version":1,"nodes":[],"editor_geometry":{
        "version":1,"splines":[],"volumes":[{"id":"lobby","label":"Entrada","min":[84,112],"max":[110,120]}]}})
    base = [engine,"--project",project,"--headless",1]
    cli([*base,"--frames",200,"--input",controls,"--out",root/"full"],json_output=False)
    telemetry = read(root/"full/telemetry.json")
    catalog.valid("runtime.telemetry.headless",telemetry)
    assert telemetry["frame_count"] == len(telemetry["frames"]) == 200
    frame_events = [e for row in telemetry["frames"] for e in row["events"]]
    assert {"volume_enter","volume_exit","step","goal"} <= {e["type"] for e in frame_events}
    for event in frame_events:
        catalog.valid("runtime.event",event)
    for collision in (entry for row in telemetry["frames"] for entry in row["collisions"]):
        catalog.valid("runtime.collision",collision)
    slots = ["--save-root",root/"slots","--save-slot","docs"]
    cli([*base,*slots,"--frames",5,"--input",controls,"--out",root/"saved"],json_output=False)
    cli([*base,*slots,"--frames",3,"--resume",1,"--out",root/"resumed"],json_output=False)
    second = read(root/"resumed/telemetry.json")
    catalog.valid("runtime.telemetry.headless",second)
    assert second["start_frame"] == 5 and second["restored_from"] == "primary"
    malformed=deepcopy(telemetry)
    malformed["frames"][0]["events"].append({"type":"volume_exit","volume":"lobby"})
    catalog.invalid("runtime.telemetry.headless",malformed)
    bad_input={"events":[{"frame":0,"keys":["right","right"]}]}
    catalog.invalid("runtime.input",bad_input)
    write(root/"invalid-input.json",bad_input)
    cli([engine,"--validate",project,"--input",root/"invalid-input.json"],rc=1)
    out_of_order={"events":[{"frame":2,"keys":[]},{"frame":0,"keys":[]}]}
    catalog.valid("runtime.input",out_of_order) # Engine-only chronology rule.
    write(root/"invalid-input.json",out_of_order)
    cli([engine,"--validate",project,"--input",root/"invalid-input.json"],rc=1)


def main(engine):
    catalog=Catalog()
    with tempfile.TemporaryDirectory(prefix="mossrail-interface-v1-") as directory:
        root=Path(directory)
        author_and_transports(engine,root,catalog)
        native_replay(engine,root,catalog)
    print("Interface catalog: 18 contracts; offline Draft 2020-12 checks on real scene/CLI, 200 headless ticks + resumed replay, RPC batch, MCP handshake/discovery/plan, negatives rejected.")


if __name__=="__main__":
    main(Path(sys.argv[1]).resolve())
