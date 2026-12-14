"""Bounded fast-forward proof over verified local loose SHA-1 commit objects.

The caller pins the two refs, owns the objects directory descriptor, and
performs any CAS. This module never reads refs, writes, or invokes Git.
"""
import re

from mossrail_collab_git import Loose, MAX_OBJECTS, OID, ReviewError, need

MAX_PARENTS = 64
MAX_HEADER_BYTES = 256 * 1024
LIMIT = "MR_COLLAB_GIT_LIMIT"
CORRUPT = "MR_COLLAB_GIT_OBJECT_CORRUPT"
ZERO = "0" * 40
TREE = re.compile(rb"tree ([0-9a-f]{40})")
PARENT = re.compile(rb"parent ([0-9a-f]{40})")
FIELD = re.compile(rb"[!-~]+ .+")
NON_FAST_FORWARD = "MR_COLLAB_GIT_NOT_FAST_FORWARD"


def _parents(raw):
    end = raw.find(b"\n\n", 0, MAX_HEADER_BYTES + 2)
    if end == -1 and len(raw) > MAX_HEADER_BYTES:
        raise ReviewError(LIMIT, "Commit header exceeds the ancestry budget.")
    need(end >= 0, CORRUPT, "Commit must have a terminated header.")
    lines = raw[:end].split(b"\n")
    tree = TREE.fullmatch(lines[0])
    need(tree and tree[1] != b"0" * 40, CORRUPT,
         "Commit must start with one nonzero SHA-1 tree.")
    parents = []
    pos = 1
    while pos < len(lines) and lines[pos].startswith(b"parent "):
        match = PARENT.fullmatch(lines[pos])
        need(match and match[1] != b"0" * 40, CORRUPT,
             "Commit has a malformed parent pin.")
        need(len(parents) < MAX_PARENTS, LIMIT, "Too many parents in one commit.")
        parent = match[1].decode("ascii")
        need(parent not in parents, CORRUPT, "Commit declares a duplicate parent.")
        parents.append(parent)
        pos += 1
    # Git writes author and committer immediately after the parent list.
    # Identity contents and optional headers (e.g. gpgsig) are not trusted.
    core = (b"author ", b"committer ")
    need(all(len(lines) > pos+i and lines[pos+i].startswith(field)
             and len(lines[pos+i]) > len(field) for i, field in enumerate(core)),
         CORRUPT, "Commit lacks canonical author and committer fields.")
    need(b"\x00" not in raw[:end], CORRUPT, "Commit header contains a NUL byte.")
    continuation = False
    for line in lines[pos+2:]:
        if line.startswith(b" "):
            need(continuation, CORRUPT, "Commit has an orphan header continuation.")
        else:
            need(FIELD.fullmatch(line) and line.split(b" ", 1)[0]
                 not in (b"tree", b"parent", b"author", b"committer"), CORRUPT,
                 "Commit has a misplaced or malformed header.")
            continuation = True
    return parents


def verify_fast_forward(old_oid, new_oid, objects_fd):
    """Return exact True for equal verified commits or a real ancestry witness.

    Fails closed on a malformed/missing object encountered before finding a
    witness, or resource exhaustion. This is not whole-history fsck or
    validation of referenced trees/blobs. Loose enforces its own byte budgets.
    """
    for oid in (old_oid, new_oid):
        need(isinstance(oid, str) and OID.fullmatch(oid) and oid != ZERO,
             "MR_COLLAB_GIT_PIN", "Expected exact nonzero SHA-1 commit pins.")
    loose = Loose(objects_fd)
    _parents(loose.read(old_oid, "commit"))
    parents = _parents(loose.read(new_oid, "commit")) if new_oid != old_oid else ()
    if new_oid == old_oid:
        return True
    seen = {old_oid, new_oid}
    stack = []
    while True:
        if old_oid in parents:
            return True
        for oid in reversed(parents):
            if oid not in seen:
                need(len(seen) < MAX_OBJECTS, LIMIT, "Ancestry object count budget exceeded.")
                seen.add(oid)
                stack.append(oid)
        if not stack:
            break
        parents = _parents(loose.read(stack.pop(), "commit"))
    raise ReviewError(NON_FAST_FORWARD, "Target is not an ancestor of the proposed commit.")
