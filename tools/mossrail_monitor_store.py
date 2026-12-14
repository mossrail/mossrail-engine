"""Private bounded workspace journal for cooperating local monitor sessions."""
from contextlib import contextmanager
import fcntl
import os
import re
import stat

from asset_inventory import InventoryError, descend, file_fd, project_root
from mossrail_access_policy import identifier
from mossrail_document import Fault, decode, encode, fail, write_new

NAME = re.compile(r"\.?[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
MAX_EVENTS = 512
MAX_BYTES = 512 * 1024
MAX_SESSIONS = 256
LOCK = ".monitor.lock"
STATE = {"created": "ready", "started": "running", "cancel_requested": "cancelling",
         "finished": "finished", "cancelled": "cancelled", "failed": "failed"}


def require(ok, code, message):
    if not ok:
        fail("MR_MONITOR_" + code, message)


def state(record):
    current = None
    for event in record["events"]:
        kind = event["kind"]
        if kind == "cancel_requested" and current != "running":
            continue
        current = STATE.get(kind, current)
    return current


def owned(info, mode):
    return info.st_uid == os.geteuid() and not stat.S_IMODE(info.st_mode) & ~mode


@contextmanager
def opened(workspace, journal, *, create_dir=False, exclusive=False):
    require(type(journal) is str and NAME.fullmatch(journal) and journal.casefold() != ".git",
            "PATH", "Use one safe ASCII monitor directory name.")
    try:
        with project_root(getattr(workspace, "path", workspace)) as workspace_fd:
            if create_dir:
                try:
                    os.mkdir(journal, mode=0o700, dir_fd=workspace_fd)
                    os.fsync(workspace_fd)
                except FileExistsError:
                    pass
            with descend(workspace_fd, (journal,)) as fd:
                require(owned(os.fstat(fd), 0o700), "PATH", "The monitor directory must be private.")
                flags = os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
                if create_dir:
                    flags |= os.O_CREAT
                lock = os.open(LOCK, flags, 0o600, dir_fd=fd)
                try:
                    info = os.fstat(lock)
                    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                            and owned(info, 0o600), "PATH", "The monitor lock must be a private file.")
                    fcntl.flock(lock, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
                    current = os.stat(LOCK, dir_fd=fd, follow_symlinks=False)
                    require((info.st_dev, info.st_ino) == (current.st_dev, current.st_ino),
                            "PATH", "The monitor lock changed.")
                    yield fd
                finally:
                    os.close(lock)
    except FileNotFoundError as exc:
        raise Fault("MR_MONITOR_REFERENCE", "The monitor journal is unavailable.") from exc
    except (OSError, InventoryError, TypeError, ValueError) as exc:
        raise Fault("MR_MONITOR_PATH", "Cannot safely access the monitor journal.") from exc


def event_ok(event):
    return type(event) is dict and type(event.get("kind")) is str and 0 < len(event["kind"]) <= 64


def session_name(session):
    require(identifier(session), "ID", "Use a safe monitor session ID.")
    return session + ".json"


def load(fd, session):
    name = session_name(session)
    with file_fd(fd, name) as (source, info):
        require(owned(info, 0o600) and 0 < info.st_size <= MAX_BYTES, "RECORD",
                "Expected a private monitor session within the byte budget.")
        with os.fdopen(os.dup(source), "rb") as stream:
            raw = stream.read(info.st_size + 1)
        require(len(raw) == info.st_size, "RECORD", "Monitor session changed during reading.")
    try:
        record = decode(raw)
    except Fault as exc:
        raise Fault("MR_MONITOR_RECORD", "Invalid monitor session JSON.") from exc
    require(type(record) is dict and record.keys() == {"session", "agent", "events"}
            and record["session"] == session and identifier(record["agent"])
            and type(record["events"]) is list and 1 <= len(record["events"]) <= MAX_EVENTS
            and all(event_ok(event) for event in record["events"])
            and record["events"][0] == {"kind": "created"},
            "RECORD", "Malformed monitor session history.")
    return record


def list_ids(fd):
    ids = []
    with os.scandir(fd) as entries:
        for index, entry in enumerate(entries):
            require(index <= MAX_SESSIONS + 1, "LIMIT", "Monitor directory entry limit exceeded.")
            if entry.name.endswith(".json") and identifier(entry.name[:-5]):
                ids.append(entry.name[:-5])
    require(len(ids) <= MAX_SESSIONS, "LIMIT", "Monitor session limit exceeded.")
    return sorted(ids)


def store(fd, record, *, replace):
    name = session_name(record["session"])
    try:
        data = encode(record)
        require(len(data) <= MAX_BYTES, "LIMIT", "Monitor session byte limit exceeded.")
        # Decode verifies JSON compatibility (including non-finite values).
        decode(data)
    except (TypeError, ValueError, UnicodeError, RecursionError) as exc:
        raise Fault("MR_MONITOR_RECORD", "Invalid monitor event data.") from exc
    except Fault as exc:
        if exc.data["code"].startswith("MR_MONITOR_"):
            raise
        raise Fault("MR_MONITOR_RECORD", "Invalid monitor event data.") from exc
    write_new(fd, name, data, replace=replace)
    return record


def create(workspace, journal, session, agent):
    session_name(session)
    require(identifier(agent), "ID", "Use a safe monitor agent ID.")
    with opened(workspace, journal, create_dir=True, exclusive=True) as fd:
        ids = list_ids(fd)
        require(session not in ids, "EXISTS", "Monitor session already exists.")
        require(len(ids) < MAX_SESSIONS, "LIMIT", "Monitor session limit exceeded.")
        return store(fd, {"session": session, "agent": agent, "events": [{"kind": "created"}]},
                     replace=False)


def append(workspace, journal, session, event, *, allowed_states=None):
    require(event_ok(event) and event["kind"] != "created", "RECORD",
            "Expected one new monitor event kind.")
    with opened(workspace, journal, exclusive=True) as fd:
        record = load(fd, session)
        require(allowed_states is None or state(record) in allowed_states, "STATE",
                "Monitor session is not in the required state.")
        require(len(record["events"]) < MAX_EVENTS, "LIMIT", "Monitor session event limit exceeded.")
        record["events"].append(event)
        return store(fd, record, replace=True)


def read(workspace, journal, session=None):
    with opened(workspace, journal) as fd:
        if session is not None:
            return load(fd, session)
        return [load(fd, item) for item in list_ids(fd)]
