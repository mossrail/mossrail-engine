"""Small synchronous SDK for Mossrail stdio RPC and a private Unix socket.

Calls are serialized per client. A failed transport is never automatically
reopened or replayed: in particular, a timed-out write may have committed.
This SDK uses only the Python standard library.
"""
from contextlib import contextmanager
import errno
import json
import math
import os
from pathlib import Path
import re
import selectors
import signal
import socket
import stat
import struct
import subprocess
import threading
import time

MAX_REQUEST = 512 * 1024
MAX_RESPONSE = 4 * 1024 * 1024
MAX_ID = (1 << 53) - 1
MAX_TIMEOUT = 60
BLOCK = 64 * 1024
METHOD = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,127}")
DIAGNOSTIC = re.compile(r"[A-Z][A-Z0-9_]{1,63}")
DEFAULT_CLI = Path(__file__).resolve().parents[1] / "mossrail"


class SDKError(RuntimeError):
    def __init__(self, code, message, *, request_id=None, rpc_code=None, outcome_unknown=False):
        super().__init__(message)
        self.code = code
        self.request_id = request_id
        self.rpc_code = rpc_code
        self.outcome_unknown = outcome_unknown


def timeout_value(value):
    if type(value) not in (int, float) or not 0 < value <= MAX_TIMEOUT:
        raise SDKError("MR_SDK_ARGUMENT", "Expected a timeout in (0, 60] seconds.")
    return float(value)


def before(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise SDKError("MR_SDK_TIMEOUT", "Local RPC deadline exceeded.")
    return remaining


def wait(fd, event, deadline):
    with selectors.DefaultSelector() as ready:
        ready.register(fd,event)
        if not ready.select(before(deadline)):
            raise SDKError("MR_SDK_TIMEOUT", "Local RPC deadline exceeded.")


def parameter_shape(value):
    remaining = 32768

    def check(item,depth):
        nonlocal remaining
        remaining -= 1
        if remaining < 0 or depth > 32:
            raise ValueError
        kind = type(item)
        if kind is dict:
            if len(item)>remaining:
                raise ValueError
            for key,value in item.items():
                if type(key) is not str or len(key)>MAX_REQUEST:
                    raise ValueError
                check(value,depth+1)
        elif kind is list:
            if len(item)>remaining:
                raise ValueError
            for value in item:
                check(value,depth+1)
        elif kind is str:
            if len(item)>MAX_REQUEST:
                raise ValueError
        elif kind is int:
            if not -(1 << 63) <= item < 1 << 64:
                raise ValueError
        elif kind is float:
            if not math.isfinite(item):
                raise ValueError
        elif kind not in (bool,type(None)):
            raise ValueError
    check(value,0)


def request_line(number,method,params):
    if type(method) is not str or METHOD.fullmatch(method) is None or type(params) is not dict:
        raise SDKError("MR_SDK_ARGUMENT", "Expected a symbolic method and JSON object parameters.")
    try:
        parameter_shape(params)
        encoder=json.JSONEncoder(ensure_ascii=False,separators=(",",":"),allow_nan=False)
        body=bytearray()
        for chunk in encoder.iterencode({"jsonrpc":"2.0","id":number,"method":method,"params":params}):
            raw=chunk.encode("utf-8")
            if len(body)+len(raw)+1>MAX_REQUEST:
                raise SDKError("MR_SDK_LIMIT", "Local RPC request exceeds the byte limit.")
            body.extend(raw)
        body.append(10)
        return body
    except (TypeError,ValueError,RecursionError,UnicodeError):
        raise SDKError("MR_SDK_ARGUMENT", "Parameters are not bounded UTF-8 JSON data.") from None


def parse_reply(raw,request_id):
    def pairs(items):
        result={}
        for key,value in items:
            if key in result:
                raise ValueError
            result[key]=value
        return result

    def invalid(_):
        raise ValueError

    def finite(value):
        number=float(value)
        if not math.isfinite(number):
            raise ValueError
        return number

    try:
        message=json.loads(raw.decode("utf-8"),object_pairs_hook=pairs,parse_constant=invalid,parse_float=finite)
        if (type(message) is not dict or message.get("jsonrpc")!="2.0"
                or type(message.get("id")) is not int or message["id"]!=request_id):
            raise ValueError
        if message.keys()=={"jsonrpc","id","result"}:
            return message["result"],None
        if message.keys()!={"jsonrpc","id","error"}:
            raise ValueError
        err=message["error"]
        if (type(err) is not dict or not {"code","message"} <= err.keys() <= {"code","message","data"}
                or type(err["code"]) is not int or type(err["message"]) is not str):
            raise ValueError
        data=err.get("data")
        semantic=data.get("code") if type(data) is dict else None
        code=semantic if type(semantic) is str and DIAGNOSTIC.fullmatch(semantic) else err["code"]
        reason="".join(ch if ch.isprintable() else " " for ch in err["message"][:512]).strip()
        return None,SDKError(code,reason or "Local RPC call rejected.",request_id=request_id,rpc_code=err["code"])
    except (TypeError,ValueError,RecursionError,UnicodeError):
        raise SDKError("MR_SDK_PROTOCOL", "Invalid or mismatched local RPC reply.") from None


class _Client:
    def __init__(self,timeout):
        self._timeout=timeout_value(timeout)
        self._mutex=threading.Lock()
        self._number=0
        self._closed=False
        self._read_fd=self._write_fd=None

    def __enter__(self):
        if self._closed:
            raise SDKError("MR_SDK_CLOSED", "Local RPC transport is closed.")
        return self

    def __exit__(self,kind,exc,trace):
        self.close()

    def _retire(self, *, interrupted=False):
        if not self._closed:
            self._closed=True
            self._dispose(interrupted=interrupted)
            self._read_fd=self._write_fd=None

    def close(self):
        with self._mutex:
            self._retire()

    def call(self,method,params=None,timeout=None):
        duration=self._timeout if timeout is None else timeout_value(timeout)
        deadline=time.monotonic()+duration
        if not self._mutex.acquire(timeout=before(deadline)):
            raise SDKError("MR_SDK_TIMEOUT", "Local RPC deadline exceeded before sending.")
        try:
            if self._closed:
                raise SDKError("MR_SDK_CLOSED", "Local RPC transport is closed.")
            if self._number>=MAX_ID:
                self._retire()
                raise SDKError("MR_SDK_LIMIT", "Local RPC request IDs are exhausted.")
            number=self._number+1
            body=request_line(number,method,{} if params is None else params)
            before(deadline)
            self._number=number
            sent=0
            try:
                while sent<len(body):
                    before(deadline)
                    try:
                        wrote=os.write(self._write_fd,memoryview(body)[sent:sent+BLOCK])
                    except BlockingIOError:
                        wait(self._write_fd,selectors.EVENT_WRITE,deadline)
                        continue
                    if wrote<=0:
                        raise SDKError("MR_SDK_TRANSPORT","Local RPC transport stopped accepting requests.")
                    sent+=wrote
                reply=bytearray()
                while True:
                    before(deadline)
                    try:
                        chunk=os.read(self._read_fd,min(BLOCK,MAX_RESPONSE+1-len(reply)))
                    except BlockingIOError:
                        wait(self._read_fd,selectors.EVENT_READ,deadline)
                        continue
                    if not chunk:
                        raise SDKError("MR_SDK_TRANSPORT","Local RPC transport ended before a complete reply.")
                    reply.extend(chunk)
                    if len(reply)>MAX_RESPONSE:
                        raise SDKError("MR_SDK_LIMIT","Local RPC reply exceeds its byte limit.")
                    newline=reply.find(b"\n",len(reply)-len(chunk))
                    if newline>=0:
                        if newline!=len(reply)-1:
                            raise SDKError("MR_SDK_PROTOCOL","Local RPC server sent unsolicited trailing data.")
                        break
                result,remote_error=parse_reply(reply,number)
                before(deadline)
            except SDKError as failure:
                self._retire(interrupted=True)
                raise SDKError(failure.code,str(failure),request_id=number,outcome_unknown=sent>0) from None
            except (OSError,ValueError):
                self._retire(interrupted=True)
                raise SDKError("MR_SDK_TRANSPORT","Local RPC I/O failed.",
                               request_id=number,outcome_unknown=sent>0) from None
            except BaseException:
                self._retire(interrupted=True)
                raise
            if remote_error is not None:
                raise remote_error
            return result
        finally:
            self._mutex.release()


class RpcClient(_Client):
    """Run one explicitly selected local executable with persistent RPC pipes."""
    def __init__(self,workspace,cli=None,engine=None,allow_write=False,timeout=3):
        super().__init__(timeout)
        if type(allow_write) is not bool:
            raise SDKError("MR_SDK_ARGUMENT","allow_write must be boolean.")
        self._process=None
        try:
            root=Path(workspace).resolve(strict=True)
            if not root.is_dir():
                raise OSError
            binary=Path(DEFAULT_CLI if cli is None else cli).resolve(strict=True)
            argv=[str(binary),"--workspace",str(root)]
            if engine is not None:
                argv.extend(("--engine",str(Path(engine).resolve(strict=True))))
            argv.append("rpc")
            if allow_write:
                argv.append("--allow-write")
            process=subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL,bufsize=0,start_new_session=True)
            self._process=process
            self._read_fd=process.stdout.fileno()
            self._write_fd=process.stdin.fileno()
            os.set_blocking(self._read_fd,False)
            os.set_blocking(self._write_fd,False)
        except (OSError,TypeError,ValueError,RuntimeError):
            self._retire(interrupted=True)
            raise SDKError("MR_SDK_TRANSPORT","Could not start the trusted local Mossrail RPC executable.") from None

    def _dispose(self,*,interrupted):
        process,self._process=self._process,None
        if process is None:
            return
        for stream in (process.stdin,process.stdout):
            try: stream.close()
            except OSError: pass

        def reap(delay):
            try:
                process.wait(timeout=delay)
                return True
            except subprocess.TimeoutExpired:
                return False

        if not interrupted and reap(.15):
            return
        if process.poll() is None:
            try: os.killpg(process.pid,signal.SIGTERM)
            except OSError: pass
        if reap(.1):
            return
        if process.poll() is None:
            try: os.killpg(process.pid,signal.SIGKILL)
            except OSError: pass
        reap(.2)


@contextmanager
def private_parent(path):
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
    fd=os.open("/",flags)
    try:
        for part in path.parts[1:]:
            if part in (".","..",""):
                raise ValueError
            child=os.open(part,flags,dir_fd=fd)
            os.close(fd)
            fd=child
        info=os.fstat(fd)
        if info.st_uid!=os.geteuid() or info.st_mode&0o077:
            raise OSError
        yield fd,info
    finally:
        os.close(fd)


def check_unix_peer(peer):
    if (type(peer) is not socket.socket or peer.family!=socket.AF_UNIX
            or peer.getsockopt(socket.SOL_SOCKET,socket.SO_TYPE)!=socket.SOCK_STREAM):
        raise OSError
    peer.getpeername()  # Anonymous socketpairs legitimately report an empty name.
    if not hasattr(socket,"SO_PEERCRED"):
        raise OSError
    credentials=peer.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,struct.calcsize("=iII"))
    _,uid,_=struct.unpack("=iII",credentials)
    if uid!=os.geteuid():
        raise OSError


class UnixClient(_Client):
    """Connect to a private same-user AF_UNIX endpoint, never a TCP origin."""

    @classmethod
    def from_socket(cls,conn,timeout=3):
        """Adopt an already connected same-user AF_UNIX stream.

        Ownership transfers only after validation and a successful nonblocking
        setup. This does not resolve or connect any pathname.
        """
        client=cls.__new__(cls)
        _Client.__init__(client,timeout)
        client._socket=None
        try:
            check_unix_peer(conn)
            conn.setblocking(False)
        except (OSError,TypeError,ValueError):
            raise SDKError("MR_SDK_TRANSPORT","Expected a connected private same-user Unix stream.") from None
        client._socket=conn
        client._read_fd=client._write_fd=conn.fileno()
        return client

    def __init__(self,socket_path,timeout=3):
        super().__init__(timeout)
        self._socket=None
        try:
            path=Path(socket_path).absolute()
            if not path.name or path.name in (".","..") or len(os.fsencode(path))>107:
                raise ValueError
            deadline=time.monotonic()+self._timeout
            # Mirror listener path restrictions and connect relative to the
            # verified parent directory rather than re-traversing its name.
            with private_parent(path.parent) as (parent,info):
                first=os.stat(path.name,dir_fd=parent,follow_symlinks=False)
                if not stat.S_ISSOCK(first.st_mode) or first.st_uid!=os.geteuid() or first.st_mode&0o077:
                    raise OSError
                endpoint=f"/proc/self/fd/{parent}/{path.name}"
                if len(os.fsencode(endpoint))>107:
                    raise ValueError
                peer=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
                self._socket=peer
                peer.setblocking(False)
                status=peer.connect_ex(endpoint)
                if status in (errno.EINPROGRESS,errno.EALREADY,errno.EWOULDBLOCK):
                    wait(peer.fileno(),selectors.EVENT_WRITE,deadline)
                    status=peer.getsockopt(socket.SOL_SOCKET,socket.SO_ERROR)
                if status:
                    raise OSError
                before(deadline)
                with private_parent(path.parent) as (current_fd,current_dir):
                    current=os.stat(path.name,dir_fd=current_fd,follow_symlinks=False)
                    if (current_dir.st_dev,current_dir.st_ino)!=(info.st_dev,info.st_ino) or (
                            current.st_dev,current.st_ino,current.st_uid,current.st_mode)!=(
                            first.st_dev,first.st_ino,first.st_uid,first.st_mode):
                        raise OSError
                check_unix_peer(peer)
            self._read_fd=self._write_fd=peer.fileno()
        except SDKError:
            self._retire(interrupted=True)
            raise
        except (OSError,TypeError,ValueError,RuntimeError):
            self._retire(interrupted=True)
            raise SDKError("MR_SDK_TRANSPORT","Could not connect to the private local Mossrail socket.") from None

    def _dispose(self,*,interrupted):
        peer,self._socket=self._socket,None
        if peer is not None:
            peer.close()
