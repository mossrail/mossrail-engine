"""Read-only scoped Git worktree review against verified loose SHA-1 objects.

Never invokes Git or reads config, hooks, attributes, index, or alternates.
An optional branch assertion reads only its explicit local loose heads ref.
The caller supplies the expected commit oid and the explicit non-hidden paths.
"""
import hashlib
import json
import os
import re
import stat
import zlib

from asset_inventory import InventoryError, descend, file_fd, project_root
from scene_dependencies import ref_path

SCHEMA = "mossrail.collab-git/v1"
MAX_PATHS = 128
MAX_OBJECT = 8 * 1024 * 1024
MAX_WORK = 64 * 1024 * 1024
MAX_OBJECTS = 4096
OID = re.compile(r"[0-9a-f]{40}\Z")
REF_PART = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}\Z")
MODE = {b"40000": "tree", b"100644":"file", b"100755":"executable",
        b"120000":"symlink", b"160000":"gitlink"}
PRIVATE = {".git", ".gitattributes", ".gitmodules", "google-services.json", "key.properties"}


class ReviewError(Exception):
    def __init__(self, code, message, path=None):
        super().__init__(message)
        self.code, self.path = code, path


def need(condition, code, message):
    if not condition:
        raise ReviewError(code, message)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def object_id(kind, raw):
    return hashlib.sha1(kind.encode("ascii") + b" " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()


def read_plain(fd, name, expected=None):
    with file_fd(fd, name, expected) as (source, info):
        need(info.st_size <= MAX_OBJECT,
             "MR_COLLAB_GIT_LIMIT", "File exceeds the scoped byte budget.")
        value = bytearray()
        while len(value) < info.st_size:
            data = os.read(source, min(256 * 1024, info.st_size - len(value)))
            need(data, "MR_COLLAB_GIT_CHANGED", "Read was interrupted by a concurrent write.")
            value.extend(data)
    return bytes(value), info.st_mode


class Loose:
    def __init__(self, objects):
        self.objects = objects
        self.decoded = {}
        self.trees = {}
        self.aggregate = 0

    def charge(self, size):
        self.aggregate += size
        need(self.aggregate <= MAX_WORK, "MR_COLLAB_GIT_LIMIT", "Aggregate review budget exceeded.")

    def read(self, oid, expected):
        key = oid, expected
        if key in self.decoded:
            return self.decoded[key]
        need(len(self.decoded) < MAX_OBJECTS, "MR_COLLAB_GIT_LIMIT", "Object count budget exceeded.")
        try:
            with descend(self.objects, (oid[:2],)) as bucket:
                encoded, _ = read_plain(bucket, oid[2:])
        except FileNotFoundError as exc:
            raise ReviewError("MR_COLLAB_GIT_OBJECT_UNAVAILABLE",
                              "Pinned loose object unavailable. Packs, worktrees with Git indirection, and alternates are not scanned.") from exc
        except (OSError, InventoryError) as exc:
            raise ReviewError("MR_COLLAB_GIT_UNSAFE_OBJECT", "Pinned loose object is not a safe regular file.") from exc
        self.charge(len(encoded))
        try:
            inflater = zlib.decompressobj()
            decoded = inflater.decompress(encoded, MAX_OBJECT+1)
        except zlib.error as exc:
            raise ReviewError("MR_COLLAB_GIT_OBJECT_CORRUPT", "Invalid zlib envelope.") from exc
        need(len(decoded) <= MAX_OBJECT, "MR_COLLAB_GIT_LIMIT", "Inflated Git object exceeds budget.")
        need(inflater.eof and not inflater.unused_data and not inflater.unconsumed_tail,
             "MR_COLLAB_GIT_OBJECT_CORRUPT", "Loose object has trailing bytes or incomplete zlib stream.")
        self.charge(len(decoded))
        hdr, sep, raw = decoded.partition(b"\0")
        valid = sep == b"\0" and hdr == expected.encode("ascii")+b" "+str(len(raw)).encode("ascii")
        need(valid and object_id(expected, raw) == oid,
             "MR_COLLAB_GIT_OBJECT_CORRUPT", "Loose object type, declared size, or identity does not match.")
        self.decoded[key] = raw
        return raw

    def root_tree(self, oid):
        commit = self.read(oid, "commit")
        first = commit.split(b"\n", 1)[0]
        need(re.fullmatch(rb"tree [0-9a-f]{40}", first),
             "MR_COLLAB_GIT_OBJECT_CORRUPT", "Pinned commit does not declare a valid SHA-1 tree.")
        return first[5:].decode("ascii")

    def tree(self, oid):
        if oid in self.trees:
            return self.trees[oid]
        raw = self.read(oid, "tree")
        offset, index = 0, {}
        while offset < len(raw):
            need(len(index) < 32768, "MR_COLLAB_GIT_LIMIT", "Tree entry budget exceeded.")
            space = raw.find(b" ", offset, offset + 8)
            end = raw.find(b"\0", space+1, space+256) if space >= 0 else -1
            need(space >= 0 and end > space+1 and end+21 <= len(raw),
                 "MR_COLLAB_GIT_OBJECT_CORRUPT", "Malformed raw tree entry.")
            mode, name = raw[offset:space], raw[space+1:end]
            need(mode in MODE and name not in index and name not in (b".",b"..") and b"/" not in name,
                 "MR_COLLAB_GIT_OBJECT_CORRUPT", "Invalid or duplicate raw tree entry.")
            index[name] = (MODE[mode], raw[end+1:end+21].hex())
            offset = end+21
        self.trees[oid] = index
        return index

    def baseline(self, tree, parts):
        mode, oid = "tree", tree
        for part in parts:
            if mode != "tree":
                return {"kind":mode,"status":"blocked-ancestor"}
            entry = self.tree(oid).get(part.encode("utf-8"))
            if entry is None:
                return {"kind":"absent"}
            mode, oid = entry
        if mode in ("file","executable"):
            raw = self.read(oid, "blob")
            return {"kind":mode,"sha256":sha256(raw),"git_blob_sha1":oid,"bytes":len(raw)}
        return {"kind":mode,"status":"unsupported-mode"}


def worktree(root, parts, store):
    try:
        with descend(root, parts[:-1]) as parent:
            try:
                before = os.stat(parts[-1], dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError:
                return {"kind":"absent"}
            try:
                raw, mode = read_plain(parent, parts[-1], before)
            except FileNotFoundError:
                return {"kind":"unreadable","status":"unsafe-or-changed"}
        store.charge(len(raw))
        return {"kind":"executable" if mode & stat.S_IXUSR else "file", "sha256":sha256(raw),
                "git_blob_sha1":object_id("blob", raw),"bytes":len(raw)}
    except FileNotFoundError:
        return {"kind":"absent"}
    except (OSError, InventoryError):
        return {"kind":"unreadable","status":"unsafe-or-changed"}


def compare(base, current):
    if "status" in base or "status" in current:
        return "blocked"
    if base["kind"] == current["kind"] == "absent":
        return "absent"
    if base["kind"] == "absent":
        return "added"
    if current["kind"] == "absent":
        return "deleted"
    if base["sha256"] != current["sha256"]:
        return "modified"
    if base["kind"] != current["kind"]:
        return "mode-only"
    return "unchanged"


def branch_parts(branch):
    code = "MR_COLLAB_GIT_BRANCH"
    need(isinstance(branch, str) and 1 <= len(branch) <= 240, code,
         "Supply one bounded short local branch name.")
    parts = tuple(branch.split("/"))
    need(len(parts) <= 16 and all(REF_PART.fullmatch(part) and ".." not in part
                                  and not part.endswith((".", ".lock")) for part in parts)
         and parts[0] != "refs" and branch != "HEAD", code,
         "Branch must be a short local name, not a full ref or revision expression.")
    return parts


def confirm_branch(git, parts, commit):
    try:
        with descend(git, ("refs", "heads", *parts[:-1])) as parent:
            with file_fd(parent, parts[-1]) as (fd, info):
                need(info.st_size in (40, 41), "MR_COLLAB_GIT_BRANCH_REF",
                     "Expected one direct loose branch reference.")
                raw = os.read(fd, 42)
                need(len(raw) == info.st_size and re.fullmatch(rb"[0-9a-f]{40}\n?", raw),
                     "MR_COLLAB_GIT_BRANCH_REF", "Expected one direct loose branch reference.")
    except (OSError, InventoryError) as exc:
        raise ReviewError("MR_COLLAB_GIT_BRANCH_REF",
                          "A safe local loose branch reference is required.") from exc
    need(raw[:40].decode("ascii") == commit, "MR_COLLAB_GIT_BRANCH_PIN",
         "Local branch tip does not match the exact commit pin.")


def review(root, commit, paths, *, branch=None):
    """Return an unsigned bounded receipt. Only the caller can trust the pin."""
    need(isinstance(commit, str) and OID.fullmatch(commit), "MR_COLLAB_GIT_PIN",
         "Supply one exact 40-hex SHA-1 commit pin, not a branch, revspec, tag, or abbreviation.")
    need(isinstance(paths, (tuple,list)) and 1 <= len(paths) <= MAX_PATHS,
         "MR_COLLAB_GIT_SCOPE", "Supply one to 128 explicit project paths.")
    targets = {}
    for path in paths:
        try:
            parts = ref_path(path)
        except (InventoryError, TypeError, UnicodeError) as exc:
            raise ReviewError("MR_COLLAB_GIT_SCOPE", "Forbidden or malformed path in review scope.") from exc
        need(path not in targets and not any(i.casefold() in PRIVATE for i in parts),
             "MR_COLLAB_GIT_SCOPE", "Duplicate or prohibited path in review scope.")
        targets[path] = parts
    branch_ref = branch_parts(branch) if branch is not None else None
    results = []
    try:
        with project_root(root) as workspace:
            with descend(workspace, (".git",)) as git:
                if branch_ref is not None:
                    confirm_branch(git, branch_ref, commit)
                with descend(git, ("objects",)) as objects:
                    readonly = Loose(objects)
                    tree = readonly.root_tree(commit)
                    for path, parts in sorted(targets.items()):
                        base = readonly.baseline(tree, parts)
                        if "status" in base:
                            current = {"kind":"not-read"}
                        else:
                            current = worktree(workspace, parts, readonly)
                        results.append({"path":path, "change":compare(base, current),"baseline":base,"worktree":current})
                if branch_ref is not None:
                    confirm_branch(git, branch_ref, commit)
    except (OSError, InventoryError) as exc:
        raise ReviewError("MR_COLLAB_GIT_REPOSITORY",
                          "Expected a real local .git/objects directory; external metadata is never followed.") from exc
    receipt = {"schema":SCHEMA, "ok":all(x["change"]!="blocked" for x in results), "commit_oid":commit,
               "tree_oid":tree, "rows":results, "git_object_format":"loose SHA-1 only",
               "scope":"explicit paths; raw worktree bytes and owner executable bit; no index or filters",
               "snapshot":"sequential descriptor-checked reads, not an atomic worktree lock",
               "identity":"SHA-1 object verification against caller-provided pin; not commit authorship or signature"}
    if branch_ref is not None:
        receipt["branch_provenance"] = {"ref":"refs/heads/" + "/".join(branch_ref),
                                        "commit_oid":commit, "source":"local loose ref"}
    receipt["receipt_sha256"] = sha256(json.dumps(receipt, sort_keys=True, ensure_ascii=True,
                                                 separators=(",", ":")).encode())
    return receipt
