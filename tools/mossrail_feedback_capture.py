"""Capture selected native replay frames in a private local staging directory."""
import os
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import tempfile

from asset_inventory import InventoryError, file_fd, project_root, snapshot
from mossrail_document import Fault, decode


SCHEMA = "MR_FEEDBACK_SCHEMA"
CAPTURE = "MR_FEEDBACK_CAPTURE"
PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR"
MAX_TELEMETRY = 16 * 1024 * 1024
MAX_PROBE = 1024 * 1024
MAX_PNG = 4 * 1024 * 1024
MAX_GIF = 32 * 1024 * 1024
MAX_INPUT = 8 * 1024 * 1024
TIMEOUT = 35


def need(ok, message, code=CAPTURE):
    if not ok:
        raise Fault(code, message)


def read(directory, name, limit):
    with project_root(directory) as directory_fd, file_fd(directory_fd, name) as (fd, info):
        need(0 < info.st_size <= limit, "Native evidence file size is outside its budget.")
        with os.fdopen(os.dup(fd), "rb") as stream:
            data = stream.read(limit + 1)
        need(len(data) == info.st_size, "Native evidence file changed while reading.")
    return data


def source_identity(path, limit):
    with project_root(path.parent) as parent, file_fd(parent, path.name) as (_, info):
        need(0 < info.st_size <= limit, "Native capture input exceeds its file budget.")
        return snapshot(info)


def capture(engine, project, input_path, frames, out_root, *, neutral=False):
    """Return actual native telemetry, probes, screenshot paths and one GIF.

    The operator has selected a trusted native binary and project. The helper
    has no generic execution interface; neutral lighting is requested only
    through the native rendering option, never a postprocess.
    """
    need(type(neutral) is bool, "Expected an explicit boolean neutral-lighting choice.", SCHEMA)
    need(type(frames) in (list, tuple) and 1 <= len(frames) <= 8
         and all(type(n) is int and 0 <= n <= 600 for n in frames)
         and len(set(frames)) == len(frames),
         "Expected 1–8 distinct integer frames from 0 through 600.", SCHEMA)
    isolated = None
    try:
        engine, project, input_path, out_root = (Path(os.path.abspath(value)) for value in
                                                 (engine, project, input_path, out_root))
        executable = engine.resolve(strict=True)
        need(stat.S_ISREG(executable.stat().st_mode) and os.access(executable, os.X_OK),
             "A trusted executable native engine is required.")
        if project.is_dir():
            project = project / "project.json"
        identifiers = [source_identity(path, MAX_INPUT) for path in (project, input_path)]
        with project_root(out_root) as scope:
            info = os.fstat(scope)
            need(info.st_uid == os.geteuid() and not info.st_mode & 0o077,
                 "Capture output must use a private directory owned by the operator.")
            need(not out_root.is_relative_to(project.parent),
                 "Capture staging must be separate from the project directory.")
            isolated = Path(tempfile.mkdtemp(prefix="feedback-native-", dir=out_root))
        rows = []
        ordered = sorted(frames)
        for frame in ordered:
            destination = isolated / f"frame-{frame:04}"
            record = frame == ordered[-1]
            result = subprocess.run(
                [str(executable), "--project", str(project), "--input", str(input_path),
                 "--frames", str(frame + 1), "--visual-frame", str(frame), "--scale", "1",
                 "--capture", str(min(48, frame + 1) if record else 1), "--out", str(destination),
                 *(["--neutral-lighting", "1"] if neutral else [])],
                cwd=project.parent, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=TIMEOUT, check=False,
            )
            need(result.returncode == 0, "Native feedback capture did not complete.")
            telemetry = decode(read(destination, "telemetry.json", MAX_TELEMETRY))
            probe = decode(read(destination, "visual.json", MAX_PROBE))
            png = read(destination, "screenshot.png", MAX_PNG)
            need(type(telemetry) is dict and telemetry.get("version") == 1
                 and telemetry.get("frame_count") == frame + 1 and type(telemetry.get("frames")) is list
                 and len(telemetry["frames"]) == frame + 1
                 and type(telemetry["frames"][-1]) is dict and telemetry["frames"][-1].get("frame") == frame,
                 "Native playback does not attest to the selected frame.")
            need(type(probe) is dict and probe.get("version") == 1 and probe.get("frame") == frame
                 and type(probe.get("camera_offset")) is list and len(probe["camera_offset"]) == 2
                 and type(probe.get("entities")) is list and len(png) >= 33 and png.startswith(PNG)
                 and list(struct.unpack(">II", png[16:24])) == probe.get("resolution") == telemetry.get("resolution"),
                 "Native visual probe and screenshot do not agree.")
            row = {"frame": frame, "telemetry": telemetry["frames"][-1],
                   "probe": probe, "png": destination / "screenshot.png"}
            if record:
                gif = read(destination, "animation.gif", MAX_GIF)
                need(len(gif) >= 14 and gif[:6] in (b"GIF87a", b"GIF89a") and gif[-1:] == b";",
                     "Native recording artifact is not a complete GIF.")
                row["recording"] = destination / "animation.gif"
            rows.append(row)
        need([source_identity(path, MAX_INPUT) for path in (project, input_path)] == identifiers,
             "The project or explicit input changed during capture.")
        return rows
    except (InventoryError, OSError, TypeError, ValueError, subprocess.TimeoutExpired):
        if isolated is not None:
            shutil.rmtree(isolated, ignore_errors=True)
        raise Fault(CAPTURE, "Cannot create local native feedback evidence safely.") from None
    except Fault:
        if isolated is not None:
            shutil.rmtree(isolated, ignore_errors=True)
        raise
