#!/usr/bin/env python3
"""Run native Ronda Neon with imported declarative visual graph data."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demos/portable/ronda-neon"
SOURCE = ROOT / "fixtures/visual-script/ronda-neon.json"
EDITOR_LABEL = 'Etiqueta de revisão: {"op":"emit","status":"rascunho"}'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", nargs="?", type=Path, default=ROOT / "build/engine")
    engine = parser.parse_args().engine.resolve()

    def call(*args, code=None):
        result = subprocess.run([str(engine), *map(str, args)], cwd=ROOT, timeout=35,
                                capture_output=True, text=True)
        assert result.returncode == (1 if code else 0), (result.returncode, result.stderr)
        if code:
            assert code in result.stderr, result.stderr
        return result

    def validate(graph, **kwargs):
        return call("--validate", DEMO/"project.json", "--input", DEMO/"input.json",
                    "--visual-graph", graph, **kwargs)

    def run(output, *extra, **kwargs):
        return call("--project", DEMO/"project.json", "--input", DEMO/"input.json",
                    "--frames", "200", "--out", output, "--headless", "1",
                    "--ecs", "1", *extra, **kwargs)

    imported = json.loads(SOURCE.read_bytes())
    imported["signals"]["objective_complete"]["editor_label"] = "text"
    goal = imported["events"]["goal"]["nodes"]
    goal["signal"]["payload"]["editor_label"] = {"const": EDITOR_LABEL}

    with tempfile.TemporaryDirectory(prefix="mossrail-import-native-") as temp:
        scratch = Path(temp)

        def store(name, document):
            dest = scratch/name
            dest.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
            return dest

        supplied = store("reviewed.json", imported)
        original = supplied.read_bytes()
        assert EDITOR_LABEL not in validate(supplied).stdout
        baseline = scratch/"baseline"
        observed = scratch/"observed"
        run(baseline)
        run(observed, "--visual-graph", supplied)
        assert supplied.read_bytes() == original
        assert {p.name for p in observed.iterdir()} == {p.name for p in baseline.iterdir()} | {"visual-graph.json"}
        for name in ("telemetry.json", "world.ecs.json"):
            assert (observed/name).read_bytes() == (baseline/name).read_bytes(), name
        report = json.loads((observed/"visual-graph.json").read_bytes())
        assert report == {
            "last_frame": 199, "total_signals": 1,
            "state": {"briefed": True, "completed": True, "goal_frame": 178, "steps_walked": 9},
            "recent_signals": [{"event_index": 0, "frame": 178, "signal": "objective_complete",
                                "payload": {"frame": 178, "step_events": 9, "editor_label": EDITOR_LABEL}}],
        }, report

        unsupported = deepcopy(imported)
        unsupported["events"]["goal"]["nodes"]["signal"] = {"op": "editor_note", "label": "Rascunho"}
        metadata = {**imported, "editor": {"label": EDITOR_LABEL}}
        existing = scratch/"existing"
        existing.mkdir()
        (existing/"user.txt").write_bytes(b"preserve this pre-existing artifact")
        for name, document, expected in (("opcode", unsupported, "GRAPH_OPCODE"),
                                         ("metadata", metadata, "GRAPH_SCHEMA")):
            bad = store(name+".json", document)
            failed = scratch/("out-"+name)
            validate(bad, code=expected)
            run(failed, "--visual-graph", bad, code=expected)
            assert not failed.exists()
            run(existing, "--visual-graph", bad, code=expected)
            assert sorted(p.name for p in existing.iterdir()) == ["user.txt"]
            assert (existing/"user.txt").read_bytes() == b"preserve this pre-existing artifact"

    print("Native graph boundary: 200 unchanged game frames; one typed editorial label; unknown opcode/metadata denied before outputs.")


if __name__ == "__main__":
    main()
