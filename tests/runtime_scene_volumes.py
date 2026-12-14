"""Play the actual Ronda Neon route through authored areas; no trigger mock."""
from copy import deepcopy
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demos/portable/ronda-neon"
SCENE = "route.scene.json"
PHASE = 120
TOTAL = 200
KEYS = {"left": 1, "right": 2, "up": 4, "down": 8, "jump": 16, "interact": 32}


def write(path, doc):
    path.write_text(json.dumps(doc, ensure_ascii=False) + "\n", encoding="utf-8")


def read(path):
    return json.loads(path.read_bytes())


def fixture(install_dir):
    shutil.copytree(DEMO, install_dir)
    project = read(install_dir / "project.json")
    rows = [
        {"id": "early", "label": "Início da caminhada", "min": [84, 112], "max": [110, 120]},
        {"id": "zone-z", "label": "Primeiro volume desta região", "min": [132, 77], "max": [177, 90]},
        {"id": "zone-a", "label": "Segundo volume desta região", "min": [132, 77], "max": [177, 90]},
        {"id": "edge-touch", "label": "Toque na borda não entra", "min": [85, 120], "max": [105, 130]},
        {"id": "out-of-world", "label": "Área distante", "min": [-140, -160], "max": [-90, -120]},
    ]
    scene = {
        "version": 1,
        "nodes": [{"id": "Marca de entrada", "local": {"position": [132, 80]}}],
        "editor_geometry": {
            "version": 1, "volumes": rows,
            "splines": [{"id": "route", "label": "Guia visual", "closed": False, "points": [[20, 10], [240, 90]]}],
        },
    }
    write(install_dir / SCENE, scene)
    return project, scene


def segment(original, start):
    current = []
    for event in original["events"]:
        if event["frame"] <= start:
            current = event["keys"]
    return {"events": [{"frame": 0, "keys": current}, *(
        {**event, "frame": event["frame"] - start}
        for event in original["events"] if event["frame"] > start
    )]}


def overlaps(aabb, volume):
    x, y, w, h = aabb
    a, b = volume["min"]
    c, d = volume["max"]
    return x < c and x + w > a and y < d and y + h > b


def mask_rows(input_doc, count):
    keyed = {row["frame"]: row["keys"] for row in input_doc["events"]}
    current = []
    for frame in range(count):
        current = keyed.get(frame, current)
        yield sum(KEYS[key] for key in current)


def exercise(engine, portable=None, fixture_dir=None):
    with tempfile.TemporaryDirectory(prefix="mossrail-live-volumes-") as directory:
        root = Path(directory)
        project = root / "ronda"
        original, level = fixture(project)
        project_doc, authored = project / "project.json", project / SCENE
        controls = project / "input.json"

        def call(*args, code=0):
            proc = subprocess.run([engine, *map(str, args)], text=True, capture_output=True, timeout=40)
            assert proc.returncode == code, (args, proc.stdout, proc.stderr)
            return proc

        def run(name, *args, frames=TOTAL, input_path=controls):
            out = root / name
            call("--project", project, "--headless", 1, "--ecs", 1,
                 "--frames", frames, "--input", input_path, "--out", out, *args)
            telemetry = (out / "telemetry.json").read_bytes()
            return telemetry, json.loads(telemetry)["frames"], (out / "world.ecs.json").read_bytes()

        plain, baseline, before_world = run("no_scene")
        write(project_doc, {**original, "collision_scene": SCENE})
        empty = deepcopy(level)
        empty["editor_geometry"]["volumes"].clear()
        write(authored, empty)
        assert run("spline_only")[0] == plain, "guide-only scenes must not change legacy telemetry"
        write(authored, level)
        _, enriched, after_world = run("volumes")
        assert before_world == after_world, "areas are sensors, not ECS colliders"
        assert enriched[-1]["goal"]
        rows = level["editor_geometry"]["volumes"]
        prior = set()
        changes = []
        for ref, current in zip(baseline, enriched, strict=True):
            active = [area["id"] for area in rows if overlaps(ref["entities"][0]["aabb"], area)]
            assert current["active_volumes"] == active
            now = set(active)
            expected = [{"type": "volume_enter" if i in now else "volume_exit", "volume": i,
                         "actor": ref["entities"][0]["id"]}
                        for area in rows if (i := area["id"]) in prior ^ now]
            assert current["events"] == ref["events"] + expected
            changes.extend((ref["frame"], event["type"], event["volume"]) for event in expected)
            assert {key: value for key, value in current.items() if key not in {"active_volumes", "events"}} == {
                key: value for key, value in ref.items() if key != "events"
            }, "areas must not change any movement, collisions or ordinary state"
            prior = now
        assert changes[0] == (0, "volume_enter", "early")
        assert {entry[2] for entry in changes} == {"early", "zone-a", "zone-z"}
        assert set(entry[1] for entry in changes) == {"volume_enter", "volume_exit"}
        assert enriched[PHASE]["active_volumes"] == ["zone-z", "zone-a"]

        saves = ("--save-root", root / "saves", "--save-slot", "volumes")
        _, initial, _ = run("first", *saves, frames=PHASE)
        resumed_input = root / "continue.json"
        write(resumed_input, segment(read(controls), PHASE))
        _, rest, resumed_world = run("rest", *saves, "--resume", 1, frames=TOTAL-PHASE, input_path=resumed_input)
        assert initial + rest == enriched and resumed_world == after_world

        write(authored, {**level, "editor_geometry": {**level["editor_geometry"], "volumes": [
            {**row, "min": [row["min"][0]+1, row["min"][1]]} for row in rows
        ]}})
        assert "MR_SAVE_PROJECT" in call("--project", project, "--frames", 1, "--headless", 1,
            "--out", root / "wrong-version", *saves, "--resume", 1, code=1).stderr

        def bad(mutate, message):
            attempt = deepcopy(level)
            mutate(attempt["editor_geometry"])
            write(authored, attempt)
            assert message in call("--validate", project, code=1).stderr

        bad(lambda x: x.update(version=2), "editor_geometry: expected version 1")
        bad(lambda x: x["volumes"][0].update(max=x["volumes"][0]["min"]), "width and height")
        bad(lambda x: x["volumes"][0].update(label="leading whitespace "), "invalid feature ID or label")
        bad(lambda x: x["volumes"][0].update(min=[True, 0]), "editor_geometry x")
        bad(lambda x: x["volumes"][0].update(max=[1000001, 9]), "editor_geometry x")
        bad(lambda x: x["volumes"][0].update(id=x["splines"][0]["id"]), "duplicate feature ID")
        bad(lambda x: x.update(volumes=x["volumes"]*7), "expected array of 0..32")
        write(authored, level)

        if portable:
            masks = "\n".join(map(str, mask_rows(read(controls), TOTAL))) + "\n"
            proc = subprocess.run([portable], input=masks, text=True, capture_output=True, timeout=40)
            assert proc.returncode == 0, proc.stderr
            ticks = [json.loads(line)["state"] for line in proc.stdout.splitlines()]
            state = [{k: v for k, v in row.items() if k != "warnings"} for row in ticks]
            reference = [{k: v for k, v in row.items() if k != "warnings"} for row in enriched]
            assert state == reference
        if fixture_dir:
            fixture_dir.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(project, fixture_dir)
        print(json.dumps({"ok": True, "frames": TOTAL, "actual_transitions": changes,
                          "unchanged_world": True, "resume_exact": True, "portable": bool(portable)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", type=Path)
    parser.add_argument("--portable", type=Path, help="optional oficina-replay built from the same fixture")
    parser.add_argument("--emit-fixture", type=Path, help="new directory with project sources for portable build")
    args = parser.parse_args()
    exercise(args.engine.resolve(), args.portable.resolve() if args.portable else None, args.emit_fixture)
