"""Bind a trusted local launch to one repository, actor, branch and operation.

A private file under the effective UID is host configuration, not proof of
remote identity, a credential uttered by the caller, or a signature.
The v2 document also pins a public key for independent approval verification.
"""
import hmac
import json
import os
from pathlib import Path
import re

from asset_inventory import InventoryError, file_fd, inode, project_root, snapshot
from mossrail_access_policy import identifier
from mossrail_collab_git import ReviewError, need, sha256
from mossrail_collab_refs import branch_name
from mossrail_document import Fault, decode

SCHEMA = "mossrail.collab-ref-authority/v1"
SCHEMA_V2 = "mossrail.collab-ref-authority/v2"
MAX_AUTHORITY_BYTES = 4096
DIGEST = re.compile(r"[0-9a-f]{64}\Z")
ACTIONS = frozenset(("promote", "reconcile", "rollback"))
FIELDS = frozenset(("schema", "repository_sha256", "project", "actor", "branch", "operations"))
FIELDS_V2 = FIELDS | {"approval_public_key"}
INVALID = "MR_COLLAB_REF_AUTHORITY"
SCOPE = "MR_COLLAB_REF_AUTHORITY_SCOPE"


def _unavailable():
    return ReviewError(INVALID, "Expected a stable, private host ref authority file outside the bare repository.")


def _own_file(config, repo):
    # Open every directory component without following symlinks. Check the
    # named inode again through a fresh parent descriptor before returning.
    try:
        location, workspace = Path(config), Path(os.path.abspath(repo))
        if not location.is_absolute() or ".." in location.parts or location.is_relative_to(workspace):
            raise _unavailable()
        with project_root(workspace) as scope, project_root(location.parent) as parent:
            # Also refuse a parent alias with the same directory identity.
            if inode(os.fstat(scope)) == inode(os.fstat(parent)):
                raise _unavailable()
            with file_fd(parent, location.name) as (fd, info):
                if (info.st_uid != os.geteuid() or info.st_mode & 0o077
                        or not 0 < info.st_size <= MAX_AUTHORITY_BYTES):
                    raise _unavailable()
                body = bytearray()
                while len(body) < info.st_size:
                    chunk = os.read(fd, info.st_size - len(body))
                    if not chunk:
                        raise _unavailable()
                    body.extend(chunk)
                with project_root(location.parent) as checked:
                    if (inode(os.fstat(checked)) != inode(os.fstat(parent))
                            or snapshot(os.stat(location.name, dir_fd=checked, follow_symlinks=False)) != snapshot(info)):
                        raise _unavailable()
        return bytes(body)
    except (OSError, TypeError, ValueError, InventoryError):
        raise _unavailable() from None


def _digest(value):
    return type(value) is str and DIGEST.fullmatch(value) is not None


def _document(config, repo):
    try:
        value = decode(_own_file(config, repo))
    except Fault:
        raise _unavailable() from None
    schema = value.get("schema") if type(value) is dict else None
    valid_shape = (
        schema == SCHEMA and value.keys() == FIELDS
        or schema == SCHEMA_V2 and value.keys() == FIELDS_V2 and _digest(value["approval_public_key"])
    )
    need(valid_shape and _digest(value["repository_sha256"]) and identifier(value["project"])
         and identifier(value["actor"]), INVALID, "Malformed host ref authority.")
    try:
        branch_name(value["branch"])
    except ReviewError:
        raise ReviewError(INVALID, "Malformed host ref authority.") from None
    operations = value["operations"]
    need(type(operations) is list and 1 <= len(operations) <= len(ACTIONS)
         and all(type(op) is str and op in ACTIONS for op in operations)
         and len(set(operations)) == len(operations), INVALID, "Malformed host ref authority.")
    return {**value, "operations": sorted(operations)}


def authorize(config, repo, branch, operation, repository_sha256):
    """Return the configured subject and canonical authority digest or deny.

    The caller supplies the digest it independently computed from the pinned
    local repository and must recheck at the ref CAS boundary.
    """
    branch_name(branch)
    need(type(operation) is str and operation in ACTIONS and _digest(repository_sha256),
         SCOPE, "Expected a supported operation and exact repository fingerprint.")
    value = _document(config, repo)
    need(value["branch"] == branch and operation in value["operations"]
         and hmac.compare_digest(value["repository_sha256"], repository_sha256),
         SCOPE, "Host authority does not grant this repository, branch or operation.")
    digest = sha256(json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii"))
    result = {"project": value["project"], "actor": value["actor"], "authority_sha256": digest}
    if value["schema"] == SCHEMA_V2:
        result["approval_public_key"] = value["approval_public_key"]
    return result
