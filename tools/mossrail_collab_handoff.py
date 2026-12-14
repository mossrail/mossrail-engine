#!/usr/bin/env python3
"""Review an editor request locally using the host's managed scene policy.

The editor file contains data only. Project, actor, policy, engine, approval
storage and opting into a write are exclusively host command-line choices.
"""
from argparse import ArgumentParser
from pathlib import Path
import os
import stat
import sys

from asset_inventory import InventoryError, project_root, snapshot
from mossrail_agent import ROOT, dispatch, fault
from mossrail_document import READ_FLAGS, RPC_LIMIT, Fault, Workspace, decode, encode
from mossrail_managed_session import ManagedSession

REQUEST_SCHEMA = "mossrail.editor-edit/v1"
RESULT_SCHEMA = "mossrail.editor-edit-result/v1"
FIELDS = {"schema", "path", "expected_revision", "operations"}


class Parser(ArgumentParser):
    def error(self, message):
        raise Fault("MR_ARGUMENT", message[:350])


def options(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    for name in ("workspace", "access-policy", "project-id", "session-actor"):
        p.add_argument("--" + name, required=True)
    p.add_argument("--engine", default=os.environ.get("MOSSRAIL_ENGINE", str(ROOT / "build/engine")))
    p.add_argument("--engine-sha256", help="Trusted native SHA-256 for isolated, fail-closed scene checks")
    p.add_argument("--approval-inbox")
    p.add_argument("--approval-key")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Review without writing (default)")
    mode.add_argument("--commit", action="store_true", help="Request a managed write, subject to policy and approvals")
    p.add_argument("request", help="Local editor-edit JSON file opened without following links")
    return p.parse_args(argv)


def read_request_payload(filename):
    """Read bounded opaque bytes from an explicitly selected local request."""
    try:
        path = Path(filename)
        if path.name in ("", ".", "..") or ".." in path.parts:
            raise ValueError("invalid request path")
        with project_root(path.parent) as parent:
            fd = os.open(path.name, READ_FLAGS | os.O_NOCTTY, dir_fd=parent)
            with os.fdopen(fd, "rb") as data:
                before = os.fstat(data.fileno())
                if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
                    raise ValueError("not a single-link regular file")
                if before.st_size > RPC_LIMIT:
                    raise Fault("MR_LIMIT", "Editor request exceeds 512 KiB.")
                raw = data.read(RPC_LIMIT + 1)
                if len(raw) > RPC_LIMIT:
                    raise Fault("MR_LIMIT", "Editor request exceeds 512 KiB.")
                end = os.fstat(data.fileno())
                named = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
                if len(raw) != before.st_size or snapshot(before) != snapshot(end) or snapshot(end) != snapshot(named):
                    raise ValueError("request changed during read")
    except (OSError, ValueError, InventoryError) as exc:
        raise Fault("MR_EDITOR_REQUEST", "Expected a stable regular editor request with no symbolic or hard links.") from exc
    return raw


def read_request(filename):
    value = decode(read_request_payload(filename))
    if type(value) is not dict or set(value) != FIELDS or value["schema"] != REQUEST_SCHEMA:
        raise Fault("MR_EDITOR_REQUEST", "Expected only schema, path, expected_revision and operations in an editor edit.")
    return {field: value[field] for field in ("path", "expected_revision", "operations")}


def run(args):
    if args.engine_sha256 is not None:
        from mossrail_bounded_engine import PIN
        if not PIN.fullmatch(args.engine_sha256):
            raise Fault("MR_BOUND_PIN", "Supply the trusted lowercase native SHA-256.")
    request = read_request(args.request)
    managed = ManagedSession.open(args.access_policy, args.workspace, args.project_id, args.session_actor,
                                  args.approval_inbox, args.approval_key)
    if not args.commit:
        request["dry_run"] = True
    # Do not inject dry_run:false or an actor. The latter is resolved by the
    # managed session, preserving the exact approval digest used by stdio.
    with Workspace(args.workspace, args.engine, read_only=not args.commit, native_pin=args.engine_sha256) as work:
        work.managed_session = managed
        return dispatch(work, "scene.apply", request)


def main(argv=None):
    try:
        response = {"schema": RESULT_SCHEMA, "ok": True, "result": run(options(argv))}
        data = encode(response)
        status = 0
    except Exception as exc:
        response = {"schema": RESULT_SCHEMA, "ok": False, "diagnostic": fault(exc)}
        try:
            data = encode(response)
        except (UnicodeError, ValueError, TypeError, RecursionError):
            response["diagnostic"] = fault(ValueError())
            data = encode(response)
        status = 2
    sys.stdout.buffer.write(data)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
