#!/usr/bin/env python3
"""Exercise real linked-prefab commands and native resolution on exported graphs."""
from __future__ import annotations
import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools/mossrail_linked_prefabs.py"
DISPATCH = "--dispatcher" in sys.argv[1:]
POSITIONAL = [arg for arg in sys.argv[1:] if arg != "--dispatcher"]
ENGINE = (Path(POSITIONAL[0]) if POSITIONAL else ROOT / "build/engine").resolve()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False) + "\n", encoding="utf-8")


def node(id, parent=None, at=(0, 0)):
    return {"id": id, "parent": parent, "local": {"position": list(at)}}


def call(work, *argv, code=None):
    shared = ["--workspace", str(work), "--engine", str(ENGINE)]
    route = [str(ROOT/"mossrail"), *shared, "prefab"] if DISPATCH else [sys.executable, str(CLI), *shared]
    p = subprocess.run([*route, *argv], capture_output=True, timeout=15, check=False)
    if code:
        assert p.returncode == 2 and not p.stdout, (p.returncode, p.stdout, p.stderr)
        err = json.loads(p.stderr)["diagnostic"]
        assert err["code"] == code, (code, err)
        return err
    assert p.returncode == 0 and not p.stderr, (p.returncode, p.stdout, p.stderr)
    return p.stdout


def native(scene):
    proc = subprocess.run([str(ENGINE), "scene-graph", "resolve", str(scene)], capture_output=True,
                          timeout=15, check=True)
    return {node["id"]: node for node in json.loads(proc.stdout)["nodes"]}


def main():
    with tempfile.TemporaryDirectory(prefix="mossrail-prefabs-") as temp:
        work = Path(temp)
        (work / "library").mkdir()
        layer = work / "base.json"
        source = work / "library/lanterna.json"
        pins = work / "links.json"
        resolved = work / "built.json"
        write(layer, {"version": 1, "nodes": [node("stage", at=(100, 200)), node("prop", "stage")]})
        png = (ROOT / "fixtures/workshop/courier-front.png").read_bytes()
        width, height = struct.unpack(">2I", png[16:24])
        sprite = {"data": "data:image/png;base64,"+base64.b64encode(png).decode(),
                  "frame_width": width, "frame_height": height, "frames": 1, "fps": 8, "pivot": [0, 0]}
        pivot = {**node("luz", "poste", (3, 4)), "collider2d": {"box": [-1, -2, 3, 4], "layer": 2, "mask": 0}}
        prefab = {"version": 1, "nodes": [node("poste", at=(2, 3)), pivot],
                  "visual": {"sprites": {"luz": sprite}, "motion": {
                      "duration": 2, "tracks": {"luz": [{"t": 0, "local": {"position": [3, 4]}}]}}}}
        write(source, prefab)
        pin = json.loads(call(work, "pin", "library/lanterna.json"))
        assert pin == {"path": "library/lanterna.json", "sha256": sha(source)}
        definition = {"schema": "mossrail.linked-prefabs/v1", "scene": json.loads(call(work, "pin", "base.json")),
                      "instances": [
                          {"id": "salão", "parent": "stage", "source": pin, "local": {"position": [10, 20]}},
                          {"id": "pátio", "parent": None, "source": pin,
                           "local": {"position": [1, 2], "rotation_degrees": 90}},
                      ]}
        write(pins, definition)
        originals = {p: sha(p) for p in (layer, source, pins)}
        first = call(work, "materialize", "links.json")
        assert first == call(work, "materialize", "links.json")
        assert all(sha(p) == digest for p, digest in originals.items())
        report = json.loads(call(work, "validate", "links.json"))
        assert report["materialized_sha256"] == hashlib.sha256(first).hexdigest()
        assert [r["root"] for r in report["linked"]] == ["salão::poste", "pátio::poste"]
        resolved.write_bytes(first)
        frame = native(resolved)
        assert frame["salão::luz"]["world"][4:] == [115, 227]
        assert abs(frame["pátio::luz"]["world"][4]+6) < 1e-8
        assert abs(frame["pátio::luz"]["world"][5]-7) < 1e-8
        assert frame["salão::luz"]["collider2d_world"]["box"] == [114, 225, 3, 4]
        key_map = json.loads(first)["visual"]
        assert key_map["sprites"]["salão::luz"] == sprite == key_map["sprites"]["pátio::luz"]
        assert key_map["motion"]["tracks"]["pátio::luz"] == prefab["visual"]["motion"]["tracks"]["luz"]

        prefab["nodes"][1]["local"]["position"] = [13, 4]
        write(source, prefab)
        err = call(work, "validate", "links.json", code="MR_PREFAB_DRIFT")
        assert err["actual"] == sha(source) and err["expected"] == pin["sha256"]
        call(work, "repin", "links.json", "--path", "library/lanterna.json", "--expect-old", "1"*64,
             code="MR_PREFAB_REVISION")
        proposed = call(work, "repin", "links.json", "--path", "library/lanterna.json", "--expect-old", pin["sha256"])
        assert sha(pins) == originals[pins]
        updated = json.loads(proposed)
        assert [i["source"]["sha256"] for i in updated["instances"]] == [sha(source)] * 2
        (work/"next.json").write_bytes(proposed)
        resolved.write_bytes(call(work, "materialize", "next.json"))
        assert native(resolved)["salão::luz"]["world"][4:] == [125, 227]

        envelope = work / "negative.json"
        bad = copy.deepcopy(updated)
        bad["instances"][0]["source"]["path"] = "../library/lanterna.json"
        write(envelope, bad)
        call(work, "validate", envelope.name, code="MR_PATH")
        os.symlink("lanterna.json", work/"library/alias.json")
        bad["instances"][0]["source"]["path"] = "library/alias.json"
        write(envelope, bad)
        call(work, "validate", envelope.name, code="MR_ASSET_NOT_PLAIN_FILE")
        bad = copy.deepcopy(updated)
        bad["instances"][0]["id"] = "stage"
        write(envelope, bad)
        call(work, "materialize", envelope.name, code="MR_PREFAB_COLLISION")
        bad["instances"][0]["id"] = "fresh"
        bad["instances"][0]["parent"] = "pátio"
        write(envelope, bad)
        call(work, "validate", envelope.name, code="MR_PREFAB_PARENT")
        bad["instances"][0]["source"] = updated["scene"]
        write(envelope, bad)
        call(work, "validate", envelope.name, code="MR_PREFAB_CYCLE")
        long = "á" * 64
        bad = copy.deepcopy(updated)
        bad["instances"][0]["id"] = long
        write(envelope, bad)
        proof = json.loads(call(work, "validate", envelope.name))
        assert len(proof["linked"][0]["root"].encode("utf-8")) <= 128
    print("Linked prefabs: deterministic native output; two branches, exact pins, repin, sprite/pose/collision, no input writes, containment and graph negatives.")


if __name__ == "__main__":
    main()
