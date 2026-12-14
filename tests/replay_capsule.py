"""Prove the versioned local artifact through the trusted native Mossrail CLI."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demos/portable/ronda-neon"


def write_capsule(dest, value):
    dest.write_text(json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n")


def main(engine):
    with tempfile.TemporaryDirectory() as directory:
        temp = Path(directory)
        project = shutil.copytree(DEMO, temp / "Ronda")
        subprocess.run([ROOT / "mossrail", "--workspace", project, "project", "migrate", "--id", "local-replay"],
                       capture_output=True, check=True, timeout=20)

        def command(action, *args, rc=0, local=project, binary=engine, code=None):
            got = subprocess.run([sys.executable, ROOT / "tools/replay_capsule.py", action,
                                  "--project", local, "--engine", binary, *map(str, args)],
                                 capture_output=True, timeout=40)
            assert got.returncode == rc, (args, got.returncode, got.stdout, got.stderr)
            report = json.loads(got.stdout)
            if code:
                assert report["diagnostic"]["code"] == code, report
            return report

        def export(output, controls=project / "input.json", **options):
            return command("export", "--input", controls, "--frames", 200, "--out", output, **options)

        def reproduce(capsule, *args, **options):
            return command("reproduce", "--capsule", capsule, *args, **options)

        first = temp / "first.json"
        second = temp / "second.json"
        assert export(first)["goal"]
        export(second)
        assert first.read_bytes() == second.read_bytes()
        hash_file = hashlib.sha256(first.read_bytes()).digest()
        export(first, rc=2, code="MR_CAPSULE_EXISTS")
        native = reproduce(first)
        assert native["status"] == "reproduced" and native["first_difference"] is None
        assert native["ecs_equal"] and native["telemetry_bytes_equal"] and native["engine_equal"] and native["input_equal"]
        assert hash_file == hashlib.sha256(first.read_bytes()).digest()

        moved = shutil.copytree(project, temp / "moved")
        assert reproduce(first, local=moved)["status"] == "reproduced"
        alternate = temp / "alternate-input.json"
        controls = json.loads((project / "input.json").read_text())
        cut = 120
        alternate.write_text(json.dumps({"events": [row for row in controls["events"] if row["frame"] < cut] +
                                                 [{"frame": cut, "keys": []}]}))
        diff = reproduce(first, "--current-input", alternate, rc=1)
        assert diff["status"] == "diverged" and diff["first_difference"]["tick"] == cut, diff
        assert diff["first_different_tick"] == cut and not diff["input_equal"] and not diff["ecs_equal"]
        alternate.write_text('{"events":[{"frame":200,"keys":["right"]}]}')
        reproduce(first, "--current-input", alternate, rc=2, code="MR_CAPSULE_INPUT")
        alternate.write_text('{"events":[],"events":[]}')
        export(temp / "failed.json", alternate, rc=2, code="MR_CAPSULE_INPUT")
        os.mkfifo(temp / "fifo-input")
        export(temp / "failed.json", temp / "fifo-input", rc=2, code="MR_CAPSULE_IO")
        assert not (temp / "failed.json").exists()

        changed_engine = temp / "different-engine"
        changed_engine.write_bytes(engine.read_bytes() + b"test-engine-build-pin")
        reproduce(first, binary=changed_engine, rc=2, code="MR_CAPSULE_ENGINE")
        allowed = reproduce(first, "--allow-engine-change", binary=changed_engine)
        assert allowed["status"] == "reproduced" and not allowed["engine_equal"]
        non_native = temp / "not-elf"
        non_native.write_text("#!/bin/sh\ntouch not-a-native-engine\n")
        reproduce(first, "--allow-engine-change", binary=non_native, rc=2, code="MR_CAPSULE_ENGINE")

        doc = json.loads(first.read_text())
        forged = temp / "forged.json"
        for key, bad, reason in (
                ("schema", "mossrail.replay-capsule/v2", "MR_CAPSULE_FORMAT"),
                ("baseline", {**doc["baseline"], "sha256": "ab" * 32}, "MR_CAPSULE_DIGEST"),
                ("input", {**doc["input"], "sha256": "cd" * 32}, "MR_CAPSULE_DIGEST"),
                ("project", {**doc["project"], "lock_sha256": "ef" * 32}, "MR_CAPSULE_PROJECT")):
            write_capsule(forged, {**doc, key: bad})
            reproduce(forged, rc=2, code=reason)
        forgery = temp / "link.json"
        forgery.symlink_to(first)
        reproduce(forgery, rc=2, code="MR_CAPSULE_IO")
        (moved / "sprites/keeper.json").write_text("{}")
        reproduce(first, local=moved, rc=2, code="MR_CAPSULE_PROJECT")
        assert first.read_bytes() == second.read_bytes()
    print("Replay capsule: two byte-identical exports; 200 native ticks/ECS portable locally; altered input diverges at 120; pins, limits and fail-closed files verified.")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
