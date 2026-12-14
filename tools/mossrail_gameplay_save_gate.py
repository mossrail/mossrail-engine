"""Read-only native checkpoint suffix and exported ECS equivalence gate."""
import hashlib
import json
import os

from asset_inventory import InventoryError, descend, file_fd, project_root
from mossrail_access_policy import identifier
from mossrail_document import Fault, decode, fail
from scene_dependencies import ref_path

LIMIT = 16 * 1024 * 1024


def require(condition, code, message):
    if not condition:
        fail(code, message)


def read(root, path):
    try:
        parts = ref_path(path)
        with descend(root, parts[:-1]) as parent, file_fd(parent, parts[-1]) as (fd, info):
            require(0 < info.st_size <= LIMIT, "MR_GAMEPLAY_REFERENCE",
                    "Expected a nonempty observation inside the 16 MiB budget.")
            with os.fdopen(os.dup(fd), "rb") as stream:
                data = stream.read(info.st_size + 1)
            require(len(data) == info.st_size, "MR_GAMEPLAY_REFERENCE",
                    "Observation changed while reading.")
    except (OSError, InventoryError, TypeError, ValueError) as exc:
        raise Fault("MR_GAMEPLAY_REFERENCE", "Cannot safely open the workspace observation.") from exc
    return data


def document(data):
    try:
        parsed = decode(data)
    except Fault as exc:
        raise Fault("MR_GAMEPLAY_REFERENCE", "Expected a valid observation JSON document.") from exc
    require(type(parsed) is dict and bool(parsed), "MR_GAMEPLAY_REFERENCE",
            "Expected a nonempty observation JSON object.")
    return parsed


def sequence(values, start):
    return (type(values) is list and bool(values) and
            all(type(row) is dict and type(row.get("frame")) is int and
                row["frame"] == start + index for index, row in enumerate(values)))


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def evaluate(workspace, check, frames):
    """Compare native observations in explicit workspace scope without replay."""
    require(type(check) is dict and check.keys() ==
            {"kind", "id", "resumed", "start_frame", "continuous_ecs", "resumed_ecs"}
            and check["kind"] == "save_equivalence" and identifier(check["id"])
            and all(type(check[key]) is str for key in ("resumed", "continuous_ecs", "resumed_ecs"))
            and check["continuous_ecs"] != check["resumed_ecs"]
            and type(check["start_frame"]) is int and check["start_frame"] > 0,
            "MR_GAMEPLAY_SCHEMA", "Expected an exact save equivalence check and distinct ECS paths.")
    start = check["start_frame"]
    require(sequence(frames, 0) and start < len(frames), "MR_GAMEPLAY_REFERENCE",
            "Continuous observation must start at frame zero and contain the resume point without gaps.")
    try:
        with project_root(getattr(workspace, "path", workspace)) as fd:
            resumed = read(fd, check["resumed"])
            expected_ecs = read(fd, check["continuous_ecs"])
            observed_ecs = read(fd, check["resumed_ecs"])
    except InventoryError as exc:
        raise Fault("MR_GAMEPLAY_REFERENCE", "Cannot safely open the observation workspace.") from exc
    observed = document(resumed)
    document(expected_ecs)
    document(observed_ecs)
    actual = observed.get("frames")
    require(type(observed.get("version")) is int and observed["version"] == 1
            and type(observed.get("start_frame")) is int and observed["start_frame"] == start
            and observed.get("restored_from") in ("primary", "backup")
            and type(observed.get("frame_count")) is int and sequence(actual, start)
            and observed["frame_count"] == len(actual), "MR_GAMEPLAY_REFERENCE",
            "Resumed native telemetry must declare its resume source and consecutive absolute frames.")
    mismatch = next((start + i for i, (a, b) in enumerate(zip(frames[start:], actual))
                     if canonical(a) != canonical(b)), None)
    if mismatch is None and len(actual) != len(frames) - start:
        mismatch = start + min(len(actual), len(frames) - start)
    same_ecs = expected_ecs == observed_ecs
    return {"passed": mismatch is None and same_ecs,
            "evidence": {"start_frame": start, "compared_frames": min(len(actual), len(frames) - start),
                         "first_mismatching_frame": mismatch, "resumed_sha256": digest(resumed),
                         "continuous_ecs_sha256": digest(expected_ecs), "resumed_ecs_sha256": digest(observed_ecs),
                         "ecs_equal": same_ecs}}
