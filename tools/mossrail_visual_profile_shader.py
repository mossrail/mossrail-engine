"""Typed visual-profile shader lowering and offline Mesa compilation proof."""
import hashlib
import math
from pathlib import Path
import re

from asset_inventory import InventoryError, project_root
from mossrail_document import fail, write_new
from mossrail_shader_quality import check

VERTEX = "profile.vert.glsl"
FRAGMENT = "profile.frag.glsl"
MAX_VALUES = 384
MAX_DEPTH = 48
ID = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,63}\Z")
UV = {"uv_x": "mr_uv.x", "uv_y": "mr_uv.y"}
CHANNELS = ("r", "g", "b", "a")
VERTEX_SOURCE = """#version 300 es
precision highp float;
layout(location=0) in vec2 mr_position;
layout(location=1) in vec2 mr_texcoord;
out highp vec2 mr_uv;
void main() {
    mr_uv = mr_texcoord;
    gl_Position = vec4(mr_position, 0.0, 1.0);
}
"""


def require(ok, message):
    if not ok:
        fail("MR_PROFILE_SHADER", message)


def valid_id(value):
    return type(value) is str and ID.fullmatch(value)


def literal(value):
    if type(value) is bool:
        return "bool", "true" if value else "false"
    require(type(value) in (int, float) and -1e12 <= value <= 1e12
            and (type(value) is int or math.isfinite(value)), "Expected a finite bounded float or boolean literal.")
    return "float", repr(float(value))


def index(nodes):
    require(type(nodes) is list and len(nodes) <= MAX_VALUES, "Invalid bounded shader node list.")
    result = {}
    for node in nodes:
        require(type(node) is dict and valid_id(node.get("id")) and node["id"] not in result
                and type(node.get("op")) is str, "Expected unique typed shader node IDs.")
        result[node["id"]] = node
    return result


class Emitter:
    def __init__(self, graph):
        require(type(graph) is dict and graph.keys() == {"inputs", "nodes", "outputs", "subgraphs"},
                "Expected a closed visual-profile graph.")
        inputs = graph["inputs"]
        require(type(inputs) is dict and inputs.keys() <= UV.keys()
                and all(value == "number" for value in inputs.values()), "Shader inputs must be numeric UV coordinates.")
        self.inputs = {name: ("float", UV[name]) for name in inputs}
        self.outputs = graph["outputs"]
        require(type(self.outputs) is dict and self.outputs.keys() == set(CHANNELS),
                "Shader outputs must contain red, green, blue and alpha.")
        self.main = index(graph["nodes"])
        groups = graph["subgraphs"]
        require(type(groups) is dict and len(groups) <= 32 and all(valid_id(name) for name in groups),
                "Invalid shader subgraph declarations.")
        self.groups = {}
        for name, value in groups.items():
            require(type(value) is dict and value.keys() == {"params", "nodes", "result"},
                    "Expected a closed subgraph declaration.")
            params = value["params"]
            require(type(params) is list and len(params) <= 16 and all(valid_id(p) for p in params)
                    and len(set(params)) == len(params), "Invalid subgraph parameters.")
            self.groups[name] = params, index(value["nodes"]), value["result"]
        self.lines = []

    def scope(self, nodes, variables, refs, chain=(), level=0):
        active, cache = set(), {}

        def eval_ref(key, depth=level):
            require(valid_id(key) and depth <= MAX_DEPTH and key not in active,
                    "Shader graph is cyclic or exceeds its expression depth.")
            if key in cache:
                return cache[key]
            require(key in nodes, "Unknown shader node.")
            active.add(key)
            node = nodes[key]
            op = node["op"]
            args = ()

            def exact(*names):
                require(node.keys() == {"id", "op", *names}, "Invalid fields for shader node.")

            def operands(n, *extra):
                exact("args", *extra)
                raw = node["args"]
                require(type(raw) is list and (n is None or len(raw) == n) and len(raw) <= 16,
                        "Wrong shader operand count.")
                return [eval_ref(arg, depth + 1) for arg in raw]

            def typed(values, spec):
                require([kind for kind, symbol in values] == list(spec), "Incompatible shader operand types.")
                return tuple(symbol for kind, symbol in values)

            if op == "const":
                exact("value")
                kind, expr = literal(node["value"])
            elif op == "input":
                exact("name")
                name = node["name"]
                require(valid_id(name) and name in variables, "Unknown shader input or parameter.")
                kind, expr = variables[name]
            elif op == "call":
                args = operands(None, "name")
                name = node["name"]
                require(valid_id(name) and name in self.groups and name not in chain,
                        "Unknown or recursive shader subgraph.")
                params, group, result = self.groups[name]
                require(len(args) == len(params), "Wrong shader subgraph argument count.")
                [(kind, expr)] = self.scope(group, dict(zip(params, args)), [result], (*chain, name), depth + 1)
            elif op in {"add", "sub", "mul", "div", "lt", "and", "or"}:
                kind = "bool" if op in {"lt", "and", "or"} else "float"
                expect = "bool" if op in {"and", "or"} else "float"
                a, b = typed(operands(2), (expect, expect))
                symbol = {"add": "+", "sub": "-", "mul": "*", "div": "/", "lt": "<", "and": "&&", "or": "||"}[op]
                expr = f"({a} {symbol} {b})"
            elif op == "eq":
                a, b = operands(2)
                require(a[0] == b[0], "Shader equality requires matching operand types.")
                kind, expr = "bool", f"({a[1]} == {b[1]})"
            elif op == "not":
                (expr,) = typed(operands(1), ("bool",))
                kind, expr = "bool", f"(!{expr})"
            elif op == "clamp":
                a, lo, hi = typed(operands(3), ("float",) * 3)
                kind, expr = "float", f"min(max({a}, {lo}), {hi})"
            elif op == "select":
                condition, yes, no = operands(3)
                require(condition[0] == "bool" and yes[0] == no[0], "Invalid shader select types.")
                kind, expr = yes[0], f"({condition[1]} ? {yes[1]} : {no[1]})"
            elif op == "repeat-add":
                base, delta = typed(operands(2, "count"), ("float", "float"))
                n = node["count"]
                require(type(n) is int and 0 <= n <= 64, "Shader repeat count is outside its budget.")
                kind, expr = "float", "(" + " + ".join([base] + [delta] * n) + ")"
            else:
                require(False, "Unsupported shader graph operation.")

            require(len(self.lines) < MAX_VALUES, "Shader graph exceeds its expanded value budget.")
            symbol = f"mr_v{len(self.lines)}"
            self.lines.append(f"    {kind} {symbol} = {expr};")
            active.remove(key)
            cache[key] = kind, symbol
            return cache[key]

        return [eval_ref(ref) for ref in refs]

    def fragment(self):
        r, g, b, a = self.scope(self.main, self.inputs, [self.outputs[key] for key in CHANNELS])
        outputs = (r, g, b, a)
        require(all(kind == "float" for kind, _ in outputs), "RGBA shader outputs must be numeric.")
        rgba = ", ".join(symbol for _, symbol in outputs)
        return ("#version 300 es\nprecision highp float;\nin highp vec2 mr_uv;\nout vec4 mr_color;\n"
                "void main() {\n" + "\n".join(self.lines) + f"\n    mr_color = vec4({rgba});\n}}\n")


def compile_shader(graph, directory):
    """Generate bounded stage files and require a successful offline link."""
    fragment = Emitter(graph).fragment()
    require(len(fragment.encode("ascii")) <= 32 * 1024, "Shader source exceeds backend byte budget.")
    try:
        root = Path(directory)
        with project_root(root) as fd:
            # New files only. Stage already exists and is owned by caller.
            write_new(fd, VERTEX, VERTEX_SOURCE.encode("ascii"), mode=0o644)
            write_new(fd, FRAGMENT, fragment.encode("ascii"), mode=0o644)
        proof = check(root, VERTEX, FRAGMENT)
    except (OSError, InventoryError) as exc:
        fail("MR_PROFILE_SHADER", "Could not generate or compile the local shader stages.")
    require(proof.get("ok") is True and (proof.get("link") or {}).get("ok") is True,
            "Generated shader did not compile and link.")
    return {"vertex": VERTEX, "fragment": FRAGMENT, "check": proof,
            "fragment_sha256": hashlib.sha256(fragment.encode("ascii")).hexdigest()}
