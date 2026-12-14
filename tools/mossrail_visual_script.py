#!/usr/bin/env python3
"""Bounded, deterministic declarative gameplay event graphs (schema v1)."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ID = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,63}\Z")
LIMIT = 2**31 - 1
OPS = {
    "branch": ("condition", "then", "else"),
    "jump": ("next",),
    "set": ("var", "value", "next"),
    "emit": ("signal", "payload", "next"),
    "stop": (),
}
SCALARS = ("bool", "int", "text")


class GraphError(ValueError):
    def __init__(self, code, location, message, **context):
        super().__init__(message)
        self.diagnostic = dict(code=code, location=location, message=message, **context)


def reject(code, loc, message, **context):
    raise GraphError(code, loc, message, **context)


def exact(value, fields, loc):
    if type(value) is not dict or set(value) != set(fields):
        reject("GRAPH_SCHEMA", loc, "Unexpected or missing fields.", expected=sorted(fields))


def mapping(value, loc, count):
    if type(value) is not dict or len(value) > count:
        reject("GRAPH_SCHEMA", loc, f"Expected object with at most {count} entries.")
    for key in value:
        ident(key, loc)
    return value


def ident(value, loc):
    if not isinstance(value, str) or not ID.fullmatch(value):
        reject("GRAPH_SCHEMA", loc, "Invalid identifier.")
    return value


def scalar(value, loc, typ=None):
    actual = {bool: "bool", int: "int", str: "text"}.get(type(value))
    if actual is None or typ is not None and actual != typ:
        reject("GRAPH_TYPE", loc, "Scalar type mismatch.", expected=typ, actual=actual)
    if actual == "int" and not -LIMIT - 1 <= value <= LIMIT:
        reject("GRAPH_RANGE", loc, "Signed 32-bit integer overflow.")
    if actual == "text" and (len(value) > 256 or any(0xD800 <= ord(x) <= 0xDFFF for x in value)):
        reject("GRAPH_RANGE", loc, "Expected at most 256 Unicode scalar values.")
    return actual


def signature(data, loc):
    for kind in mapping(data, loc, 16).values():
        if kind not in SCALARS:
            reject("GRAPH_TYPE", loc, "Unknown signal/event field type.")
    return data


def expr(data, loc, variables, args, depth=0):
    if depth > 16:
        reject("GRAPH_LIMIT", loc, "Expression nesting exceeds 16.")
    if type(data) is not dict or len(data) != 1:
        reject("GRAPH_SCHEMA", loc, "Expected a single expression operator.")
    op, operand = next(iter(data.items()))
    if op == "const":
        return scalar(operand, loc), lambda state, event: operand
    if op in ("var", "arg"):
        key = ident(operand, loc)
        types = variables if op == "var" else args
        if key not in types:
            reject("GRAPH_REFERENCE", loc, "Unknown variable or event argument.", name=key)
        return types[key], (lambda state, event: state[key]) if op == "var" else (lambda state, event: event[key])
    if op not in ("not", "and", "or", "eq", "lt", "add", "sub", "mul"):
        reject("GRAPH_OPCODE", loc, "Unknown expression operator.", operator=op)
    if op == "not":
        typ, fn = expr(operand, loc + "/not", variables, args, depth+1)
        if typ != "bool":
            reject("GRAPH_TYPE", loc, "not requires bool.")
        return "bool", lambda s, e: not fn(s, e)
    if type(operand) is not list or len(operand) != 2:
        reject("GRAPH_SCHEMA", loc, "Expected two operands.")
    (left, lf), (right, rf) = [
        expr(x, f"{loc}/{i}", variables, args, depth+1) for i, x in enumerate(operand)
    ]
    want = "bool" if op in ("and", "or") else "int"
    if op == "eq":
        if left != right:
            reject("GRAPH_TYPE", loc, "eq requires the same scalar type on both sides.")
        return "bool", lambda s, e: lf(s, e) == rf(s, e)
    if left != want or right != want:
        reject("GRAPH_TYPE", loc, f"{op} requires {want} operands.")
    if op == "and":
        return "bool", lambda s, e: lf(s, e) and rf(s, e)
    if op == "or":
        return "bool", lambda s, e: lf(s, e) or rf(s, e)
    if op == "lt":
        return "bool", lambda s, e: lf(s, e) < rf(s, e)
    def calculate(s, e):
        a, b = lf(s, e), rf(s, e)
        result = a + b if op == "add" else a - b if op == "sub" else a * b
        scalar(result, loc, "int")
        return result
    return "int", calculate


def checked_expr(data, loc, variables, args, typ):
    actual, fn = expr(data, loc, variables, args)
    if typ != actual:
        reject("GRAPH_TYPE", loc, "Unexpected expression type.", expected=typ, actual=actual)
    return fn


def digest(data):
    canonical = json.dumps(data, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


class Graph:
    def __init__(self, spec):
        exact(spec, ("schema", "variables", "signals", "events"), "/")
        if type(spec["schema"]) is not int or spec["schema"] != 1:
            reject("GRAPH_SCHEMA", "/schema", "Expected schema 1.")
        self.defaults = {}
        self.types = {}
        for name, decl in mapping(spec["variables"], "/variables", 64).items():
            loc = "/variables/" + name
            exact(decl, ("type", "initial"), loc)
            if decl["type"] not in SCALARS:
                reject("GRAPH_TYPE", loc, "Unknown variable type.")
            self.types[name] = scalar(decl["initial"], loc + "/initial", decl["type"])
            self.defaults[name] = decl["initial"]
        self.signals = {
            name: signature(signature_data, "/signals/" + name)
            for name, signature_data in mapping(spec["signals"], "/signals", 32).items()
        }
        self.events = {name: self.compile_event(name, event)
                       for name, event in sorted(mapping(spec["events"], "/events", 32).items())}
        if not self.events:
            reject("GRAPH_SCHEMA", "/events", "Declare at least one event.")
        self.revision = digest(spec)

    def compile_event(self, name, event):
        loc = f"/events/{name}"
        exact(event, ("args", "entry", "nodes"), loc)
        args = signature(event["args"], loc + "/args")
        nodes = mapping(event["nodes"], loc + "/nodes", 128)
        entry = ident(event["entry"], loc + "/entry")
        if entry not in nodes:
            reject("GRAPH_REFERENCE", loc + "/entry", "Unknown entry node.")
        instructions = {}
        edges = {}
        for key, node in sorted(nodes.items()):
            path = loc + "/nodes/" + key
            op = node.get("op") if type(node) is dict else None
            if type(op) is not str or op not in OPS:
                reject("GRAPH_OPCODE", path, "Unknown node operation.")
            exact(node, ("op", *OPS[op]), path)
            targets = ("then", "else") if op == "branch" else ("next",) if op != "stop" else ()
            edges[key] = tuple(ident(node[keyword], path + "/" + keyword) for keyword in targets)
            for target in edges[key]:
                if target not in nodes:
                    reject("GRAPH_REFERENCE", path, "Unknown flow target.", target=target)
            if op == "branch":
                value = checked_expr(node["condition"], path + "/condition", self.types, args, "bool")
            elif op == "set":
                var = ident(node["var"], path + "/var")
                if var not in self.types:
                    reject("GRAPH_REFERENCE", path+"/var", "Unknown variable.", name=var)
                value = var, checked_expr(node["value"], path + "/value", self.types, args, self.types[var])
            elif op == "emit":
                signal = ident(node["signal"], path + "/signal")
                if signal not in self.signals:
                    reject("GRAPH_REFERENCE", path + "/signal", "Unknown signal.", name=signal)
                exact(node["payload"], self.signals[signal], path + "/payload")
                value = signal, {
                    field: checked_expr(node["payload"][field], path + "/payload/" + field, self.types, args, typ)
                    for field, typ in sorted(self.signals[signal].items())
                }
            else:
                value = None
            instructions[key] = op, value, edges[key]
        reached, active = set(), set()
        cycles = set()
        def visit(key):
            if key in active:
                cycles.add(key)
            if key in reached:
                return
            reached.add(key)
            active.add(key)
            for target in edges[key]:
                visit(target)
            active.remove(key)
        visit(entry)
        if reached != nodes.keys():
            reject("GRAPH_UNREACHABLE", loc + "/nodes", "Unreachable nodes.", nodes=sorted(nodes.keys()-reached))
        if not any(op == "stop" for op, _, _ in instructions.values()):
            reject("GRAPH_NO_EXIT", loc + "/nodes", "Event requires a reachable stop.")
        return args, entry, instructions, sorted(cycles)

    def inspect(self):
        return {
            "revision": self.revision,
            "variables": self.types,
            "signals": self.signals,
            "events": {
                name: {"args": args, "entry": entry, "nodes": len(instructions), "cycle_entries": cycles}
                for name, (args, entry, instructions, cycles) in self.events.items()
            },
        }

    def run(self, events, *, state=None, max_steps=1024, trace_limit=0):
        """Run as one isolated batch. Inputs are not mutated; failure returns no state/signals."""
        if type(max_steps) is not int or not 1 <= max_steps <= 10000:
            reject("GRAPH_LIMIT", "/max_steps", "Expected instruction budget 1–10000.")
        if type(trace_limit) is not int or not 0 <= trace_limit <= 10000:
            reject("GRAPH_LIMIT", "/trace_limit", "Expected trace size 0–10000.")
        if type(events) is not list or len(events) > 128:
            reject("GRAPH_SCHEMA", "/inputs", "Expected at most 128 event inputs.")
        if state is None:
            state = self.defaults
        exact(state, self.types, "/state")
        current = state.copy()
        for name, typ in self.types.items():
            scalar(current[name], "/state/" + name, typ)
        output, trace, steps = [], [], 0
        for index, item in enumerate(events):
            loc = f"/inputs/{index}"
            exact(item, ("event", "args"), loc)
            name = ident(item["event"], loc + "/event")
            if name not in self.events:
                reject("GRAPH_REFERENCE", loc + "/event", "Unknown input event.")
            types, node, instructions, _ = self.events[name]
            args = item["args"]
            exact(args, types, loc + "/args")
            for field, typ in types.items():
                scalar(args[field], loc + "/args/" + field, typ)
            while True:
                if steps >= max_steps:
                    reject("GRAPH_BUDGET", loc, "Instruction budget exhausted.",
                           event=name, node=node, steps=steps)
                steps += 1
                op, value, edges = instructions[node]
                row = dict(step=steps, event_index=index, event=name, node=node, op=op)
                if op == "set":
                    var, fn = value
                    old = current[var]
                    current[var] = fn(current, args)
                    row.update(variable=var, before=old, after=current[var])
                elif op == "emit":
                    signal, fields = value
                    out = dict(event_index=index, signal=signal,
                               payload={key: fn(current, args) for key, fn in fields.items()})
                    if len(output) >= 256:
                        reject("GRAPH_LIMIT", loc, "Signal budget exhausted.", event=name, node=node, steps=steps)
                    output.append(out)
                    row["signal"] = signal
                if op == "branch":
                    condition = value(current, args)
                    row["condition"] = condition
                    target = edges[0 if condition else 1]
                else:
                    target = edges[0] if edges else None
                row["next"] = target
                if len(trace) < trace_limit:
                    trace.append(row)
                if target is None:
                    break
                node = target
        return dict(revision=self.revision, state=current, signals=output,
                    steps=steps, trace=trace, trace_omitted=steps-len(trace))


def graph_diff(before, after):
    """Validate both versions, then report structural changes (no text evaluation)."""
    a, b = Graph(before), Graph(after)
    def compare(left, right, path):
        if type(left) is dict and type(right) is dict:
            for key in sorted(left.keys() | right.keys()):
                loc = path + "/" + key.replace("~", "~0").replace("/", "~1")
                if key not in left:
                    yield {"op": "add", "location": loc, "after": right[key]}
                elif key not in right:
                    yield {"op": "remove", "location": loc, "before": left[key]}
                else:
                    yield from compare(left[key], right[key], loc)
        # A boolean and an integer are distinct even inside compound expressions.
        elif digest(left) != digest(right):
            yield {"op": "replace", "location": path, "before": left, "after": right}
    return dict(before_revision=a.revision, after_revision=b.revision,
                changes=list(compare(before, after, "")))


def read_json(path):
    # Do not block on named pipes; this CLI loads ordinary local files only.
    import os
    import stat
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                reject("GRAPH_INPUT", str(path), "Not a regular file.")
            data = handle.read(256 * 1024 + 1)
    except OSError as error:
        reject("GRAPH_INPUT", str(path), f"Could not read file: {error.strerror}")
    if len(data) > 256 * 1024:
        reject("GRAPH_LIMIT", str(path), "Input file exceeds 256 KiB.")
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                reject("GRAPH_INPUT", str(path), "Duplicate JSON key.")
            result[key] = value
        return result
    def invalid_constant(_):
        reject("GRAPH_INPUT", str(path), "Nonstandard JSON constant.")
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=unique_pairs,
                          parse_constant=invalid_constant)
    except (ValueError, RecursionError) as error:
        if isinstance(error, GraphError):
            raise
        reject("GRAPH_INPUT", str(path), "Invalid UTF-8 JSON.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    command = parser.add_subparsers(dest="operation", required=True)
    for name in ("inspect", "run", "diff"):
        task = command.add_parser(name)
        task.add_argument("graph", type=Path)
        if name == "run":
            task.add_argument("inputs", type=Path)
            task.add_argument("--state", type=Path)
            task.add_argument("--max-steps", type=int, default=1024)
            task.add_argument("--trace", type=int, default=0, metavar="MAX_ROWS")
        if name == "diff":
            task.add_argument("after", type=Path)
    args = parser.parse_args(argv)
    try:
        spec = read_json(args.graph)
        if args.operation == "diff":
            result = graph_diff(spec, read_json(args.after))
        else:
            graph = Graph(spec)
            if args.operation == "inspect":
                result = graph.inspect()
            else:
                state = None if args.state is None else read_json(args.state)
                if args.state is not None and type(state) is not dict:
                    reject("GRAPH_SCHEMA", "/state", "Expected state object.")
                result = graph.run(read_json(args.inputs), state=state,
                                   max_steps=args.max_steps, trace_limit=args.trace)
        print(json.dumps(dict(ok=True, result=result), sort_keys=True))
        return 0
    except GraphError as error:
        print(json.dumps(dict(ok=False, diagnostic=error.diagnostic), sort_keys=True))
        return 2


if __name__ == "__main__":
    sys.exit(main())
