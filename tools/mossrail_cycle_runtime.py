"""Execute a bounded native before/after production review in private staging."""

import os
from pathlib import Path
import stat
import struct
import subprocess

from asset_inventory import InventoryError, file_fd, project_root
from mossrail_document import Fault, decode, sha

MAX_TELEMETRY = 16 * 1024 * 1024
MAX_PROBE = 1024 * 1024
MAX_PNG = 4 * 1024 * 1024
MAX_FRAMES = 600
TIMEOUT = 25


def need(ok, message, code="MR_CYCLE_RUNTIME"):
    if not ok:
        raise Fault(code, message)


def read(directory, name, limit):
    with project_root(directory) as fd, file_fd(fd, name) as (handle, info):
        need(0 < info.st_size <= limit, "Native evidence file exceeds the allowed size or is empty.")
        with os.fdopen(os.dup(handle), "rb") as stream:
            data = stream.read(limit + 1)
        need(len(data) == info.st_size, "Native evidence changed during reading.")
        return data


def digest(data):
    return {"bytes": len(data), "sha256": sha(data)}


def run(engine, cwd, label, *args):
    result = subprocess.run([str(engine), *map(str, args)], cwd=cwd, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=TIMEOUT)
    need(result.returncode == 0, "Native " + label + " did not complete successfully.")


def telemetry(output, frames, *, headless):
    data = read(output, "telemetry.json", MAX_TELEMETRY)
    doc = decode(data)
    need(type(doc) is dict and doc.get("version") == 1 and doc.get("frame_count") == frames
         and ((doc.get("visual_diagnostics") is False) if headless else ("visual_diagnostics" not in doc))
         and type(doc.get("fps")) is int and 1 <= doc["fps"] <= 240,
         "Invalid native telemetry metadata.")
    rows = doc.get("frames")
    need(type(rows) is list and len(rows) == frames, "Incomplete native telemetry.")
    first = None
    for i, row in enumerate(rows):
        need(type(row) is dict and type(row.get("frame")) is int and row["frame"] == i
             and type(row.get("goal")) is bool and type(row.get("events")) is list,
             "Invalid native telemetry row.")
        claimed = any(isinstance(evt, dict) and evt.get("type") == "goal" for evt in row["events"])
        expected = row["goal"] and first is None
        need(claimed == expected and (first is None or row["goal"]), "Inconsistent native goal event.")
        if expected:
            first = i
    return ({"goal": rows[-1]["goal"], "first_goal_frame": first, "frames": frames,
             "simulation_ms": frames * 1000 // doc["fps"], "telemetry": digest(data)}, rows, doc)


def visual_evidence(engine, project, visual, frame, candidate):
    run(engine, project, "visual replay", "--project", project / "project.json",
        "--input", project / "input.json", "--frames", frame + 1, "--capture", 1,
        "--scale", 1, "--visual-frame", frame, "--out", visual)
    _, visual_ticks, visual_meta = telemetry(visual, frame + 1, headless=False)
    # Visual runs additionally account for rendering and audio effects. Verify the
    # same gameplay outcome and goal transition, not raw visual/CPU telemetry equality.
    need([r["goal"] for r in visual_ticks] == [r["goal"] for r in candidate[:frame + 1]],
         "Native visual replay disagrees with candidate goal trajectory.")
    probe_bytes = read(visual, "visual.json", MAX_PROBE)
    probe = decode(probe_bytes)
    png = read(visual, "screenshot.png", MAX_PNG)
    need(type(probe) is dict and probe.get("version") == 1 and probe.get("frame") == frame
         and type(probe.get("entities")) is list and len(png) >= 33
         and png[:16] == b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR"
         and probe.get("resolution") == visual_meta.get("resolution")
         and probe["resolution"] == list(struct.unpack(">II", png[16:24])),
         "Invalid native visual probe or PNG resolution.")
    return {"frame": frame, "resolution": probe["resolution"],
                          "entities": probe["entities"], "probe": digest(probe_bytes), "png": digest(png)}

def verify(engine, before, after, root, recipe):
    """Review staged trees. Native programs and staged trees must be locally trusted."""
    keys = ("frames", "expected_before_goal", "expected_after_goal", "visual_frame")
    need(type(recipe) is dict and all(k in recipe for k in keys), "Incomplete native review recipe.")
    frames, old_goal, new_goal, frame = (recipe[k] for k in keys)
    need(type(frames) is int and 1 <= frames <= MAX_FRAMES
         and type(frame) is int and 0 <= frame < frames
         and type(old_goal) is bool and type(new_goal) is bool, "Invalid native review recipe.")
    try:
        root, before, after = (Path(os.path.abspath(p)) for p in (root, before, after))
        engine = Path(engine).resolve(strict=True)
        need(stat.S_ISREG(engine.stat().st_mode) and os.access(engine, os.X_OK), "Trusted native engine required.")
        need(before != after and root in before.parents and root in after.parents
             and before not in after.parents and after not in before.parents,
             "Expected two distinct project trees below private staging.")
        with project_root(root):
            output = root / "runtime"
            need(output != before and output != after and output not in before.parents
                 and output not in after.parents, "Runtime evidence must not overlap project trees.")
            for project in (before, after):
                for name in ("project.json", "input.json"):
                    read(project, name, 8 * 1024 * 1024)
            output.mkdir(mode=0o700)
            evidence, timelines = {}, {}
            for name, project in (("before", before), ("after", after)):
                command = (project / "project.json", "--input", project / "input.json")
                run(engine, project, f"{name} validation", "--validate", *command)
                run(engine, project, f"{name} replay", "--project", *command, "--headless", 1,
                    "--frames", frames, "--out", output / name)
                evidence[name], timelines[name], _ = telemetry(output / name, frames, headless=True)
            old_visual = visual_evidence(engine, before, output / "visual-before", frame, timelines["before"])
            new_visual = visual_evidence(engine, after, output / "visual", frame, timelines["after"])
            evidence["visual"] = {**new_visual, "before_png": old_visual["png"],
                                  "before_probe": old_visual["probe"],
                                  "changed": old_visual["png"]["sha256"] != new_visual["png"]["sha256"]}
            evidence["passed"] = evidence["before"]["goal"] is old_goal and evidence["after"]["goal"] is new_goal
            return evidence
    except subprocess.TimeoutExpired:
        raise Fault("MR_CYCLE_RUNTIME", "Native production review exceeded its per-process timeout.") from None
    except (InventoryError, OSError, TypeError, ValueError):
        raise Fault("MR_CYCLE_RUNTIME", "Cannot read or create isolated native production evidence.") from None
