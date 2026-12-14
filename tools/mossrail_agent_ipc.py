"""Bounded same-user UNIX socket transport for the Mossrail local agent API."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import os
from pathlib import Path
import signal
import socket
import stat
import struct
import threading
import time

from asset_inventory import InventoryError, project_root
from mossrail_access_policy import identifier
from mossrail_document import Fault, RPC_LIMIT, Workspace, decode, encode, fail

MAX_PEERS = 4
MAX_FRAMES = 64
MAX_TOTAL = 2 * 1024 * 1024
IDLE_SECONDS = 5.0
SESSION_SECONDS = 30.0
DEFAULT = frozenset({"mossrail.capabilities", "scene.inspect", "scene.query", "scene.validate",
                     "scene.watch", "scene.history", "scene.audit"})


def require(ok, subcode, description):
    if not ok:
        fail("MR_AGENT_IPC_" + subcode, description)


def socket_parts(socket_path):
    try:
        raw = os.fspath(socket_path)
    except TypeError as exc:
        raise Fault("MR_AGENT_IPC_CONFIG", "Supply a normalized absolute local socket path.") from exc
    require(type(raw) is str and raw.startswith("/") and len(os.fsencode(raw)) <= 107
            and "\0" not in raw and all(part not in ("", ".", "..") for part in raw[1:].split("/")),
            "CONFIG", "Supply a normalized absolute local socket path of at most 107 bytes.")
    return Path(raw).parent, Path(raw).name


def inode(info):
    return info.st_dev, info.st_ino


def address_still_owned(parent, name, created):
    try:
        current = os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return False
    return stat.S_ISSOCK(current.st_mode) and inode(current) == created


def peer_same_user(conn):
    raw = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("=iii"))
    _, uid, _ = struct.unpack("=iII", raw)
    return uid == os.geteuid()


def dispatch(work, request, allowed, actor, allow_write):
    from mossrail_agent import METHODS, error, rpc_entry

    if (type(request) is not dict or request.get("jsonrpc") != "2.0"
            or type(request.get("method")) is not str):
        return error(None, -32600, "Invalid Request")
    if "id" not in request:
        # Mirror stdio API: notifications never execute persistent edits.
        return None
    req_id = request["id"]
    if req_id is not None and (type(req_id) not in (int, float, str) or type(req_id) is str
                               and (len(req_id) > 128 or any(0xd800 <= ord(c) <= 0xdfff for c in req_id))):
        return error(None, -32600, "Invalid Request")
    method = request["method"]
    if method not in allowed:
        return error(req_id, -32601, "Method not found", {"code": "MR_AGENT_IPC_METHOD"})
    if METHODS[method][2] == "write":
        supplied = request.get("params", {})
        if not allow_write or type(supplied) is not dict or ("actor" in supplied and supplied["actor"] != actor):
            return error(req_id, -32602, "Invalid local write actor or parameters", {"code": "MR_AGENT_IPC_ACTOR"})
        request = {**request, "params": {**supplied, "actor": actor}}
    result = rpc_entry(work, request)
    if method == "mossrail.capabilities" and result is not None and "result" in result:
        details = result["result"]
        details["methods"] = {name: method for name, method in details["methods"].items() if name in allowed}
        details["transport"] = ["jsonrpc-unix"]
    return result


def session(conn, workspace, engine, allowed, actor, allow_write, stopped):
    from mossrail_agent import error

    deadline = time.monotonic() + SESSION_SECONDS
    incoming = bytearray()
    sent = received = frames = 0

    def reply(response):
        nonlocal sent
        if response is None:
            return True
        payload = encode(response)
        if len(payload) > RPC_LIMIT or sent + len(payload) > MAX_TOTAL:
            return False
        remaining = deadline - time.monotonic()
        if remaining <= 0 or stopped.is_set():
            return False
        conn.settimeout(min(remaining, IDLE_SECONDS))
        conn.sendall(payload)
        sent += len(payload)
        return True

    def terminal():
        # Reserved fixed terminal text when the response budget allows it.
        reply(error(None, -32002, "Local connection exceeds its protocol budget"))

    with Workspace(workspace, engine, read_only=not allow_write) as work:
        while not stopped.is_set() and frames < MAX_FRAMES:
            last = incoming.find(b"\n")
            if last < 0:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return
                conn.settimeout(min(remaining, IDLE_SECONDS))
                piece = conn.recv(min(65_536, max(1, RPC_LIMIT + 1 - len(incoming))))
                if not piece:
                    return
                received += len(piece)
                incoming.extend(piece)
                if received > MAX_TOTAL or len(incoming) > RPC_LIMIT:
                    terminal()
                    return
                continue
            if time.monotonic() >= deadline:
                return
            line = bytes(incoming[:last + 1])
            del incoming[:last + 1]
            frames += 1
            try:
                parsed = decode(line)
            except Fault:
                if not reply(error(None, -32700, "Parse error")):
                    terminal()
                    return
                continue
            if type(parsed) is list:
                result = error(None, -32600, "Local IPC expects one JSON-RPC request per line",
                               {"code": "MR_AGENT_IPC_BATCH"})
            else:
                result = dispatch(work, parsed, allowed, actor, allow_write)
            if not reply(result):
                terminal()
                return


def policy(methods, actor, allow_write):
    from mossrail_agent import METHODS

    require(hasattr(socket, "AF_UNIX") and hasattr(socket, "SO_PEERCRED"), "CONFIG",
            "Linux UNIX sockets and peer credentials are required.")
    require(type(allow_write) is bool and (not allow_write or identifier(actor)), "CONFIG",
            "Write-enabled local IPC requires one fixed trusted actor.")
    if methods is None:
        allowed = DEFAULT
    else:
        require(type(methods) in (tuple, list, set, frozenset) and 0 < len(methods) <= len(METHODS)
                and all(type(name) is str and name in METHODS for name in methods)
                and len(set(methods)) == len(methods), "CONFIG",
                "Supply an exact list of distinct supported methods.")
        allowed = frozenset(methods)
    require(allow_write or all(METHODS[name][2] == "read" for name in allowed), "CONFIG",
            "A read-only listener may not expose write methods.")
    return allowed


def serve_fd(workspace, engine, fd, methods, actor, allow_write):
    """Serve a trusted host-supplied, already-connected local Unix stream."""
    allowed = policy(methods, actor, allow_write)
    require(type(fd) is int and 3 <= fd <= 1_048_575, "CONFIG",
            "Supply one explicit inherited connected UNIX socket descriptor.")
    duplicate = None
    conn = None
    try:
        duplicate = os.dup(fd)
        conn = socket.socket(fileno=duplicate)
        duplicate = None  # the Python socket now owns this duplicate
        require(conn.family == socket.AF_UNIX
                and conn.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_STREAM,
                "CONFIG", "Inherited IPC descriptor must be a UNIX stream socket.")
        conn.getpeername()  # verifies this is connected, not a listening endpoint
        require(peer_same_user(conn), "PEER", "Inherited IPC socket peer must have the host effective UID.")
        try:
            session(conn, workspace, engine, allowed, actor, allow_write, threading.Event())
        except (TimeoutError, ConnectionError):
            return 0
    except (OSError, ValueError) as exc:
        raise Fault("MR_AGENT_IPC_PATH", "Cannot use the inherited UNIX socket endpoint.") from exc
    finally:
        if conn is not None:
            conn.close()
        if duplicate is not None:
            os.close(duplicate)
    return 0


def serve(workspace, engine, socket_path, methods, actor, allow_write):
    """Listen until interrupted; non-loopback transports are not implemented."""
    allowed = policy(methods, actor, allow_write)
    folder, name = socket_parts(socket_path)
    stopped = threading.Event()
    gate = threading.Lock()
    clients = set()

    def worker(conn):
        try:
            with conn:
                session(conn, workspace, engine, allowed, actor, allow_write, stopped)
        except (OSError, Fault, ValueError):
            pass
        finally:
            with gate:
                clients.discard(conn)

    previous_handlers = {}
    if threading.current_thread() is threading.main_thread():
        for signum in (signal.SIGINT, signal.SIGTERM):
            previous_handlers[signum] = signal.signal(signum, lambda *_: stopped.set())
    try:
        with project_root(folder) as fd, ExitStack() as resources:
            info = os.fstat(fd)
            require(info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o700,
                    "PATH", "The socket parent must be owner-only mode 0700.")
            try:
                os.stat(name, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                require(False, "PATH", "The selected socket endpoint already exists.")
            server = resources.enter_context(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
            socket_ref = f"/proc/self/fd/{fd}/{name}"
            # bind fails if anything already occupies the entry. Never remove it.
            server.bind(socket_ref)
            created = inode(os.stat(name, dir_fd=fd, follow_symlinks=False))
            try:
                require(address_still_owned(fd, name, created), "PATH", "Socket changed during creation.")
                entry = os.open(name, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
                try:
                    observed = os.fstat(entry)
                    require(stat.S_ISSOCK(observed.st_mode) and inode(observed) == created,
                            "PATH", "Socket changed before permission setup.")
                    os.chmod(f"/proc/self/fd/{entry}", 0o600)
                    require(stat.S_IMODE(os.fstat(entry).st_mode) == 0o600, "PATH",
                            "Socket could not receive owner-only permissions.")
                finally:
                    os.close(entry)
                with project_root(folder) as current:
                    require(inode(os.fstat(current)) == inode(info) and address_still_owned(current, name, created),
                            "PATH", "Socket parent moved during listener creation.")
                server.listen(MAX_PEERS)
                server.settimeout(.25)
                with ThreadPoolExecutor(max_workers=MAX_PEERS) as workers:
                    try:
                        while not stopped.is_set():
                            try:
                                conn, _ = server.accept()
                            except TimeoutError:
                                continue
                            try:
                                accepted = peer_same_user(conn)
                            except OSError:
                                accepted = False
                            with gate:
                                if len(clients) >= MAX_PEERS or not accepted:
                                    conn.close()
                                    continue
                                clients.add(conn)
                                workers.submit(worker, conn)
                    finally:
                        stopped.set()
                        with gate:
                            for conn in clients:
                                try:
                                    conn.shutdown(socket.SHUT_RDWR)
                                except OSError:
                                    pass
            finally:
                if address_still_owned(fd, name, created):
                    os.unlink(name, dir_fd=fd)
    except (OSError, InventoryError, TypeError, ValueError) as exc:
        raise Fault("MR_AGENT_IPC_PATH", "Cannot use the private UNIX socket endpoint.") from exc
    finally:
        for signum, handler in previous_handlers.items():
            signal.signal(signum, handler)
    return 0
