#!/usr/bin/env python3
"""Run only the literal, pinned PT-BR agent recipes and verify their real outputs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs/GUIAS-AGENTES.md"
# Reviewed first-party snippet bodies. A docs edit is NOT automatically
# authorized as shell code: review the diff before updating its pin here.
PINS = {
    "discovery": "f962fece832f3b87cf44ac1700b01108c351735c07e8d4223b29a5d9ab637c10",
    "templates": "066dddf6026e8078ccf112db6c7f37ea33b3961815a12fbf3ecdb8e2cab4e005",
    "space3d": "275a4ce41762e6be7b20f7113be09d33c695323ed6d6d9f2f607fbc0763f152b",
    "transaction": "146a746f5927450b76b8111aa4a5715944f10c39f91d33b55b9e1303655df799",
    "debugging": "85bae895d02ab2558e6c5bb9049b01777eecec0cf73588d700c57308c8047217",
    "optimization": "3eff02133fd98c926e15450bd47f6cc6d0a5c522e9dabd33cf033f34c1cfdf58",
    "migration": "94063116c8452ab067bceee5338ea2a57e0094f766c79b5772211ac406188d43",
    "packaging": "043d39559021236bff60e7bd9cc89dd1c5c1b7224844d1631d5d954d56f7d335",
}


def parse_recipes():
    raw = GUIDE.read_text(encoding="utf-8")
    entries = re.findall(r"^<!-- mossrail-recipe: ([a-z0-9-]+) -->\n~~~sh\n(.*?)^~~~$", raw, re.S | re.M)
    if len(entries) != raw.count("<!-- mossrail-recipe:") or len(entries) != len(PINS):
        raise ValueError("missing or malformed recipe")
    if len({name for name, _ in entries}) != len(entries):
        raise ValueError("duplicate recipe ID")
    actual = {name: hashlib.sha256(body.encode()).hexdigest() for name, body in entries}
    if actual != PINS:
        raise ValueError(f"recipe not pinned after review: {sorted(actual.keys() ^ PINS.keys()) or 'changed body'}")
    return dict(entries)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def goal(lab, name, frames):
    path = lab / name / "telemetry.json"
    data = read(path)
    assert data["frame_count"] == len(data["frames"]) == frames
    assert data["visual_diagnostics"] is False and data["frames"][-1]["goal"] is True
    assert any(event["type"] == "goal" for tick in data["frames"] for event in tick["events"])
    return hashlib.sha256(path.read_bytes()).hexdigest()


def output(name, lab):
    if name == "discovery":
        caps, schema, scene = (read(lab / (name + ".json")) for name in ("capabilities", "schema", "scene"))
        assert caps["model_required"] is False and "jsonrpc-stdio" in caps["transport"]
        assert isinstance(schema, dict) and schema.get("version")
        assert scene["nodes"] >= 4 and re.fullmatch("[a-f0-9]{64}", scene["revision"])
        return {"local": True, "schemas": True, "scene_nodes": scene["nodes"]}
    if name == "templates":
        return {name: goal(lab, name + "-run", frames) for name, frames in
                (("platformer", 120), ("topdown-rpg", 192), ("roguelike", 120))}
    if name == "space3d":
        initial, movement, ended = [json.loads(line) for line in (lab / "space.jsonl").read_text().splitlines()]
        assert initial["dimension"] == 3 and initial["size"] == [320, 180]
        assert movement["ok"] and ended["end"] is True
        assert abs(movement["state"]["position"][0] - 1.7) < 1e-5
        assert {"axis": 0, "box": "Poste"} in movement["state"]["hits"]
        assert "indexed_frame" not in movement
        return {"dimension": 3, "blocked_x": movement["state"]["position"][0]}
    if name == "transaction":
        first, second, plan, commit, diff, undo = (read(lab / (name + ".json")) for name in
                                                 ("page-1", "page-2", "plan", "commit", "diff", "undo"))
        assert first["next_offset"] == 1 and first["revision"] == second["revision"]
        assert all(set(row) == {"id", "world"} for page in (first, second) for row in page["rows"])
        assert plan["dry_run"] and plan["after"] == commit["after"] and not commit.get("dry_run", False)
        assert [r["id"] for r in diff["rows"]] == ["Onça"]
        assert undo["reverts"] == commit["transaction"] and undo["after"] == first["revision"]
        assert (lab / "scene.json").read_bytes() == (lab / "before.json").read_bytes()
        return {"projected_pages": 2, "dry_run": True, "diff": "Onça", "byte_exact_undo": True}
    if name == "debugging":
        r = read(lab / "diff.json")
        assert r["ok"] and r["first_difference"] is None
        a, b = (goal(lab, name, 200) for name in ("primeira", "segunda"))
        assert a == b
        return {"identical_ticks": 200, "telemetry_sha256": a}
    if name == "optimization":
        r = read(lab / "benchmark.json")
        assert r["ok"] and r["passed_cases"] == 3
        return {"observational_benchmark_cases": r["passed_cases"]}
    if name == "migration":
        r = read(lab / "check.json")
        assert r["ok"] and (lab / "novo-projeto" / "mossrail.lock").is_file()
        return {"strict_lock_verified": True, "telemetry_sha256": goal(lab, "depois", 200)}
    if name == "packaging":
        r = read(lab / "layout.json")
        assert r["section"] == 70 and r["scope"] == "archive_extracted" and r["subsystems_certified"] is False
        assert (lab / "mossrail-source.tar.gz").stat().st_size > 0
        return {"source_archive_only": True, "namespaces": r["namespaces"]}
    raise AssertionError(f"recipe missing an output oracle: {name}")


def main():
    if not __debug__:
        raise RuntimeError("Recipe receipts require output assertions; run without Python -O.")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("engine", type=Path, nargs="?", default=ROOT / "build/engine")
    p.add_argument("--case", choices=tuple(PINS))
    args = p.parse_args()
    recipes = parse_recipes()  # Qualify all bodies before running any of them.
    env = os.environ.copy()
    env.update(ENGINE=str(args.engine.resolve(strict=True)), PYTHONUTF8="1",
               LC_ALL="C.UTF-8", TZ="UTC")
    for name, script in recipes.items():
        if args.case and name != args.case:
            continue
        with tempfile.TemporaryDirectory(prefix="mossrail-recipe-") as lab:
            out = subprocess.run(["/bin/sh", "-eu", "-c", script], cwd=ROOT,
                                 env={**env, "LAB": lab}, stdin=subprocess.DEVNULL, capture_output=True,
                                 text=True, timeout=90, check=False)
            assert out.returncode == 0, (name, out.returncode, out.stdout[-2000:], out.stderr[-2000:])
            print(json.dumps({"recipe": name, "proof": output(name, Path(lab))}, ensure_ascii=False,
                             sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
