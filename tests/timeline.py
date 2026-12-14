#!/usr/bin/env python3
"""Terminal-level interpolation, wrap semantics and validation regressions."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

engine = Path(sys.argv[1]).resolve()
fixture = Path(__file__).resolve().parents[1] / "fixtures/timeline/field-signal.json"

def command(*args, success=True):
    result = subprocess.run([str(engine), "timeline", *map(str, args)], capture_output=True, text=True, timeout=12)
    assert (result.returncode == 0) == success, (result.args, result.stdout, result.stderr)
    return result.stdout.strip()

def sample(file, time, previous=None):
    return json.loads(command("sample", file, time, *([] if previous is None else [previous])))

assert command("validate", fixture) == "valid"
assert "FROM" in command("--help")
assert sample(fixture, .5)["values"] == {"gate.x": 6, "signal.lit": 0, "banner.wind": .125}
assert sample(fixture, .75)["values"]["signal.lit"] == 1
assert sample(fixture, 1.25)["values"] == {"gate.x": 13.25, "signal.lit": 1, "banner.wind": .421875}
assert sample(fixture, 2)["time"] == 0
assert sample(fixture, 2.5)["values"] == sample(fixture, .5)["values"]
events = sample(fixture, 2.75, -1)["events"]
assert [(e["name"], e["time"], e["payload"]) for e in events] == [
    ("reset", 0, ""), ("lantern", .75, ""), ("ready", 1, "gate"), ("sound", 1, "hinge"),
    ("reset", 2, ""), ("lantern", 2.75, ""),
]
assert sample(fixture, 2.75, 2)["events"] == [{"name": "lantern", "time": 2.75, "payload": ""}]
assert sample(fixture, 2.75, 2.75)["events"] == []
with TemporaryDirectory() as tmp:
    path = Path(tmp) / "clip.json"
    def write(data):
        path.write_text(json.dumps(data), encoding="utf8")
        return path
    data = json.loads(fixture.read_text())
    data["loop"] = False
    data["markers"].append({"name": "complete", "time": 2})
    check = sample(write(data), 5, 1.2)
    assert check["values"]["gate.x"] == 20 and check["time"] == 2
    assert check["events"] == [{"name": "complete", "time": 2, "payload": ""}]
    data["loop"] = True
    command("validate", write(data), success=False)  # Exclusive end while looping.
    data = {"version":1,"duration":.1,"loop":True,"tracks":[],
            "markers":[{"time":0,"name":"boundary"}]}
    assert sample(write(data), .3, .2)["time"] == 0
    assert len(sample(path, .3, .2)["events"]) == 1
    assert not sample(path, .31, .3)["events"]
    command("sample", path, 1000.1, 0, success=False)  # Upper bound protects bulk event queries.
    data["tracks"]=[{"property":"x","keys":[{"time":0,"value":0},{"time":0,"value":1}]}]
    command("validate", write(data), success=False)
    data["tracks"][0]["keys"][1]["time"] = .05
    data["tracks"] *= 2
    command("validate", write(data), success=False)
    data["tracks"].pop()
    data["tracks"][0]["keys"][0]["curve"] = "unrecognized"
    command("validate", write(data), success=False)
    command("sample", fixture, "nan", success=False)
    command("sample", fixture, "-.03", success=False)
    command("sample", fixture, .1, .2, success=False)

print("timeline: curve values, boundary events, ordering, clamping and invalid inputs verified")
