"""Trusted-host CAS for direct loose branch refs in a dedicated bare repo.

Only the selected ref and its Git-compatible lockfile are touched. No Git
process, hooks, reflogs, worktree, arbitrary graph inputs or remote writes.
"""
from contextlib import contextmanager
import os
from pathlib import Path
import re
import stat

from asset_inventory import InventoryError, descend, file_fd, inode, project_root, snapshot
from mossrail_collab_ancestry import verify_fast_forward as verify_commit_ancestry
from mossrail_collab_git import Loose, OID, ReviewError, need

SCHEMA = "mossrail.collab-ref/v1"
BRANCH = re.compile(r"[a-z0-9_][a-z0-9_.-]{0,79}\Z")
DIRECT = re.compile(rb"[0-9a-f]{40}\n?\Z")
HEAD = re.compile(rb"ref: refs/heads/([A-Za-z0-9_][A-Za-z0-9_.-]{0,127})\n?\Z")
MAX_CONFIG = 4096
MAX_REFS = 4096
DIRECTORY = ("refs", "heads", "mossrail")
BLOCKED_ROOT = (".git", "commondir", "gitdir", "worktrees", "index", "reftable",
                "config.worktree", "config.lock", "packed-refs", "packed-refs.lock", "logs",
                "HEAD.lock", "shallow", "shallow.lock")


def branch_name(value):
    need(type(value) is str and BRANCH.fullmatch(value) and ".." not in value
         and not value.endswith((".", ".lock")), "MR_COLLAB_REF_NAME",
         "Use one short lowercase ASCII Mossrail branch component, not a revision expression.")
    return value


def pin(value):
    need(type(value) is str and OID.fullmatch(value) and value != "0" * 40,
         "MR_COLLAB_REF_PIN", "Use one full nonzero loose SHA-1 commit ID.")
    return value


def owned(info):
    return info.st_uid == os.geteuid() and not info.st_mode & 0o022


def safe_directory(fd):
    need(owned(os.fstat(fd)), "MR_COLLAB_REF_REPOSITORY",
         "The bare repository and writable ref namespace must be operator-owned.")


def check_absence(fd, names):
    for name in names:
        try:
            os.stat(name, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            continue
        raise ReviewError("MR_COLLAB_REF_REPOSITORY", "Bare repository uses unsupported Git metadata or maintenance.")


def optional_subdir(fd, name, blocked):
    try:
        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError:
        return
    need(stat.S_ISDIR(info.st_mode), "MR_COLLAB_REF_REPOSITORY", "Expected a plain metadata directory.")
    with descend(fd, (name,)) as sub:
        need(inode(os.fstat(sub)) == inode(info), "MR_COLLAB_REF_REPOSITORY", "Metadata directory changed.")
        check_absence(sub, blocked)


def small_file(directory, name, limit, *, absent=False, code="MR_COLLAB_REF_REPOSITORY"):
    try:
        before = os.stat(name, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        if absent:
            return None
        raise ReviewError(code, "Expected a local plain Git metadata file.") from None
    try:
        with file_fd(directory, name, before) as (fd, info):
            need(owned(info) and 1 <= info.st_size <= limit, code,
                 "Unsafe ownership or size for local Git metadata.")
            result = bytearray()
            while len(result) < info.st_size:
                data = os.read(fd, info.st_size - len(result))
                need(data, code, "Local Git metadata changed during reading.")
                result.extend(data)
            return bytes(result)
    except (OSError, InventoryError) as exc:
        raise ReviewError(code, "Expected stable, single-link local Git metadata.") from exc


def check_config(raw):
    known = {"repositoryformatversion": {"0"}, "bare": {"true"}, "filemode": {"true", "false"},
             "logallrefupdates": {"false"}, "ignorecase": {"false"}}
    code = "MR_COLLAB_REF_REPOSITORY"
    try:
        lines = raw.decode("ascii").splitlines()
    except UnicodeError as exc:
        raise ReviewError(code, "Expected simple local Git SHA-1 files-backend configuration.") from exc
    need(b"\r" not in raw.replace(b"\r\n", b"") and b"\\" not in raw
         and all(c in b"\t\r\n" or 32 <= c <= 126 for c in raw), code,
         "Expected simple local Git SHA-1 files-backend configuration.")
    seen, core = set(), False
    for line in lines:
        line = line.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.lower() == "[core]" and not core:
            core = True
            continue
        item = re.fullmatch(r"([A-Za-z]+)\s*=\s*([A-Za-z0-9]+)", line)
        need(core and item, code, "Bare configuration must contain only supported core fields.")
        key, value = [v.lower() for v in item.groups()]
        need(key in known and key not in seen and value in known[key], code,
             "Unsupported or ambiguous bare repository configuration.")
        seen.add(key)
    need({"bare", "repositoryformatversion"} <= seen, code,
         "Expected explicitly bare Git SHA-1 files-backend configuration.")


def loose_tip(directory, name):
    code = "MR_COLLAB_REF_DIRECT"
    raw = small_file(directory, name, 41, absent=True, code=code)
    if raw is None:
        return None
    need(DIRECT.fullmatch(raw) and raw[:40] != b"0" * 40, code,
         "Expected a direct, nonzero loose Git branch tip.")
    return raw[:40].decode("ascii")


def check_metadata(root, heads, refs, objects):
    check_absence(root, BLOCKED_ROOT)
    check_absence(refs, ("replace",))
    optional_subdir(root, "info", ("grafts",))
    optional_subdir(objects, "info", ("alternates", "http-alternates"))
    config = small_file(root, "config", MAX_CONFIG)
    check_config(config)
    head = small_file(root, "HEAD", 160)
    symbolic = HEAD.fullmatch(head)
    if symbolic:
        component = symbolic.group(1).decode("ascii")
        need(component.casefold() != "mossrail" and ".." not in component
             and not component.casefold().endswith((".", ".lock")), "MR_COLLAB_REF_REPOSITORY",
             "HEAD must reference an independent top-level branch.")
        # HEAD must not indirectly resolve into the namespace through a symref.
        loose_tip(heads, component)
    else:
        need(DIRECT.fullmatch(head) and head[:40] != b"0" * 40, "MR_COLLAB_REF_REPOSITORY",
             "HEAD must be detached or reference an independent top-level branch.")
    return config, head


@contextmanager
def repository(repo):
    """Return local bare repo, namespace and object descriptors; never open a worktree."""
    try:
        path = Path(repo)
        need(".." not in path.parts, "MR_COLLAB_REF_REPOSITORY", "Use an explicit local bare repository path.")
        with project_root(path) as root:
            safe_directory(root)
            with descend(root, ("refs",)) as refs, descend(refs, ("heads",)) as heads, \
                 descend(heads, ("mossrail",)) as namespace, descend(root, ("objects",)) as objects:
                for fd in (refs, heads, namespace, objects):
                    safe_directory(fd)
                check_case(heads, "mossrail")
                check_metadata(root, heads, refs, objects)
                yield root, namespace, objects
    except (OSError, InventoryError, TypeError, ValueError) as exc:
        raise ReviewError("MR_COLLAB_REF_REPOSITORY",
                          "Expected an owned, plain local bare repository with a pre-provisioned Mossrail namespace.") from exc


def recheck(repo, root, namespace, objects):
    with repository(repo) as checked:
        need(tuple(inode(os.fstat(fd)) for fd in checked) ==
             tuple(inode(os.fstat(fd)) for fd in (root, namespace, objects)), "MR_COLLAB_REF_REPOSITORY",
             "Bare repository or namespace moved during validation.")


def check_case(namespace, name):
    candidates = {name, name + ".lock"}
    with os.scandir(namespace) as entries:
        for n, entry in enumerate(entries, 1):
            need(n <= MAX_REFS, "MR_COLLAB_REF_LIMIT", "Mossrail branch namespace entry budget exceeded.")
            need(entry.name in candidates or entry.name.casefold() not in candidates, "MR_COLLAB_REF_DIRECT",
                 "Ref name conflicts with a noncanonical casing.")


def read_tip(repo, branch):
    name = branch_name(branch)
    with repository(repo) as (root, namespace, objects):
        check_case(namespace, name)
        value = loose_tip(namespace, name)
        recheck(repo, root, namespace, objects)
        need(loose_tip(namespace, name) == value, "MR_COLLAB_REF_CONFLICT", "Mossrail branch tip changed.")
        return value


def owns_lock(namespace, name, fd):
    try:
        return snapshot(os.fstat(fd)) == snapshot(os.stat(name, dir_fd=namespace, follow_symlinks=False))
    except FileNotFoundError:
        return False


@contextmanager
def ref_lock(namespace, name):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
    lock = name + ".lock"
    try:
        handle = os.open(lock, flags, 0o644, dir_fd=namespace)
    except FileExistsError as exc:
        raise ReviewError("MR_COLLAB_REF_BUSY", "Another writer holds this Git branch lock.") from exc
    try:
        yield lock, handle
    finally:
        try:
            if owns_lock(namespace, lock, handle):
                os.unlink(lock, dir_fd=namespace)
        finally:
            os.close(handle)


def write_pin(fd, oid):
    pending = memoryview((oid + "\n").encode("ascii"))
    while pending:
        written = os.write(fd, pending)
        need(written > 0, "MR_COLLAB_REF_WRITE", "Cannot stage the branch update.")
        pending = pending[written:]
    os.fsync(fd)


@contextmanager
def locked_tip(repo, branch, *, sync_namespace=False):
    """Read the exact loose tip while holding the namespace's Git ref lock."""
    name = branch_name(branch)
    with repository(repo) as (root, namespace, objects):
        check_case(namespace, name)
        with ref_lock(namespace, name) as (lock, handle):
            check_case(namespace, name)
            tip = loose_tip(namespace, name)
            recheck(repo, root, namespace, objects)
            need(loose_tip(namespace, name) == tip, "MR_COLLAB_REF_CONFLICT",
                 "Mossrail branch tip changed.")
            need(owns_lock(namespace, lock, handle), "MR_COLLAB_REF_BUSY",
                 "Mossrail no longer owns its lock.")
            if sync_namespace:
                try:
                    os.fsync(namespace)
                except OSError as exc:
                    raise ReviewError("MR_COLLAB_REF_DURABILITY",
                                      "Cannot sync the ref namespace before recording recovery.") from exc
            yield tip
            recheck(repo, root, namespace, objects)
            check_case(namespace, name)
            need(loose_tip(namespace, name) == tip, "MR_COLLAB_REF_CONFLICT",
                 "Mossrail branch tip changed.")
            need(owns_lock(namespace, lock, handle), "MR_COLLAB_REF_BUSY",
                 "Mossrail no longer owns its lock.")


def edit(repo, branch, expected, new, commit, verify, *, before_replace=None):
    name, target = branch_name(branch), pin(new)
    need(type(commit) is bool, "MR_COLLAB_REF_MODE", "Set explicit host preview or commit mode.")
    need(before_replace is None or callable(before_replace),
         "MR_COLLAB_REF_MODE", "Invalid trusted ref-write hook.")
    if expected is not None:
        pin(expected)
        need(callable(verify), "MR_COLLAB_REF_ANCESTRY", "A trusted loose ancestry verifier is required.")
    with repository(repo) as (root, namespace, objects):
        check_case(namespace, name)
        with ref_lock(namespace, name) as (lock, handle):
            check_case(namespace, name)
            actual = loose_tip(namespace, name)
            need(actual == expected, "MR_COLLAB_REF_CONFLICT", "Current loose tip does not match the expected pin.")
            if actual is None:
                verify_commit_ancestry(target, target, objects)
            else:
                Loose(objects).root_tree(target)
                need(verify(actual, target, objects) is True, "MR_COLLAB_REF_ANCESTRY",
                     "New commit was not proven to descend from the current loose tip.")
            changed = target != actual
            recheck(repo, root, namespace, objects)
            check_case(namespace, name)
            need(loose_tip(namespace, name) == actual, "MR_COLLAB_REF_CONFLICT", "Mossrail branch tip changed.")
            if commit and changed:
                write_pin(handle, target)
                staged = snapshot(os.fstat(handle))
                if before_replace is not None:
                    # Host-only callback, never selected by a request.
                    need(owns_lock(namespace, lock, handle), "MR_COLLAB_REF_BUSY",
                         "Mossrail no longer owns its lock.")
                    before_replace()
                recheck(repo, root, namespace, objects)
                check_case(namespace, name)
                need(loose_tip(namespace, name) == actual, "MR_COLLAB_REF_CONFLICT", "Mossrail branch tip changed.")
                need(owns_lock(namespace, lock, handle) and snapshot(os.fstat(handle)) == staged,
                     "MR_COLLAB_REF_BUSY", "Mossrail no longer owns the unchanged staged lock.")
                os.replace(lock, name, src_dir_fd=namespace, dst_dir_fd=namespace)
                try:
                    os.fsync(namespace)
                except OSError as exc:
                    raise ReviewError("MR_COLLAB_REF_DURABILITY",
                                      "Ref was replaced but sync failed; inspect the tip before retrying.") from exc
    return {"schema": SCHEMA, "ok": True, "ref": "refs/heads/mossrail/" + name,
            "before": actual, "after": target, "changed": changed, "dry_run": not commit}


def create(repo, branch, new_oid, *, commit=False):
    """Validate a pinned loose commit, then optionally create an absent branch."""
    return edit(repo, branch, None, new_oid, commit, None)


def fast_forward(repo, branch, expected_oid, new_oid, *, verify_fast_forward, commit=False,
                 before_replace=None):
    """CAS the branch only if immutable loose-object ancestry proves fast-forward."""
    return edit(repo, branch, pin(expected_oid), new_oid, commit, verify_fast_forward,
                before_replace=before_replace)
