#!/usr/bin/env python3
"""Benchmark the actual response budget of bounded, equivalent Mossrail tasks."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CLAREIRA = ROOT / "demos/scene-visual/clareira.json"
MOSSRAIL = ROOT / "mossrail"
FIELDS = "id,parent,local,world,has_sprite,has_motion,collider2d,collider2d_world"
SCHEMA = "mossrail.agent-efficiency/v1"


def require(test, why):
    if not test:
        raise ValueError(why)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encoded(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


class Meter:
    def __init__(self):
        self.messages = []

    def add(self, label, raw, source="cli_stdout"):
        raw.decode("utf-8", errors="strict")
        self.messages.append({
            "label": label, "source": source, "utf8_bytes": len(raw),
            "estimate_ceil_utf8_bytes_per_4": (len(raw) + 3) // 4, "sha256": sha(raw),
        })

    def run(self, label, cmd, *args):
        raw = execute(cmd, *args)
        self.add(label, raw)
        return json.loads(raw)

    def report(self):
        calls = sum(x["source"] == "cli_stdout" for x in self.messages)
        return {
            "calls": calls, "file_reads": len(self.messages) - calls,
            "messages": self.messages,
            "utf8_bytes": sum(x["utf8_bytes"] for x in self.messages),
            "estimate_ceil_utf8_bytes_per_4": sum(x["estimate_ceil_utf8_bytes_per_4"] for x in self.messages),
        }


def execute(cmd, *args):
    run = subprocess.run([*cmd, *args], cwd=ROOT, capture_output=True, check=False, timeout=30)
    if run.returncode or run.stderr:
        diagnostic = (run.stderr or run.stdout).decode("utf-8", errors="replace").strip()
        raise ValueError(f"CLI failed ({run.returncode}): {diagnostic[:500]}")
    return run.stdout


def pages(meter, cli, params, revision, limit, total_expected):
    rows = []
    offset = 0
    # Four-node fixture. Hard bound on pages rejects a broken cursor instead of looping.
    for i in range(4):
        doc = meter.run(f"page-{i+1}", cli, *params, "--limit", str(limit), "--offset", str(offset))
        require(doc["revision"] == revision and doc["total"] == total_expected, "page revision or total changed")
        rows.extend(doc["rows"])
        next_ = doc["next_offset"]
        if next_ is None:
            require(len(rows) == total_expected, "pagination omitted or duplicated rows")
            return rows
        require(next_ == offset + limit and len(doc["rows"]) == limit, "invalid page cursor")
        offset = next_
    raise ValueError("too many pages")


def compare(task, fixture, full, lean, expected, actual):
    require(expected == actual, f"{task} answers diverged")
    baseline = full.report()
    selective = lean.report()
    delta = baseline["utf8_bytes"] - selective["utf8_bytes"]
    require(baseline["utf8_bytes"] and selective["utf8_bytes"], "empty response budget")
    return {
        "id": task, "fixture": fixture, "equivalent_answer": True, "answer_sha256": sha(encoded(actual)),
        "answer_items": len(actual), "verbose": baseline, "selective": selective,
        "saved_utf8_bytes": delta, "saved_utf8_ppm": delta * 1_000_000 // baseline["utf8_bytes"],
        "additional_cli_calls": selective["calls"] - baseline["calls"],
    }


def sprite_positions(cli, source):
    full, lean = Meter(), Meter()
    revision = sha(source)
    base = full.run("all-node-fields", cli, "query", "clareira.json", "--fields", FIELDS,
                    "--expected-revision", revision)
    require(base["revision"] == revision and base["next_offset"] is None, "verbose view incomplete")
    expected = [{k: r[k] for k in ("id", "world")} for r in base["rows"] if r["has_sprite"]]
    selected = pages(lean, cli, ("query", "clareira.json", "--has", "sprite", "--fields", "id,world",
                                 "--expected-revision", revision), revision, 2, len(expected))
    require(len(expected) == 3, "fixture sprite count changed")
    return compare("scene.sprite_world_positions", "demos/scene-visual/clareira.json", full, lean, expected, selected)


def local_transform_delta(cli, workspace, base):
    full, lean = Meter(), Meter()
    source = workspace / "clareira.json"
    revision = sha(base)
    operations = [{"op":"set_local", "id":"Fundo original", "local":{"position":[12,0]}},
                  {"op":"set_local", "id":"Batedora", "local":{"position":[322,174]}}]
    (workspace / "ops.json").write_bytes(encoded(operations))
    change = json.loads(execute(cli, "scene", "apply", source.name, "--ops", "ops.json", "--expected-revision", revision))
    after = source.read_bytes()
    updated = sha(after)
    require(updated != revision and change["after"] == updated, "scene edit failed")
    full.add("before-source-snapshot", base, "file_utf8")
    full.add("after-source-snapshot", after, "file_utf8")
    def locals_(raw):
        return {r["id"]: {"position":r.get("local",{}).get("position",[0,0]),
                          "rotation_degrees":r.get("local",{}).get("rotation_degrees",0),
                          "scale":r.get("local",{}).get("scale",[1,1])} for r in json.loads(raw)["nodes"]}
    left, right = locals_(base), locals_(after)
    require(left.keys() == right.keys(), "unexpected insertion or deletion")
    expected = [{"id": k, "kind": "changed", "fields":{"local":{"before":left[k], "after":right[k]}}}
                for k in sorted(left) if left[k] != right[k]]
    selected = pages(lean, cli, ("scene", "diff", source.name, "--base-revision", revision,
                                 "--expected-revision", updated, "--kind", "changed", "--fields", "local"),
                     updated, 1, len(expected))
    require(len(expected) == 2, "fixture transaction changed unexpected nodes")
    return compare("scene.changed_local_transforms", "demos/scene-visual/clareira.json", full, lean, expected, selected)


def ecs_summary(engine, workspace):
    full, lean = Meter(), Meter()
    world = {"version":1, "slots":[[1,True] for _ in range(120)], "types":{
        "Position":{"fields":{"x":"number","y":"number"}, "rows":[[i,{"x":i,"y":2*i}] for i in range(120)]},
        "Label":{"fields":{"title":"string"}, "rows":[[i,{"title":f"Rótulo Onça {i}"}] for i in range(120)]},
    }}
    fixture = workspace / "ecs.json"
    fixture.write_bytes(encoded({"version":1,"world":world,
                                 "ops":[{"op":"query","all":["Position"],"select":["Label"],"limit":3,"offset":63}]}))
    cmd = (str(engine),)
    base = full.run("query-with-world-serialization", cmd, "ecs", "apply", str(fixture))
    short = lean.run("query-summary-without-world", cmd, "ecs", "apply", str(fixture), "--summary")
    require(base.get("ok") and short.get("ok") and "world" in base and "world" not in short,
            "ecs summary did not change output scope")
    expected, actual = base["results"], short["results"]
    rows = actual[0]["rows"]
    require(actual[0]["total"] == 120 and len(rows) == 3, "ecs query count changed")
    require([r["components"]["Label"]["title"] for r in rows] == [f"Rótulo Onça {i}" for i in (63,64,65)],
            "ecs rows changed")
    return compare("ecs.query_without_world", "deterministic-120-entity-native-world", full, lean, expected, actual)


def benchmark(engine):
    with tempfile.TemporaryDirectory(prefix="mossrail-efficiency-") as directory:
        tmp = Path(directory)
        base = CLAREIRA.read_bytes()
        (tmp / "clareira.json").write_bytes(base)
        cli = (str(MOSSRAIL), "--workspace", str(tmp), "--engine", str(engine))
        cases = [sprite_positions(cli, base), local_transform_delta(cli, tmp, base), ecs_summary(engine, tmp)]
    return {"schema": SCHEMA, "ok": True, "tokenizer": None, "provider_tokens": None,
            "measurement": "Actual UTF-8 response bytes, including JSON formatting and final newline or raw snapshots.",
            "estimator": "Sum ceil(UTF-8 bytes / 4) per response or snapshot; deliberately not model/provider tokens.",
            "excluded": ["request bytes", "common setup/write acknowledgement", "inference", "latency",
                         "RPC/MCP framing", "cache hit or provider billing assumptions"],
            "tasks": cases}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, default=ROOT / "build/engine")
    args = parser.parse_args(argv)
    try:
        result = benchmark(args.engine.resolve())
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(json.dumps({"schema":SCHEMA,"ok":False,"diagnostic":str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
