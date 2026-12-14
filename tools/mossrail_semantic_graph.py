"""Pure, bounded relationship projection of supplied Mossrail documents.

No I/O, source execution, implicit discovery or whole-project unused claims.
"""
from collections import defaultdict
from collections.abc import Mapping
import hashlib
import json

from asset_inventory import CATEGORY, InventoryError
from mossrail_project_index import (MAX_BYTES, MAX_SOURCE, MAX_SOURCES, MAX_ROWS, MAX_REFS,
                                    parse, require, sid, symbolic)
from scene_dependencies import pointer, ref_path, strict_json

SCHEMA = "mossrail.semantic-graph/v1"
ASSET_KINDS = set(CATEGORY.values()) | {"sprite", "audio-config", "music", "asset", "rig", "other"}
ECS_FIELDS = {"integer", "number", "boolean", "string"}
SYSTEM_COMPONENTS = {
    "Transform2D": {"x":"number", "y":"number", "rotation_degrees":"number", "sx":"number", "sy":"number"},
    "Parent": {"slot":"integer", "generation":"integer"},
    "WorldAffine2D": dict.fromkeys(("a","b","c","d","tx","ty"), "number"),
}


def revision_for(sources, assets):
    comparisons = [[f, hashlib.sha256(sources[f]).hexdigest()] for f in sorted(sources)]
    return hashlib.sha256(json.dumps([comparisons, None if assets is None else sorted(assets.items())],
                                     separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def role_kind(role):
    if role == "collision_scene":
        return {"scene"}
    if role == "rig-extends":
        return {"rig"}
    if role in {"sprite-file", "material-atlas", "rig-asset"}:
        return {"sprite"}
    if role == "sound-config":
        return {"audio-config"}
    if role == "music-track":
        return {"music"}
    if role in {"map", "visual_map"}:
        return {"map", "data"}
    return set()


def inspected_tree(body):
    stack = [iter((body,))]
    members = 0
    while stack:
        try:
            value = next(stack[-1])
        except StopIteration:
            stack.pop()
            continue
        members += 1
        require(members <= 500_000 and len(stack) <= 64, "MR_SEM_LIMIT", "JSON structure exceeds the graph budget.")
        if isinstance(value, dict):
            stack.append(iter(value.values()))
        elif isinstance(value, list):
            stack.append(iter(value))


def classify(doc, path):
    if (type(doc.get("version")) is int and doc["version"] == 1
        and (isinstance(doc.get("bones"), list) and isinstance(doc.get("parts"), list)
             or isinstance(doc.get("extends"), str) and (path.endswith(".rig.json") or "part_overrides" in doc or "clips" in doc))):
        return "rig"
    if isinstance(doc.get("frames"), list) and ("cels" in doc or "pivot_point" in doc):
        return "sprite"
    if "wave" in doc or "waveform" in doc:
        return "audio-config"
    return "data"


class Projection:
    def __init__(self, sources, assets):
        self.sources, self.assets = sources, assets
        self.nodes, self.edges, self.diagnostics = {}, [], []
        self.roots = {}

    def note(self, code, file, loc, **details):
        require(len(self.diagnostics) < MAX_REFS, "MR_SEM_LIMIT", "Diagnostic budget exceeded.")
        self.diagnostics.append({"code": code, "file": file, "pointer": pointer(loc), **details})

    def add(self, file, kind, name, loc, **meta):
        if not symbolic(name):
            self.note("MR_SEM_SYMBOL", file, loc)
            return None
        key = sid(file, kind, name)
        if key in self.nodes:
            self.note("MR_SEM_DUPLICATE", file, loc, node=key)
            return key
        require(len(self.nodes) < MAX_ROWS, "MR_SEM_LIMIT", "Node budget exceeded.")
        self.nodes[key] = dict(id=key, file=file, kind=kind, name=name, pointer=pointer(loc), meta=meta)
        return key

    def link(self, file, source, role, loc, target=None, target_file=None, status=None):
        if source is None:
            return
        require(len(self.edges) < MAX_REFS, "MR_SEM_LIMIT", "Edge budget exceeded.")
        self.edges.append({"file":file,"from":source,"role":role,"pointer":pointer(loc),
                           **({"target":target} if target else {}),
                           **({"target_file":target_file} if target_file else {}),
                           **({"status":status} if status else {})})

    def path_link(self, file, source, role, loc, relative):
        try:
            ref_path(relative)
            path = "/".join(filter(None, (file.rpartition("/")[0], relative)))
            ref_path(path)
        except (InventoryError, TypeError, UnicodeError):
            self.note("MR_SEM_UNSAFE_PATH", file, loc)
            return
        self.link(file, source, role, loc, target_file=path)

    def indexed(self, file, raw, body):
        nodes, refs, diags = parse(file, raw)
        require(len(self.nodes)+len(nodes) <= MAX_ROWS and len(self.edges)+len(refs) <= MAX_REFS
                and len(self.diagnostics)+len(diags) <= MAX_REFS, "MR_SEM_LIMIT", "Projection budget exceeded.")
        self.nodes.update(nodes)
        self.edges.extend(refs)
        self.diagnostics.extend(diags)
        root = next((r for r in nodes.values() if r["pointer"] == ""), None)
        self.roots[file] = root["id"]
        root["meta"]["format_kind"] = classify(body, file) if root["kind"] == "document" else root["kind"]
        if root["kind"] == "project":
            for i, layer in enumerate(body.get("layers", []) if isinstance(body.get("layers"), list) else []):
                if isinstance(layer, dict) and symbolic(layer.get("sprite")):
                    self.link(file, root["id"], "uses-sprite", ("layers", i, "sprite"),
                              sid(file, "sprite", layer["sprite"]))
            for i, material in enumerate(body.get("materials", []) if isinstance(body.get("materials"), list) else []):
                if isinstance(material, dict) and "atlas" in material:
                    self.path_link(file, root["id"], "material-atlas", ("materials", i, "atlas"), material["atlas"])
        elif root["meta"]["format_kind"] == "rig":
            if symbolic(body.get("family")):
                root["meta"]["family"] = body["family"]
            if "extends" in body:
                self.path_link(file, root["id"], "rig-extends", ("extends",), body["extends"])
            aliases = body.get("assets")
            if isinstance(aliases, dict):
                for name, path in sorted(aliases.items()):
                    if not symbolic(name):
                        self.note("MR_SEM_SYMBOL", file, ("assets",))
                        continue
                    ref = self.add(file, "resource", name, ("assets",name), purpose="Rig sprite alias",
                                   purpose_source="native rig assets field")
                    self.path_link(file, ref, "rig-asset", ("assets",name), path)
                    self.link(file, root["id"], "declares-resource", ("assets",name), ref)
        elif root["kind"] == "scene":
            visual = body.get("visual")
            sprites = visual.get("sprites") if isinstance(visual, dict) else None
            if isinstance(sprites, dict):
                for name, spec in sprites.items():
                    if not symbolic(name) or not isinstance(spec, dict):
                        continue
                    sprite = sid(file, "sprite", name)
                    if isinstance(spec.get("data"), str) and spec["data"].startswith("data:image/png;base64,"):
                        asset = self.add(file, "asset", name, ("visual","sprites",name,"data"),
                                         format_kind="image", storage="inline")
                        self.link(file, sprite, "uses-inline-image", ("visual","sprites",name,"data"), asset)

    def ecs(self, file, body, world, prefix):
        root = self.add(file, "ecs-world", file.rsplit("/", 1)[-1], (), format_kind="ecs-world")
        self.roots[file] = root
        entities, transforms, parents = {}, set(), []
        slots = world.get("slots", [])
        types = world.get("types", {})
        if not isinstance(slots, list) or not isinstance(types, dict):
            self.note("MR_SEM_ECS_SHAPE", file, prefix)
            return
        require(len(slots) <= MAX_REFS and len(types) <= MAX_ROWS, "MR_SEM_LIMIT", "ECS input budget exceeded.")
        for i, handle in enumerate(slots):
            if (not isinstance(handle, list) or len(handle) != 2 or type(handle[0]) is not int
                or not 1 <= handle[0] <= 0xffffffff or type(handle[1]) is not bool):
                self.note("MR_SEM_ECS_HANDLE", file, (*prefix, "slots", i))
                continue
            generation, alive = handle
            if alive:
                entity = self.add(file, "entity", f"{i}@{generation}", (*prefix,"slots",i),
                                  slot=i, generation=generation)
                entities[i] = (generation, entity)
                self.link(file, entity, "declared-in", (*prefix,"slots",i), root)
        for name, spec in sorted(types.items()):
            loc = (*prefix,"types",name)
            if not symbolic(name) or not isinstance(spec, dict) or not isinstance(spec.get("fields"), dict):
                self.note("MR_SEM_ECS_COMPONENT", file, (*prefix,"types"))
                continue
            fields = {k:v for k,v in spec["fields"].items()
                      if symbolic(k) and isinstance(v, str) and v in ECS_FIELDS}
            definition = self.add(file, "component-type", name, (*loc,"fields"), properties=sorted(fields), fields=fields)
            self.link(file, root, "declares-component", (*loc,"fields"), definition)
            if len(fields) != len(spec["fields"]):
                self.note("MR_SEM_ECS_COMPONENT", file, (*loc,"fields"))
            entries = spec.get("rows")
            if not isinstance(entries, list):
                self.note("MR_SEM_ECS_ROWS", file, (*loc,"rows"))
                continue
            require(len(entries) <= MAX_REFS, "MR_SEM_LIMIT", "ECS rows exceed budget.")
            row_slots = set()
            for i, pair in enumerate(entries):
                address = (*loc, "rows", i)
                if (not isinstance(pair, list) or len(pair) != 2 or type(pair[0]) is not int
                    or not isinstance(pair[1], dict)):
                    self.note("MR_SEM_ECS_ROW", file, address)
                    continue
                slot, record = pair
                if slot not in entities:
                    self.note("MR_SEM_DANGLING", file, address, role="component-of", slot=slot)
                    continue
                if slot in row_slots:
                    self.note("MR_SEM_DUPLICATE", file, address)
                    continue
                row_slots.add(slot)
                entity = entities[slot][1]
                self.link(file, entity, "has-component", address, definition)
                if name == "Transform2D":
                    transforms.add(slot)
                if name == "Parent":
                    parents.append((slot, record, address))
        for slot, info, address in parents:
            parent, generation = info.get("slot"), info.get("generation")
            if type(parent) is not int or type(generation) is not int:
                self.note("MR_SEM_ECS_HANDLE", file, address)
                continue
            if not 0 <= parent < MAX_REFS or not 1 <= generation <= 0xffffffff:
                self.note("MR_SEM_ECS_HANDLE", file, address)
                continue
            target = sid(file, "entity", f"{parent}@{generation}")
            mismatch = slot in transforms and parent in entities and entities[parent][0] == generation and parent not in transforms
            self.link(file, entities[slot][1], "ecs-parent", address, target,
                      status="incompatible" if mismatch else None)
        ops = body.get("ops", [])
        if isinstance(ops, list):
            require(len(ops) <= MAX_REFS, "MR_SEM_LIMIT", "Operation count exceeds budget.")
            calls = [i for i, op in enumerate(ops) if isinstance(op, dict) and op.get("op") == "resolve_transforms_2d"]
            if calls:
                purpose = "Derive WorldAffine2D from authored transforms and optional parent handles."
                system = self.add(file, "system", "resolve_transforms_2d", ("ops",calls[0]), purpose=purpose,
                                  purpose_source="native ECS operation contract", phase="declared-not-executed")
                for i in calls:
                    self.link(file, root, "invokes-system", ("ops",i), system)
                # A referenced literal definition is related to the system, but operations
                # can fail/modify the world; no success or actual component instance is inferred.
                for i, op in enumerate(ops[:calls[0]]):
                    if not isinstance(op, dict) or op.get("op") != "define" or not symbolic(op.get("type")):
                        continue
                    name = op["type"]
                    fields = op.get("fields")
                    if name in SYSTEM_COMPONENTS and isinstance(fields, dict) and all(
                        symbolic(k) and isinstance(v,str) and v in ECS_FIELDS for k,v in fields.items()
                    ) and sid(file,"component-type",name) not in self.nodes:
                        self.add(file, "component-type", name, ("ops",i,"fields"),
                                                  properties=sorted(fields), fields=fields, phase="declaration-only")
                for name, expected in SYSTEM_COMPONENTS.items():
                    target = sid(file, "component-type", name)
                    if target not in self.nodes:
                        # A batch can define input types earlier or derive output; this graph never executes ops.
                        continue
                    role = "writes-component" if name == "WorldAffine2D" else "reads-component"
                    actual = self.nodes[target]["meta"]["fields"]
                    self.link(file, system, role, ("ops",calls[0]), target,
                              status="incompatible" if actual != expected else None)

    def resolve(self):
        result = []
        for edge in self.edges:
            edge = dict(edge)
            current = edge.get("status")
            if "target_file" in edge:
                path = edge["target_file"]
                target = self.roots.get(path)
                if target is None:
                    target = self.asset_node(path) if self.assets is not None and path in self.assets else None
                if target is None:
                    current = "outside-scope" if self.assets is None else "missing-within-scope"
                else:
                    edge["target"] = target
                    expected = role_kind(edge["role"])
                    found = self.nodes[target]["meta"].get("format_kind")
                    if expected and found not in expected:
                        # JSON declared generically as data may be a native config not parsed in this scope.
                        generic = found in {"data", "asset", "other"} and path not in self.roots
                        current = "unverified-kind" if generic else "incompatible"
            elif edge.get("target") not in self.nodes:
                current = "missing"
            edge["status"] = current or "ok"
            if edge["status"] in {"missing", "missing-within-scope", "incompatible"}:
                require(len(self.diagnostics) < MAX_REFS, "MR_SEM_LIMIT", "Diagnostic budget exceeded.")
                self.diagnostics.append({"code": "MR_SEM_INCOMPATIBLE" if current == "incompatible" else "MR_SEM_DANGLING",
                    "file":edge["file"],"pointer":edge["pointer"],"role":edge["role"],
                    "status":edge["status"],"target":edge.get("target",edge.get("target_file"))})
            result.append(edge)
        self.edges = result

    def asset_node(self, path):
        name = path.rsplit("/", 1)[-1]
        if not symbolic(name):
            name = "asset"
        return sid(path, "asset", name) if sid(path, "asset", name) in self.nodes else self.add(
            path, "asset", name, (), format_kind=self.assets[path], storage="supplied-inventory")

    def cycles(self):
        for role in ("parent", "ecs-parent", "rig-extends"):
            successor = {e["from"]: e["target"] for e in self.edges if e["role"] == role and e["status"] == "ok"}
            explored = set()
            for start in sorted(successor):
                offsets, branch, cur = {}, [], start
                while cur in successor and cur not in explored and cur not in offsets:
                    offsets[cur] = len(branch)
                    branch.append(cur)
                    cur = successor[cur]
                if cur in offsets:
                    cycle = branch[offsets[cur]:] + [cur]
                    row = self.nodes[cur]
                    require(len(self.diagnostics) < MAX_REFS, "MR_SEM_LIMIT", "Diagnostic budget exceeded.")
                    self.diagnostics.append({"code":"MR_SEM_CYCLE","file":row["file"],"pointer":row["pointer"],
                                             "role":role,"cycle":cycle})
                explored.update(branch)


def project(sources: Mapping[str, bytes], *, asset_kinds: Mapping[str, str] | None = None) -> dict:
    """Project explicitly supplied a priori documents; supplied inventory defines path scope."""
    require(isinstance(sources, Mapping) and 1 <= len(sources) <= MAX_SOURCES,
            "MR_SEM_INPUT", "Supply one to 256 explicit JSON sources.")
    require(asset_kinds is None or isinstance(asset_kinds, Mapping) and len(asset_kinds) <= MAX_ROWS,
            "MR_SEM_INPUT", "Invalid explicit asset inventory.")
    for file, raw in sources.items():
        ref_path(file)
        require(file.endswith(".json") and isinstance(raw, bytes) and len(raw) <= MAX_SOURCE,
                "MR_SEM_INPUT", "Expected bounded raw JSON sources.")
    require(sum(map(len, sources.values())) <= MAX_BYTES, "MR_SEM_LIMIT", "Input exceeds aggregate byte budget.")
    if asset_kinds is not None:
        for file, kind in asset_kinds.items():
            ref_path(file)
            require(isinstance(kind, str) and kind in ASSET_KINDS, "MR_SEM_INPUT", "Unrecognized asset kind.")
    p = Projection(sources, asset_kinds)
    for file, raw in sorted(sources.items()):
        try:
            body = strict_json(raw)
        except (UnicodeError, RecursionError, ValueError) as exc:
            require(False, "MR_SEM_INPUT", f"Invalid bounded JSON in {file}: {type(exc).__name__}.")
        require(isinstance(body, dict), "MR_SEM_INPUT", "Expected an object document.")
        inspected_tree(body)
        version = type(body.get("version")) is int and body["version"] == 1
        world = body.get("world")
        if version and isinstance(world, dict) and type(world.get("version")) is int and world["version"] == 1:
            p.ecs(file, body, world, ("world",))
        elif version and "slots" in body and "types" in body:
            p.ecs(file, body, body, ())
        elif version and isinstance(body.get("ops"), list) and "scene" not in body and "world" not in body:
            p.ecs(file, body, {"slots":[],"types":{}}, ())
        else:
            p.indexed(file, raw, body)
    p.resolve()
    p.cycles()
    links = {e.get("target") for e in p.edges if e["status"] == "ok"}
    uncertain = {e.get("target") for e in p.edges if e["status"] == "unverified-kind"}
    unused = []
    for path in sorted(asset_kinds or ()):
        if path in sources:
            continue
        asset = p.asset_node(path)
        if asset not in links and asset not in uncertain:
            unused.append({"id":asset,"file":path,"reason":"no compatible incoming reference from supplied documents"})
    attaches = {e["from"] for e in p.edges if e["role"] == "sprite-of" and e["status"] == "ok"}
    for row in p.nodes.values():
        if row["kind"] == "sprite" and row["id"] not in links and row["id"] not in attaches:
            unused.append({"id":row["id"],"file":row["file"],"reason":"no attachment in supported supplied declarations"})
    return {"schema":SCHEMA,"ok":not p.diagnostics,
            "revision":revision_for(sources, asset_kinds),
            "scope":{"files":sorted(sources),"asset_inventory_supplied":asset_kinds is not None,
                     "execution":"none","unused":"within supplied supported declarations only"},
            "nodes":sorted(p.nodes.values(), key=lambda x:x["id"]),
            "edges":p.edges,"diagnostics":p.diagnostics,
            "unused_within_scope":sorted(unused,key=lambda x:x["id"])}
