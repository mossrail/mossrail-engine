"""Evaluate finite typed visual profile dataflow: no external code or I/O."""
import math
import re

from mossrail_document import Fault

CODE = "MR_PROFILE_GRAPH"
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,63}\Z")
TYPES = ("number", "bool")
MAX_NODES = 128
MAX_SUBGRAPHS = 16
MAX_PORTS = 64
MAX_REPEAT = 32
MAX_WORK = 4096
ROOT = "root"
ARITY = {"add": 2, "sub": 2, "mul": 2, "div": 2, "lt": 2, "eq": 2, "and": 2,
         "or": 2, "not": 1, "clamp": 3, "select": 3, "repeat-add": 2}
BINARY_NUMBER = {"add", "sub", "mul", "div", "lt"}


def need(condition, message):
    if not condition:
        raise Fault(CODE, message)


def ident(value):
    return type(value) is str and IDENT.fullmatch(value) is not None


def shape(value, expected):
    return type(value) is dict and value.keys() == expected


def number(value):
    if type(value) not in (int, float):
        raise Fault(CODE, "Expected a finite numeric graph value.")
    try:
        value = float(value)
    except OverflowError:
        raise Fault(CODE, "Expected a finite numeric graph value.") from None
    need(math.isfinite(value), "Numeric graph result is not finite.")
    return value


def scalar(value):
    return value if type(value) is bool else number(value)


def numeric_args(args):
    need(all(type(x) is float for x in args), "Expected numeric graph operands.")
    return args


def bool_args(args):
    need(all(type(x) is bool for x in args), "Expected Boolean graph operands.")
    return args


def ports(value):
    return type(value) is dict and len(value) <= MAX_PORTS and all(ident(x) for x in value)


def graph_order(nodes, edges):
    """Canonical dependency order, rejecting even unreachable cycles."""
    active, done, result = set(), set(), []

    def visit(name):
        need(name not in active, "Visual profile graph contains a cycle.")
        if name in done:
            return
        active.add(name)
        for dep in edges[name]:
            need(dep in nodes, "Visual profile graph references a missing dependency.")
            visit(dep)
        active.remove(name)
        done.add(name)
        result.append(name)

    for name in sorted(nodes):
        visit(name)
    return result


def compile_graph(graph):
    """Validate structure and return detached indices and stable orders."""
    need(shape(graph, {"inputs", "nodes", "outputs", "subgraphs"}),
         "Expected exact visual profile graph fields.")
    inputs, outputs, raw_scopes = (graph[key] for key in ("inputs", "outputs", "subgraphs"))
    need(ports(inputs) and all(type(value) is str and value in TYPES for value in inputs.values())
         and ports(outputs) and bool(outputs) and all(ident(value) for value in outputs.values())
         and type(raw_scopes) is dict and len(raw_scopes) <= MAX_SUBGRAPHS
         and all(ident(key) for key in raw_scopes),
         "Invalid visual profile ports or named subgraphs.")
    params = {}
    for name, scope in raw_scopes.items():
        need(shape(scope, {"params", "nodes", "result"}) and type(scope["params"]) is list
             and len(scope["params"]) <= MAX_PORTS and all(ident(p) for p in scope["params"])
             and len(set(scope["params"])) == len(scope["params"]) and ident(scope["result"]),
             "Invalid subgraph parameters or result.")
        params[name] = tuple(scope["params"])

    def compile_scope(raw, allowed_inputs, results):
        need(type(raw) is list and 1 <= len(raw) <= MAX_NODES, "Expected 1–128 nodes per graph scope.")
        index, edges, calls = {}, {}, set()
        for node in raw:
            need(type(node) is dict and ident(node.get("id")) and node["id"] not in index
                 and type(node.get("op")) is str, "Invalid or repeated graph node identifier.")
            node_id, op = node["id"], node["op"]
            if op == "const":
                need(shape(node, {"id", "op", "value"}), "Invalid constant graph node.")
                entry, dependencies = scalar(node["value"]), ()
            elif op == "input":
                need(shape(node, {"id", "op", "name"}) and ident(node["name"]) and node["name"] in allowed_inputs,
                     "Graph input must refer to a declared input or subgraph parameter.")
                entry, dependencies = node["name"], ()
            else:
                need(op in ARITY or op == "call", "Unsupported visual profile graph operation.")
                fields = {"id", "op", "args"}
                entry = None
                if op == "call":
                    fields.add("name")
                    need(ident(node.get("name")) and node["name"] in params, "Call must name a declared subgraph.")
                    entry = node["name"]
                    arity = len(params[entry])
                    calls.add(entry)
                else:
                    arity = ARITY[op]
                    if op == "repeat-add":
                        fields.add("count")
                        entry = node.get("count")
                        need(type(entry) is int and 0 <= entry <= MAX_REPEAT, "Repeat-add count must be from 0 to 32.")
                need(shape(node, fields) and type(node["args"]) is list and len(node["args"]) == arity
                     and all(ident(ref) for ref in node["args"]), "Invalid graph operands or node fields.")
                dependencies = tuple(node["args"])
            index[node_id] = (op, entry, dependencies)
            edges[node_id] = dependencies
        need(all(result in index for result in results), "Graph result must refer to a declared node.")
        return index, graph_order(index, edges), calls

    root = compile_scope(graph["nodes"], inputs, outputs.values())
    compiled = {name: compile_scope(scope["nodes"], params[name], [scope["result"]])
                for name, scope in raw_scopes.items()}
    graph_order(compiled, {name: sorted(value[2]) for name,value in compiled.items()})
    return dict(inputs), dict(outputs), root, compiled, params, {name: s["result"] for name,s in raw_scopes.items()}


def operation(op, args, extra):
    if op in BINARY_NUMBER:
        left, right = numeric_args(args)
        if op == "lt":
            return left < right
        if op == "add":
            return number(left + right)
        if op == "sub":
            return number(left - right)
        if op == "mul":
            return number(left * right)
        need(right != 0, "Visual profile graph divides by zero.")
        return number(left / right)
    if op == "eq":
        need(type(args[0]) is type(args[1]), "Equality operands must share a graph type.")
        return args[0] == args[1]
    if op in ("and", "or", "not"):
        bool_args(args)
        if op == "not":
            return not args[0]
        return (args[0] and args[1]) if op == "and" else (args[0] or args[1])
    if op == "clamp":
        value, low, high = numeric_args(args)
        need(low <= high, "Clamp lower bound exceeds its upper bound.")
        return min(high, max(low, value))
    if op == "select":
        condition, yes, no = args
        need(type(condition) is bool and type(yes) is type(no), "Select needs a Boolean and same-type branches.")
        return yes if condition else no
    need(op == "repeat-add", "Unsupported visual profile graph operation.")
    value, delta = numeric_args(args)
    for _ in range(extra):
        value = number(value + delta)
    return value


def evaluate(graph, bindings):
    """Return exact outputs plus an eager, bounded trace of actual evaluation."""
    inputs, outputs, root, scopes, params, results = compile_graph(graph)
    need(type(bindings) is dict and bindings.keys() == inputs.keys(), "Bindings must match all declared graph inputs.")
    typed = {}
    for name, typ in inputs.items():
        value = scalar(bindings[name])
        need((type(value) is bool) == (typ == "bool"), "Binding type disagrees with its declared input.")
        typed[name] = value
    trace, work = [], 0

    def run(data, values, scope):
        nonlocal work
        index, order, _ = data
        evaluated = {}
        for node_id in order:
            op, extra, dependencies = index[node_id]
            work += 1 + (extra if op == "repeat-add" else 0)
            need(work <= MAX_WORK, "Visual profile graph work budget exceeded.")
            args = [evaluated[key] for key in dependencies]
            if op == "const":
                value = extra
            elif op == "input":
                value = values[extra]
            elif op == "call":
                value = run(scopes[extra], dict(zip(params[extra], args)), scope+"/"+node_id+":"+extra)[results[extra]]
            else:
                value = operation(op, args, extra)
            evaluated[node_id] = value
            trace.append({"id": node_id, "type": "bool" if type(value) is bool else "number",
                          "value": value, "scope": scope, "op": op})
        return evaluated

    values = run(root, typed, ROOT)
    return {"outputs": {name: values[outputs[name]] for name in sorted(outputs)}, "trace": trace}
