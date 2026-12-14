#!/usr/bin/env python3
"""Export and verify a minimal replay recipe, without sharing private game state."""
import argparse
from pathlib import Path
import subprocess
import tempfile

from asset_inventory import InventoryError, descend, project_root, relparts
from mossrail_art_check import read
import mossrail_project_kit as kit
from mossrail_document import write_new
import replay_capsule as capsule
import replay_compare
from scene_dependencies import strict_json
import json

SCHEMA = "mossrail.replay-share/v1"
SHARE_CAP = capsule.INPUT_CAP + 4096
PINS = {"engine_sha256", "lock_sha256", "telemetry_sha256", "ecs_sha256"}
DEFAULT_ENGINE = Path(__file__).resolve().parents[1] / "build/engine"


def need(ok, code, message):
    if not ok:
        raise InventoryError(code, message)


def read_source(fd, path, maximum):
    return read(fd, path, maximum)


def checked_input(fields, ticks):
    try:
        return capsule.input_doc(fields, ticks)
    except capsule.Refused as exc:
        raise InventoryError("MR_REPLAY_SHARE_INPUT", str(exc)) from exc


def frames(n):
    need(type(n) is int and 1 <= n <= 3600, "MR_REPLAY_SHARE_FRAMES", "Expected 1..3600 replay ticks.")
    return n


def make(ticks, inputs, pins=None):
    if pins is not None:
        need(isinstance(pins, dict) and pins.keys() == PINS and
             all(capsule.is_sha(x) for x in pins.values()), "MR_REPLAY_SHARE_PINS",
             "Expected exactly the four replay SHA-256 pins.")
    payload = {"frames": frames(ticks), "input": checked_input(inputs, ticks),
               "input_sha256": capsule.digest(capsule.encode(inputs)), "pins": pins}
    return {"schema": SCHEMA, "payload": payload, "payload_sha256": capsule.digest(capsule.encode(payload))}


def parse_shared(raw, expected_sha=None):
    if expected_sha is not None:
        need(capsule.is_sha(expected_sha) and expected_sha == capsule.digest(raw),
             "MR_REPLAY_SHARE_DIGEST", "Share bytes do not match the expected out-of-band SHA-256.")
    doc = strict_json(raw)
    need(isinstance(doc, dict) and doc.keys() == {"schema", "payload", "payload_sha256"}
         and doc["schema"] == SCHEMA, "MR_REPLAY_SHARE_FORMAT", "Unsupported share format.")
    p = doc["payload"]
    need(isinstance(p, dict) and p.keys() == {"frames", "input", "input_sha256", "pins"},
         "MR_REPLAY_SHARE_FORMAT", "Unexpected replay payload fields.")
    canonical = make(p["frames"], p["input"], p["pins"])
    need(doc == canonical and capsule.encode(canonical) == raw, "MR_REPLAY_SHARE_DIGEST",
         "Share is not canonical or its control/payload hash differs.")
    return doc


def put(fd, path, raw):
    parts = relparts(path)
    need(parts[-1].lower().endswith(".json"), "MR_REPLAY_SHARE_OUTPUT", "Expected a .json output path.")
    need(len(raw) <= SHARE_CAP, "MR_REPLAY_SHARE_LIMIT", "Output exceeds the bounded share size.")
    try:
        with descend(fd, parts[:-1]) as parent:
            write_new(parent, parts[-1], raw)
    except FileExistsError as exc:
        raise InventoryError("MR_REPLAY_SHARE_EXISTS", "Destination already exists.") from exc
    return {"bytes": len(raw), "sha256": capsule.digest(raw)}


def make_from_capsule(raw):
    # Re-use the capsule's strict verification on a private copy, then allowlist
    # individual fields. Baseline bytes and project paths never reach the export.
    with tempfile.TemporaryDirectory(prefix="mr-share-redact-") as temp:
        path = Path(temp) / "capsule.json"
        path.write_bytes(raw)
        doc, _ = capsule.read_capsule(path)
    return make(doc["frames"], doc["input"]["data"], {
        "engine_sha256": doc["engine_sha256"],
        "lock_sha256": doc["project"]["lock_sha256"],
        "telemetry_sha256": doc["baseline"]["sha256"],
        "ecs_sha256": doc["baseline"]["ecs_sha256"],
    })


def verify_native(payload, project, engine):
    pins = payload["pins"]
    need(pins is not None, "MR_REPLAY_SHARE_UNPINNED",
         "Input-only shares have no native baseline; unpack then run your own trusted replay.")
    with tempfile.TemporaryDirectory(prefix="mr-share-reproduce-") as temp:
        scratch = Path(temp).resolve()
        stage = scratch / "project"
        engine_copy = scratch / "engine"
        staged = capsule.verified_stage(project, stage)
        need(staged["lock_sha256"] == pins["lock_sha256"], "MR_REPLAY_SHARE_LOCK",
             "The local sealed project does not match the share lock hash.")
        capsule.stage_engine(engine, engine_copy, pins["engine_sha256"])
        _, data, final = capsule.native(engine_copy, stage, payload["input"], payload["frames"], scratch)
    same = {"telemetry_bytes_equal": capsule.digest(data) == pins["telemetry_sha256"],
            "ecs_bytes_equal": final == pins["ecs_sha256"]}
    return {"ok": all(same.values()), "status": "reproduced" if all(same.values()) else "diverged", **same}


def run(args):
    with project_root(args.root) as fd:
        if args.action == "export":
            if args.capsule is not None:
                need(args.frames is None, "MR_REPLAY_SHARE_FRAMES", "Capsule selects its own frame count.")
                doc = make_from_capsule(read_source(fd, args.capsule, capsule.CAPSULE_CAP))
            else:
                ticks = frames(args.frames)
                doc = make(ticks, strict_json(read_source(fd, args.input, capsule.INPUT_CAP)))
            raw = capsule.encode(doc)
            return describe(doc, raw, "exported", output=put(fd, args.out, raw))

        raw = read_source(fd, args.share, SHARE_CAP)
        doc = parse_shared(raw, args.expect_sha256)
        payload = doc["payload"]
        if args.action == "verify":
            return describe(doc, raw, "verified")
        if args.action == "unpack":
            return describe(doc, raw, "unpacked", output=put(fd, args.out, capsule.encode(payload["input"])))
    return {**describe(doc, raw, "reproduced"), **verify_native(payload, args.project, args.engine)}


def describe(doc, raw, status, **rest):
    p = doc["payload"]
    return {"schema": SCHEMA, "ok": True, "status": status, "frames": p["frames"],
            "event_count": len(p["input"]["events"]), "pinned": p["pins"] is not None,
            "share_sha256": capsule.digest(raw), **rest}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", required=True, help="Local directory for reading/writing share files.")
    sub = p.add_subparsers(dest="action", required=True)
    export = sub.add_parser("export")
    source = export.add_mutually_exclusive_group(required=True)
    source.add_argument("--capsule", help="Existing private capsule JSON, relative to --root.")
    source.add_argument("--input", help="Existing events-only JSON, relative to --root (requires --frames).")
    export.add_argument("--out", required=True)
    export.add_argument("--frames", type=int)
    for action in ("verify", "unpack", "reproduce"):
        opt = sub.add_parser(action)
        opt.add_argument("--share", required=True)
        opt.add_argument("--expect-sha256", help="Expected file digest obtained independently.")
        if action == "unpack":
            opt.add_argument("--out", required=True)
        if action == "reproduce":
            opt.add_argument("--project", type=Path, required=True, help="Trusted existing local Project Kit.")
            opt.add_argument("--engine", type=Path, default=DEFAULT_ENGINE, help="Trusted local engine binary.")
    args = p.parse_args(argv)
    try:
        result = run(args)
        code = 0 if result["ok"] else 1
    except (InventoryError, capsule.Refused, kit.ProjectError, replay_compare.Invalid, ValueError,
            RecursionError, OSError, subprocess.SubprocessError) as exc:
        if isinstance(exc, (InventoryError, capsule.Refused)):
            code_name, text = exc.code, str(exc)
        elif isinstance(exc, subprocess.SubprocessError):
            code_name, text = "MR_REPLAY_SHARE_RUNTIME", "Bounded native replay did not complete."
        elif isinstance(exc, OSError):
            code_name, text = "MR_REPLAY_SHARE_IO", "Could not read or write the requested local artifact."
        else:
            code_name, text = "MR_REPLAY_SHARE_FORMAT", "Could not validate the bounded replay artifact."
        result = {"schema": SCHEMA, "ok": False, "diagnostic": {"code": code_name, "message": text}}
        code = 2
    print(json.dumps(result, sort_keys=True, ensure_ascii=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
