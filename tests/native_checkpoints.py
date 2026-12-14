"""Differential CLI gate for native save/restore and durable Linux slot behavior."""
import fcntl
import hashlib
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
FRAMES = {"platformer": 120, "topdown-rpg": 192, "roguelike": 120}


def read_json(path):
    return json.loads(path.read_text())


def rewrite(path, update):
    document = read_json(path)
    update(document["payload"])
    # All altered payload values in these fixtures use integer or string JSON.
    serialized = json.dumps(document["payload"], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    document["sha256"] = hashlib.sha256(serialized.encode()).hexdigest()
    path.write_text(json.dumps(document, ensure_ascii=False))


def segment(script, start, output):
    events = read_json(script)["events"]
    current = [e["keys"] for e in events if e["frame"] <= start]
    relative = [{"frame": 0, "keys": current[-1] if current else []}]
    relative.extend({**e, "frame": e["frame"] - start} for e in events if e["frame"] > start)
    output.write_text(json.dumps({"events": relative}))
    return output


def main(engine):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)

        def cli(*args, error=None):
            result = subprocess.run([str(engine), *map(str, args)], capture_output=True, text=True, timeout=30)
            assert result.returncode == (1 if error else 0), (args, result.stderr, result.stdout)
            if error:
                assert error in result.stderr, (error, result.stderr)
            return result

        def run(project, frames, script, out, *args, error=None):
            return cli("--project", project, "--headless", 1, "--ecs", 1,
                       "--frames", frames, "--input", script, "--out", out, *args, error=error)

        def telemetry(out):
            return read_json(out / "telemetry.json")

        saves = root / "local-save-root"
        for genre, frames in FRAMES.items():
            project = root / genre
            cli("--new", project, "--template", genre)
            script = ROOT / "fixtures" / f"{genre}-input.json"
            baseline, first, resumed = (root / f"{genre}-{x}" for x in ("baseline", "first", "resumed"))
            args = ("--save-root", saves, "--save-slot", genre)
            # Cut the platformer in mid-jump, with jump input edge and active particles.
            cut = 25 if genre == "platformer" else frames // 2
            follow = segment(script, cut, root / f"{genre}-tail.json")
            run(project, frames, script, baseline)
            run(project, cut, script, first, *args)
            primary = saves / f"{genre}.save.json"
            assert (stat.S_IMODE(primary.stat().st_mode) & 0o077) == 0
            before = primary.read_bytes()
            state = read_json(primary)["payload"]["state"]
            assert state["next_frame"] == cut
            if genre == "platformer":
                assert state["particles"] and state["control"]["input"] & 16
            if genre == "roguelike":
                assert state["visibility"] and state["control"]["turns"] > 0
            occupied = root / f"{genre}-occupied"
            run(project, 1, script, occupied, *args, error="MR_SAVE_EXISTS")
            assert before == primary.read_bytes() and not occupied.exists()
            run(project, frames - cut, follow, resumed, *args, "--resume", 1)
            assert telemetry(first)["frames"] + telemetry(resumed)["frames"] == telemetry(baseline)["frames"], genre
            assert telemetry(resumed)["restored_from"] == "primary"
            assert telemetry(resumed)["start_frame"] == cut
            assert (resumed / "world.ecs.json").read_bytes() == (baseline / "world.ecs.json").read_bytes()
            assert (saves / f"{genre}.bak.json").read_bytes() == before

        project = root / "platformer"
        script = ROOT / "fixtures/platformer-input.json"
        args = ("--save-root", saves, "--save-slot", "recover")
        run(project, 103, script, root / "autosave", *args, "--autosave", 20)
        primary = saves / "recover.save.json"
        backup = saves / "recover.bak.json"
        recovery = backup.read_bytes()
        assert read_json(primary)["payload"]["state"]["next_frame"] == 103
        assert read_json(backup)["payload"]["state"]["next_frame"] == 100
        primary.write_text('{"truncated":')
        # A crash can leave an unpublished temp file; it isn't promoted.
        (saves / ".recover.save.json.tmp-12345-0").write_text("unpublished data")
        tail = segment(script, 100, root / "recovery-tail.json")
        result = root / "restored"
        run(project, 20, tail, result, *args, "--resume", 1)
        assert telemetry(result)["restored_from"] == "backup" and telemetry(result)["start_frame"] == 100
        assert telemetry(result)["frames"] == telemetry(root / "platformer-baseline")["frames"][100:]
        assert backup.read_bytes() == recovery
        genuine = primary.read_bytes()
        rewrite(primary, lambda payload: payload.update(version=2))
        run(project, 1, script, root / "future", *args, "--resume", 1, error="MR_SAVE_VERSION")
        assert not (root / "future").exists()
        primary.write_bytes(genuine)
        rewrite(primary, lambda payload: payload["state"]["body"].update(support=9999999))
        run(project, 1, script, root / "bad-state", *args, "--resume", 1, error="MR_SAVE_STATE")
        primary.write_bytes(genuine)
        cfg = project / "project.json"
        project_bytes = cfg.read_bytes()
        doc = read_json(cfg)
        doc["seed"] += 1
        cfg.write_text(json.dumps(doc))
        run(project, 1, script, root / "other-project", *args, "--resume", 1, error="MR_SAVE_PROJECT")
        cfg.write_bytes(project_bytes)
        assert primary.read_bytes() == genuine and backup.read_bytes() == recovery
        with (saves / "recover.lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            run(project, 1, script, root / "locked", *args, "--resume", 1, error="MR_SAVE_BUSY")
        # Integrity failures don't overwrite either copy, even if neither is recoverable.
        primary.write_bytes(b"[" * 10000)
        backup.write_bytes(b"unavailable")
        run(project, 1, script, root / "both-bad", *args, "--resume", 1, error="MR_SAVE_CORRUPT")
        assert primary.read_bytes() == b"[" * 10000 and backup.read_bytes() == b"unavailable"
        (saves / "unsafe.save.json").symlink_to(primary)
        run(project, 1, script, root / "unsafe", "--save-root", saves, "--save-slot", "unsafe", "--resume", 1,
            error="MR_SAVE_UNSAFE")
        run(project, 1, script, root / "bad-name", "--save-root", saves, "--save-slot", "../escape",
            error="MR_SAVE_SLOT")
        run(project, 1, script, root / "missing", "--save-root", saves, "--save-slot", "nope", "--resume", 1,
            error="MR_SAVE_MISSING")
        cli("--project", project, "--save-slot", "nope", "--save-root", saves, error="MR_SAVE_OPTIONS")
        same = root / "shared-output"
        run(project, 1, script, same, "--save-root", same, "--save-slot", "telemetry")
        assert telemetry(same)["frames"][0]["frame"] == 0
        assert read_json(same / "telemetry.save.json")["payload"]["state"]["next_frame"] == 1
    print("Native checkpoints: three real templates match continuous telemetry/ECS; verified autosave recovery, corruption, compatibility, isolation and locks.")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
