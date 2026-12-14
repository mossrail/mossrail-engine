"""Private SQLite saves with optimistic revisions and content-addressed chunks."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat

from asset_inventory import InventoryError, project_root
from mossrail_save_model import SaveFault, encode, state

SCOPE = {"local", "server"}
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
DATABASE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}\Z")
HASH = re.compile(r"[0-9a-f]{64}\Z")
APP_ID = 0x4D525356
MAX_REVISIONS = 512
MAX_MANIFEST_BYTES = 128 * 1024
MAX_CHUNK_BYTES = 16 * 1024 * 1024
MAX_DB_FILE = 128 * 1024 * 1024
READ = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK

DDL = (
    "CREATE TABLE heads(scope TEXT, owner TEXT, slot TEXT, rev INTEGER NOT NULL,"
    " PRIMARY KEY(scope,owner,slot)) WITHOUT ROWID",
    "CREATE TABLE revisions(scope TEXT, owner TEXT, slot TEXT, rev INTEGER,"
    " digest TEXT NOT NULL, manifest BLOB NOT NULL, PRIMARY KEY(scope,owner,slot,rev)) WITHOUT ROWID",
    "CREATE TABLE chunks(scope TEXT, owner TEXT, slot TEXT, digest TEXT,"
    " payload BLOB NOT NULL, PRIMARY KEY(scope,owner,slot,digest)) WITHOUT ROWID",
)


def require(condition, code, message):
    if not condition:
        raise SaveFault(code, message)


def ident(scope, owner, slot):
    require(type(scope) is str and scope in SCOPE and all(
        type(name) is str and ID.fullmatch(name) for name in (owner, slot)
    ), "MR_SAVE_SCHEMA", "Expected an exact local/server scope and bounded owner and slot IDs.")
    return scope, owner, slot


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":"),
                      sort_keys=True).encode("ascii")


def unpack(raw):
    def pairs(rows):
        result = {}
        for key, value in rows:
            require(key not in result, "MR_SAVE_CORRUPT", "Invalid duplicate save data key.")
            result[key] = value
        return result

    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs)
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise SaveFault("MR_SAVE_CORRUPT", "Invalid stored save data.") from exc


def plain(info):
    return (stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid() and info.st_nlink == 1
            and stat.S_IMODE(info.st_mode) == 0o600 and info.st_size <= MAX_DB_FILE)


class Store:
    def __init__(self, path):
        candidate = Path(path)
        require(DATABASE_NAME.fullmatch(candidate.name) and ".." not in candidate.parts,
                "MR_SAVE_STORAGE", "Expected a simple database filename in a private directory.")
        self.parent = candidate.parent.absolute()
        self.name = candidate.name
        with self._connect(write=True, initialize=True):
            pass

    @contextmanager
    def _connect(self, *, write=False, initialize=False):
        connection = None
        pinned = None
        try:
            with project_root(self.parent) as parent:
                folder = os.fstat(parent)
                require(folder.st_uid == os.geteuid() and stat.S_IMODE(folder.st_mode) == 0o700,
                        "MR_SAVE_STORAGE", "The save database parent must be operator-owned and mode 0700.")
                if initialize:
                    try:
                        fresh = os.open(self.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                                        | os.O_CLOEXEC, 0o600, dir_fd=parent)
                    except FileExistsError:
                        pass
                    else:
                        os.close(fresh)
                        os.fsync(parent)
                pinned = os.open(self.name, READ, dir_fd=parent)
                info = os.fstat(pinned)
                require(plain(info), "MR_SAVE_STORAGE", "The save database must be a private regular file.")
                for suffix in ("-journal", "-wal", "-shm"):
                    try:
                        sidecar = os.stat(self.name + suffix, dir_fd=parent, follow_symlinks=False)
                    except FileNotFoundError:
                        continue
                    require(suffix == "-journal" and plain(sidecar), "MR_SAVE_STORAGE",
                            "Unexpected save database journal storage.")
                location = f"/proc/self/fd/{parent}/{self.name}"
                connection = sqlite3.connect(f"file:{location}?mode=rw", timeout=8, uri=True,
                                             isolation_level=None)
                connection.execute("PRAGMA trusted_schema=OFF")
                connection.execute("PRAGMA synchronous=FULL")
                require(connection.execute("PRAGMA journal_mode").fetchone()[0] == "delete",
                        "MR_SAVE_STORAGE", "Only the private SQLite rollback journal is supported.")
                page_size = connection.execute("PRAGMA page_size").fetchone()[0]
                page_cap = MAX_DB_FILE // page_size
                max_pages = connection.execute(f"PRAGMA max_page_count={page_cap}").fetchone()[0]
                require(max_pages <= page_cap, "MR_SAVE_STORAGE", "Save database exceeds its page budget.")
                connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                current_id = connection.execute("PRAGMA application_id").fetchone()[0]
                if initialize and current_id == 0:
                    require(connection.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] == 0,
                            "MR_SAVE_STORAGE", "Refusing an existing unrelated SQLite database.")
                    for command in DDL:
                        connection.execute(command)
                    connection.execute(f"PRAGMA application_id={APP_ID}")
                    connection.execute("PRAGMA user_version=1")
                    current_id = APP_ID
                require(current_id == APP_ID and connection.execute("PRAGMA user_version").fetchone()[0] == 1,
                        "MR_SAVE_STORAGE", "Unexpected SQLite save-store identity or version.")
                yield connection
                with project_root(self.parent) as live:
                    current = os.stat(self.name, dir_fd=live, follow_symlinks=False)
                    current_parent = os.fstat(live)
                    require(plain(current) and (current.st_dev,current.st_ino) == (info.st_dev,info.st_ino)
                            and (folder.st_dev,folder.st_ino) == (current_parent.st_dev,current_parent.st_ino),
                            "MR_SAVE_STORAGE", "Save storage changed during its transaction.")
                connection.commit()
        except (OSError, sqlite3.Error, InventoryError) as exc:
            raise SaveFault("MR_SAVE_STORAGE", "The private save database could not complete the transaction.") from exc
        finally:
            if connection is not None:
                connection.close()  # an unfinished SQLite transaction rolls back
            if pinned is not None:
                os.close(pinned)

    @staticmethod
    def _result(key, rev, fingerprint, model, recovered=False):
        scope, owner, slot = key
        return {"scope": scope, "owner": owner, "slot": slot, "rev": rev,
                "sha256": fingerprint, "state": model, "recovered": recovered}

    @staticmethod
    def _head(connection, key):
        result = connection.execute("SELECT rev FROM heads WHERE scope=? AND owner=? AND slot=?", key).fetchone()
        if result is not None:
            require(type(result[0]) is int and 1 <= result[0] <= MAX_REVISIONS,
                    "MR_SAVE_CORRUPT", "Invalid save head revision.")
            return result[0]
        return 0

    def commit(self, scope, owner, slot, raw, expected=None):
        key = ident(scope, owner, slot)
        expected = 0 if expected is None else expected
        require(type(expected) is int and 0 <= expected <= MAX_REVISIONS,
                "MR_SAVE_SCHEMA", "Expected a bounded revision number (zero for a new slot).")
        model = state(raw)
        fingerprint = digest(encode(model))
        chunks = {}

        def add(value):
            data = canonical(value)
            require(len(data) <= MAX_CHUNK_BYTES, "MR_SAVE_SCHEMA", "Save chunk exceeds its byte limit.")
            key = digest(data)
            chunks[key] = data
            return key

        manifest = {"profile": add(model["profile"]), "worlds": {
            world_id: {name: add(world[name]) for name in ("entities", "components", "checkpoint")}
            for world_id, world in model["worlds"].items()}}
        manifest_bytes = canonical(manifest)
        require(len(manifest_bytes) <= MAX_MANIFEST_BYTES, "MR_SAVE_SCHEMA", "Save manifest exceeds its byte limit.")
        with self._connect(write=True) as connection:
            head = self._head(connection, key)
            require(head == expected, "MR_SAVE_CONFLICT", "The current save revision does not match the expected revision.")
            require(head < MAX_REVISIONS, "MR_SAVE_LIMIT", "The slot revision budget is exhausted.")
            if head:
                self._load_revision(connection, key, head)
            rev = head + 1
            for chunk, data in chunks.items():
                connection.execute("INSERT OR IGNORE INTO chunks VALUES (?,?,?,?,?)", (*key, chunk, data))
                stored = connection.execute(
                    "SELECT payload FROM chunks WHERE scope=? AND owner=? AND slot=? AND digest=?",
                    (*key, chunk)).fetchone()
                require(stored is not None and stored[0] == data,
                        "MR_SAVE_CORRUPT", "Existing save chunk failed integrity verification.")
            connection.execute("INSERT INTO revisions VALUES (?,?,?,?,?,?)",
                               (*key, rev, fingerprint, manifest_bytes))
            connection.execute("INSERT INTO heads VALUES (?,?,?,?) ON CONFLICT(scope,owner,slot)"
                               " DO UPDATE SET rev=excluded.rev", (*key, rev))
        return self._result(key, rev, fingerprint, model)

    def _load_revision(self, connection, key, rev):
        row = connection.execute("SELECT digest,manifest FROM revisions WHERE scope=? AND owner=? AND slot=? AND rev=?",
                                 (*key, rev)).fetchone()
        require(row is not None and type(row[0]) is str and HASH.fullmatch(row[0])
                and type(row[1]) is bytes and len(row[1]) <= MAX_MANIFEST_BYTES,
                "MR_SAVE_CORRUPT", "Save revision is missing or malformed.")
        fingerprint, raw_manifest = row
        manifest = unpack(raw_manifest)
        require(type(manifest) is dict and manifest.keys() == {"profile", "worlds"}
                and type(manifest["worlds"]) is dict and len(manifest["worlds"]) <= 256,
                "MR_SAVE_CORRUPT", "Save revision manifest is malformed.")
        decoded = {}
        total = 0

        def fetch(chunk):
            nonlocal total
            require(type(chunk) is str and HASH.fullmatch(chunk), "MR_SAVE_CORRUPT", "Invalid save chunk digest.")
            if chunk not in decoded:
                stored = connection.execute(
                    "SELECT payload FROM chunks WHERE scope=? AND owner=? AND slot=? AND digest=?",
                    (*key, chunk)).fetchone()
                require(stored is not None and type(stored[0]) is bytes and len(stored[0]) <= MAX_CHUNK_BYTES
                        and digest(stored[0]) == chunk, "MR_SAVE_CORRUPT", "Stored save chunk failed checksum.")
                decoded[chunk] = unpack(stored[0]), len(stored[0])
            value, size = decoded[chunk]
            total += size
            require(total <= MAX_CHUNK_BYTES, "MR_SAVE_CORRUPT", "Saved game exceeds its read budget.")
            return value

        profile = fetch(manifest["profile"])
        worlds = {}
        for world_id, refs in manifest["worlds"].items():
            require(type(refs) is dict and refs.keys() == {"entities", "components", "checkpoint"},
                    "MR_SAVE_CORRUPT", "Saved world references are malformed.")
            worlds[world_id] = {name: fetch(ref) for name, ref in refs.items()}
        try:
            reconstructed = state({"version": 2, "profile": profile, "worlds": worlds})
            actual = digest(encode(reconstructed))
        except SaveFault as exc:
            raise SaveFault("MR_SAVE_CORRUPT", "Saved game failed schema verification.") from exc
        require(actual == fingerprint, "MR_SAVE_CORRUPT", "Saved game failed its full revision checksum.")
        return fingerprint, reconstructed

    def load(self, scope, owner, slot, recover=False):
        key = ident(scope, owner, slot)
        require(type(recover) is bool, "MR_SAVE_SCHEMA", "Recovery must be an explicit boolean.")
        with self._connect() as connection:
            head = self._head(connection, key)
            require(head != 0, "MR_SAVE_NOT_FOUND", "No save exists in the requested scope and slot.")
            for rev in range(head, 0, -1):
                try:
                    checksum, model = self._load_revision(connection, key, rev)
                except SaveFault as exc:
                    if not recover or exc.code != "MR_SAVE_CORRUPT" or rev == 1:
                        raise
                else:
                    return self._result(key, rev, checksum, model, recovered=(rev != head))

    def history(self, scope, owner, slot):
        key = ident(scope, owner, slot)
        with self._connect() as connection:
            rows = connection.execute("SELECT rev,digest FROM revisions WHERE scope=? AND owner=? AND slot=?"
                                      " ORDER BY rev DESC LIMIT ?", (*key, MAX_REVISIONS + 1)).fetchall()
            require(len(rows) <= MAX_REVISIONS and all(type(rev) is int and 1 <= rev <= MAX_REVISIONS
                    and type(sha) is str and HASH.fullmatch(sha) for rev, sha in rows),
                    "MR_SAVE_CORRUPT", "Invalid save history index.")
            return [{"rev": rev, "sha256": sha} for rev, sha in rows]

    def stats(self, scope, owner, slot):
        key = ident(scope, owner, slot)
        with self._connect() as connection:
            revisions = connection.execute(
                "SELECT count(*) FROM revisions WHERE scope=? AND owner=? AND slot=?", key).fetchone()[0]
            chunks, size = connection.execute(
                "SELECT count(*),coalesce(sum(length(payload)),0) FROM chunks WHERE scope=? AND owner=? AND slot=?",
                key).fetchone()
            return {"revisions": revisions, "chunks": chunks, "chunk_bytes": size}
