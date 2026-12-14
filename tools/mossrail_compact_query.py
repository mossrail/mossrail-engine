"""Wire-efficient read-only scene pages pinned to a revision and selection."""
from base64 import b64decode, urlsafe_b64encode
import binascii
import hashlib
from hmac import compare_digest
import re

from mossrail_document import address, encode, fail, identifier, require_rev, revision

SCHEMA = "mossrail.scene-query-compact/v1"
TOKEN_PREFIX = "mq1."
TOKEN_BODY = 66  # 32-byte revision + 32-byte query pin + 2-byte offset
CHECK_BYTES = 12
TOKEN_RE = re.compile(r"mq1\.[0-9A-Za-z_-]{104}\Z")
MAX_OFFSET = 16384
BYTES_DEFAULT = 8192
BYTES_MIN, BYTES_MAX = 384, 65536
FIELDS = ("id", "parent", "local", "world", "has_sprite", "has_motion",
          "collider2d", "collider2d_world")


def pin(path, contains, parent, roots, has, fields, limit, max_bytes):
    # Use the same case folding as Workspace.query: spelling changes that
    # leave the filter semantically unchanged can continue a page.
    try:
        return hashlib.sha256(encode([SCHEMA, path, contains.casefold(), parent, roots,
                                      has, fields, limit, max_bytes])).digest()
    except UnicodeError as exc:
        fail("MR_ARGUMENT", "Query fields and filters must be valid UTF-8.")


def next_token(scene_rev, selection, offset):
    body = bytes.fromhex(scene_rev) + selection + offset.to_bytes(2, "big")
    check = hashlib.sha256(TOKEN_PREFIX.encode("ascii") + body).digest()[:CHECK_BYTES]
    return TOKEN_PREFIX + urlsafe_b64encode(body + check).decode("ascii")


def read_token(value, selection):
    if not isinstance(value, str) or not TOKEN_RE.fullmatch(value):
        fail("MR_QUERY_CURSOR", "Expected a canonical compact scene cursor from next_cursor.")
    try:
        raw = b64decode(value[len(TOKEN_PREFIX):], altchars=b"-_", validate=True)
    except (binascii.Error, ValueError):
        fail("MR_QUERY_CURSOR", "Cursor is not canonical base64url.")
    body, provided = raw[:TOKEN_BODY], raw[TOKEN_BODY:]
    if not compare_digest(hashlib.sha256(TOKEN_PREFIX.encode("ascii") + body).digest()[:CHECK_BYTES], provided):
        fail("MR_QUERY_CURSOR", "Cursor checksum does not match. Restart with no cursor.")
    if not compare_digest(body[32:64], selection):
        fail("MR_QUERY_CURSOR", "Cursor selection changed. Repeat the previous path, filters, fields and limits.")
    offset = int.from_bytes(body[64:66], "big")
    if not 1 <= offset <= MAX_OFFSET:
        fail("MR_QUERY_CURSOR", "Cursor offset outside the scene page bound.")
    return body[:32].hex(), offset


def query(workspace, path, *, contains="", parent=None, roots=False, has=None,
          fields=None, limit=30, cursor=None, expected_revision=None, max_bytes=BYTES_DEFAULT):
    """Return one bounded page or raise the same structured Fault as agent commands."""
    address(path)
    if (not isinstance(contains, str) or len(contains) > 128 or type(roots) is not bool or
            has not in ("sprite", "motion", "collider2d", None) or (roots and parent is not None)):
        fail("MR_ARGUMENT", "Invalid compact scene query filters.")
    if parent is not None:
        identifier(parent)
    if fields is None:
        fields = ["id", "parent"]
    if (not isinstance(fields, list) or not 1 <= len(fields) <= len(FIELDS) or
            any(not isinstance(k, str) or k not in FIELDS for k in fields) or len(set(fields)) != len(fields)):
        fail("MR_FIELDS", "Select unique fields from the scene allowlist.", allowed=list(FIELDS))
    if type(limit) is not int or not 1 <= limit <= 100:
        fail("MR_ARGUMENT", "Expected query limit between 1 and 100.")
    if type(max_bytes) is not int or not BYTES_MIN <= max_bytes <= BYTES_MAX:
        fail("MR_QUERY_BUDGET", "Compact result byte budget is out of range.",
             minimum=BYTES_MIN, maximum=BYTES_MAX)
    if expected_revision is not None:
        revision(expected_revision)
    selection = pin(path, contains, parent, roots, has, fields, limit, max_bytes)
    offset = 0
    if cursor is not None:
        cursor_revision, offset = read_token(cursor, selection)
        if expected_revision is not None:
            require_rev(expected_revision, cursor_revision)
        expected_revision = cursor_revision
    page = workspace.query(path, contains=contains, parent=parent, roots=roots, has=has, fields=fields,
                           limit=limit, offset=offset, expected_revision=expected_revision)
    rev, total = page["revision"], page["total"]
    if cursor is not None and offset >= total:
        fail("MR_QUERY_CURSOR", "Cursor offset is past the selected rows.")
    vectors = [[row[k] for k in fields] for row in page["rows"]]

    def report(rows, token):
        return {"schema": SCHEMA, "revision": rev, "fields": fields, "total": total,
                "rows": rows, "next_cursor": token}

    def cursor_at(number):
        after = offset + number
        return next_token(rev, selection, after) if after < total else None

    full = report(vectors, cursor_at(len(vectors)))
    if len(encode(full)) <= max_bytes:
        return full
    if not vectors:
        fail("MR_QUERY_BUDGET", "Compact page header exceeds the requested byte budget.",
             max_bytes=max_bytes)
    # For partial pages, the cursor always has fixed encoded size. Count each
    # serialized row once instead of repeating calls to the native validator.
    used = len(encode(report([], cursor_at(1))))
    count = 0
    for vector in vectors[:-1]:
        used += len(encode(vector)) - 1 + int(count > 0)
        if used > max_bytes:
            break
        count += 1
    if count == 0:
        fail("MR_QUERY_BUDGET", "A single row and cursor do not fit. Select fewer fields or raise max_bytes.",
             max_bytes=max_bytes)
    return report(vectors[:count], cursor_at(count))
