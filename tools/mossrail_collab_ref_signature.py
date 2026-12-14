"""Verify detached Ed25519 receipts for an exact host ref review."""
import hmac
import json
import os
from pathlib import Path
import re
import time

from asset_inventory import InventoryError, file_fd, inode, project_root, snapshot
from mossrail_access_policy import identifier
from mossrail_collab_git import ReviewError, need
from mossrail_collab_ref_authority import ACTIONS
from mossrail_document import Fault, decode

SCHEMA = "mossrail.collab-ref-approval/v1"
DOMAIN = b"MOSSRAIL-COLLAB-REF-APPROVAL-V1\x00"
MAX_RECEIPT_BYTES = 4096
MAX_VALIDITY = 300
MAX_TIMESTAMP = (1 << 63) - 1
HEX32 = re.compile(r"[0-9a-f]{64}\Z")
HEX64 = re.compile(r"[0-9a-f]{128}\Z")
FIELDS = frozenset(("schema", "actor", "authority_sha256", "operation",
                    "review_sha256", "issued_at", "expires_at", "signature"))
INVALID = "MR_COLLAB_REF_SIGNATURE"
UNAVAILABLE = "MR_COLLAB_REF_SIGNATURE_UNAVAILABLE"


def _hex(value, rule):
    return type(value) is str and rule.fullmatch(value) is not None


def _epoch(value):
    return type(value) is int and 0 <= value <= MAX_TIMESTAMP


def _operation(value):
    return type(value) is str and value in ACTIONS


def _load(path):
    try:
        filename = Path(path)
        if not filename.name or ".." in filename.parts:
            raise ValueError
        with project_root(filename.parent) as directory:
            with file_fd(directory, filename.name) as (source, info):
                if not 0 < info.st_size <= MAX_RECEIPT_BYTES:
                    raise ValueError
                data = bytearray()
                while len(data) < info.st_size:
                    part = os.read(source, info.st_size - len(data))
                    if not part:
                        raise ValueError
                    data.extend(part)
                with project_root(filename.parent) as checked:
                    if (inode(os.fstat(directory)) != inode(os.fstat(checked))
                        or snapshot(os.stat(filename.name, dir_fd=checked, follow_symlinks=False)) != snapshot(info)):
                        raise ValueError
        return decode(bytes(data))
    except (Fault, InventoryError, OSError, TypeError, ValueError):
        raise ReviewError(INVALID, "Expected a stable, bounded approval receipt without links.") from None


def verify_document(value, authorization, operation, review_sha256, *, now=None, historical=False):
    """Return a detached receipt only after structural and signature checks.

    Historical validation ignores the current clock, never the original
    validity window, identity pin, review digest, or cryptographic signature.
    Use it only to recheck durable evidence of an already authorized action.
    """
    need(type(authorization) is dict and identifier(authorization.get("actor"))
         and _hex(authorization.get("approval_public_key"), HEX32)
         and _hex(authorization.get("authority_sha256"), HEX32)
         and _operation(operation) and _hex(review_sha256, HEX32)
         and type(historical) is bool, INVALID, "Expected a pinned Ed25519 approval and exact review.")
    need(type(value) is dict and value.keys() == FIELDS and value["schema"] == SCHEMA
         and _hex(value["authority_sha256"], HEX32) and _hex(value["review_sha256"], HEX32)
         and _hex(value["signature"], HEX64) and identifier(value["actor"])
         and _operation(value["operation"]) and _epoch(value["issued_at"]) and _epoch(value["expires_at"]),
         INVALID, "Malformed Ed25519 approval receipt.")
    need(value["actor"] == authorization["actor"] and value["operation"] == operation
         and hmac.compare_digest(value["authority_sha256"], authorization["authority_sha256"])
         and hmac.compare_digest(value["review_sha256"], review_sha256),
         INVALID, "The approval does not match the exact authority, actor, operation and review.")
    issued, expiry = value["issued_at"], value["expires_at"]
    need(0 < expiry - issued <= MAX_VALIDITY, INVALID, "Approval validity exceeds its allowed window.")
    if not historical:
        clock = int(time.time()) if now is None else now
        need(_epoch(clock) and issued <= clock < expiry,
             INVALID, "Approval is expired or not yet valid.")
    unsigned = {key: value[key] for key in FIELDS if key != "signature"}
    message = DOMAIN + json.dumps(unsigned, sort_keys=True, ensure_ascii=True,
                                  separators=(",", ":")).encode("ascii")
    try:
        from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except (ImportError, OSError):
        raise ReviewError(UNAVAILABLE, "The local Ed25519 verification backend is unavailable.") from None
    try:
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(authorization["approval_public_key"]))
        key.verify(bytes.fromhex(value["signature"]), message)
    except UnsupportedAlgorithm:
        raise ReviewError(UNAVAILABLE, "The local Ed25519 verification backend is unavailable.") from None
    except (InvalidSignature, ValueError):
        raise ReviewError(INVALID, "Ed25519 approval signature does not verify.") from None
    return dict(value)


def verify(receipt_path, authorization, operation, review_sha256, *, now=None):
    """Load a bounded regular local receipt and verify current authorization."""
    return verify_document(_load(receipt_path), authorization, operation, review_sha256, now=now)
