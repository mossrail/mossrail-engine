#!/usr/bin/env python3
"""Run a fixed-scene, operator-enabled local editor collaboration session."""
from argparse import ArgumentParser
from pathlib import Path
import os
import sys

from mossrail_agent import ROOT, dispatch, fault
from mossrail_bounded_engine import PIN
from mossrail_collab_live_auth import load_lanes
from mossrail_document import Fault, Workspace, address, encode, revision
from mossrail_managed_session import ManagedSession

NODE_LIMIT = 100
MAX_OPERATIONS = 32
EDITOR_LIMIT = 2 * 1024 * 1024


def require(condition, code, message):
    if not condition:
        raise Fault(code, message)


def position(value):
    return type(value) is list and len(value) == 2 and all(
        type(item) in (int, float) and -1e9 <= item <= 1e9 for item in value)


def requested(document):
    """Allow a fixed, narrow typed tool surface; no supplied authority or file."""
    shape = type(document) is dict
    if shape and document.keys() == {"action"} and document["action"] == "inspect":
        return "inspect", None, None
    require(shape and document.keys() == {"action", "expected_revision", "operations"}
            and document["action"] == "apply", "MR_LIVE_REQUEST", "Invalid live scene request.")
    before = revision(document["expected_revision"])
    operations = document["operations"]
    require(type(operations) is list and 1 <= len(operations) <= MAX_OPERATIONS,
            "MR_LIVE_REQUEST", "Supply 1 to 32 position edits.")
    ids = set()
    for row in operations:
        require(type(row) is dict and row.keys() == {"op", "id", "local"}
                and row["op"] == "set_local" and type(row["id"]) is str
                and row["id"] not in ids and type(row["local"]) is dict
                and row["local"].keys() == {"position"} and position(row["local"]["position"]),
                "MR_LIVE_REQUEST", "Only one local position change per distinct node is allowed.")
        ids.add(row["id"])
    return "apply", before, operations


def bind(args):
    workspace = Path(args.workspace).resolve(strict=True)
    address(args.scene)
    require(args.scene.endswith(".json"), "MR_LIVE_SCENE", "Supply one project-relative JSON scene.")
    require(PIN.fullmatch(args.pin), "MR_BOUND_PIN", "Supply the trusted static engine SHA-256.")
    lanes = load_lanes(args.lanes, workspace)
    anchored = workspace.stat()
    identity = (anchored.st_dev, anchored.st_ino)

    def managed_call(token, document):
        actor = lanes.actor_for(token)
        action, before, operations = requested(document)
        # Only operator launch state selects the scene, binary and policy.
        # Reload owned policy before each call, including while a tab polls.
        managed = ManagedSession.open(args.policy, workspace, args.project_id, actor)
        readonly = action == "inspect"
        with Workspace(workspace, args.engine, read_only=readonly, native_pin=args.pin) as work:
            opened = os.fstat(work.root)
            require(managed.workspace == workspace and work.path == workspace
                    and (opened.st_dev,opened.st_ino) == identity,
                    "MR_LIVE_SCENE", "The managed workspace moved; restart the local operator session.")
            work.managed_session = managed
            if readonly:
                view = dispatch(work, "scene.query", {"path":args.scene, "limit":NODE_LIMIT,
                                "fields":["id","parent","local"]})
                require(view["next_offset"] is None, "MR_LIVE_LIMIT",
                        "This local editor session supports at most 100 nodes.")
                output = {"actor":actor, "path":args.scene, "revision":view["revision"], "nodes":view["rows"]}
            else:
                output = dispatch(work, "scene.apply", {"path":args.scene, "expected_revision":before,
                                  "operations":operations})
        return {"ok":True,"result":output}
    def handle(token, document):
        try:
            return managed_call(token, document)
        except Fault as error:
            # Do not reflect file paths, untrusted node IDs or raw parser
            # diagnostics in HTTP. A pinned current revision is actionable.
            code = error.data.get("code", "MR_LIVE_REQUEST")
            current = error.data.get("current_revision")
            details = ({"current_revision":current}
                       if isinstance(current,str) and PIN.fullmatch(current) else {})
            raise Fault(code,"The local scene session declined this request.",**details) from None
    return handle


def main(argv=None):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ("workspace", "policy", "project-id", "lanes", "scene", "pin"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--engine", default=str(ROOT / "build/engine"))
    parser.add_argument("--port", type=int, default=0)
    args=parser.parse_args(argv)
    try:
        require(0 <= args.port <= 65535, "MR_LIVE_PORT", "Supply a valid local TCP port or zero.")
        handle = bind(args)
        with (ROOT/"tools/scene-editor.html").open("rb") as source:
            editor = source.read(EDITOR_LIMIT + 1)
        require(0 < len(editor) <= EDITOR_LIMIT, "MR_LIVE_EDITOR", "Trusted editor bundle is missing or too large.")
        from mossrail_collab_live_http import serve
        serve(args.port, editor, handle)
        return 0
    except KeyboardInterrupt:
        return 0
    except Exception as exc:
        diagnostic = fault(exc)
        sys.stderr.buffer.write(encode({"ok":False,"diagnostics":[diagnostic]}))
        return 2


if __name__=="__main__":
    raise SystemExit(main())
