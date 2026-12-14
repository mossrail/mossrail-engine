"""Serve the trusted editor and one bounded scene API on local IPv4 only."""
import json
import re
import socket
import socketserver
import threading
import time
from http import HTTPStatus

from mossrail_document import Fault, decode, encode

IP = "127.0.0.1"
API = b"/api/scene"
MAX_HEADER_BYTES = 8192
MAX_BODY_BYTES = 128 * 1024
MAX_EDITOR_BYTES = 4 * 1024 * 1024
MAX_RESULT_BYTES = 512 * 1024
MAX_CONNECTIONS = 8
READ_SECONDS = 3.0
WRITE_SECONDS = 2.0
HEADER_NAME = re.compile(rb"[!#$%&'*+.^_`|~0-9A-Za-z-]+\Z")
METHOD = re.compile(rb"[A-Z]{1,16}\Z")
TOKEN = re.compile(rb"(?i:Bearer) ([0-9a-f]{64})\Z")
MEDIA = re.compile(rb"application/json(?:[ \t]*;[ \t]*charset[ \t]*=[ \t]*(?:utf-8|\"utf-8\"))?\Z", re.IGNORECASE)
CSP = (
    b"default-src 'none'; script-src 'unsafe-inline' 'wasm-unsafe-eval'; style-src 'unsafe-inline'; "
    b"connect-src 'self'; img-src data: blob:; media-src data: blob:; font-src data: blob:; "
    b"frame-src 'self' blob:; frame-ancestors 'none'; object-src 'none'; "
    b"base-uri 'none'; form-action 'none'"
)


class Rejected(Fault):
    def __init__(self, status, code, message):
        super().__init__(code, message)
        self.status = status


def deny(status, code, message):
    raise Rejected(status, code, message)


def response(status, body, *, editor=False):
    media = b"text/html; charset=utf-8" if editor else b"application/json; charset=utf-8"
    return b"".join((
        f"HTTP/1.1 {status} {HTTPStatus(status).phrase}\r\n".encode("ascii"),
        b"Content-Type: ", media, b"\r\n",
        f"Content-Length: {len(body)}\r\n".encode("ascii"),
        b"Connection: close\r\n",
        b"Cache-Control: no-store\r\n",
        b"X-Content-Type-Options: nosniff\r\n",
        b"X-Frame-Options: DENY\r\n",
        b"Referrer-Policy: no-referrer\r\n",
        b"Cross-Origin-Resource-Policy: same-origin\r\n",
        b"Content-Security-Policy: ", (CSP if editor else b"default-src 'none'; frame-ancestors 'none'"),
        b"\r\n\r\n", body,
    ))


def error(status, diagnostic):
    data = {"ok": False, "diagnostic": diagnostic}
    try:
        body = encode(data)
    except (ValueError, TypeError, UnicodeError, RecursionError):
        body = b'{"ok":false,"diagnostic":{"code":"MR_LIVE_JSON","severity":"error","message":"Invalid request."}}\n'
    if len(body) > MAX_RESULT_BYTES:
        body = b'{"ok":false,"diagnostic":{"code":"MR_LIVE_RESPONSE","severity":"error","message":"Response exceeds its byte limit."}}\n'
    return response(status, body)


def diagnostic(code, message):
    return {"code": code, "severity": "error", "message": message}


BUSY = error(503, diagnostic("MR_LIVE_BUSY", "Local editor connection limit reached. Retry shortly."))
INTERNAL = error(500, diagnostic("MR_LIVE_INTERNAL", "Cannot complete the local scene request."))


def timed_receive(sock, size, deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        deny(408, "MR_LIVE_TIMEOUT", "Local scene request exceeded its time budget.")
    sock.settimeout(remaining)
    try:
        return sock.recv(size)
    except TimeoutError:
        deny(408, "MR_LIVE_TIMEOUT", "Local scene request exceeded its time budget.")


def parse_head(sock, deadline):
    incoming = bytearray()
    while True:
        split = incoming.find(b"\r\n\r\n")
        if split >= 0:
            break
        if len(incoming) >= MAX_HEADER_BYTES:
            deny(431, "MR_LIVE_HEADERS", "Request headers exceed their byte limit.")
        piece = timed_receive(sock, min(4096, MAX_HEADER_BYTES - len(incoming)), deadline)
        if not piece:
            if not incoming:
                return None
            deny(400, "MR_LIVE_HTTP", "Incomplete request headers.")
        incoming.extend(piece)
    lines = incoming[:split].split(b"\r\n")
    parts = lines[0].split(b" ")
    if len(parts) != 3 or not METHOD.fullmatch(parts[0]) or parts[2] != b"HTTP/1.1":
        deny(400, "MR_LIVE_HTTP", "Expected one HTTP/1.1 request line.")
    method, path, _ = parts
    headers = {}
    if len(lines) > 49:
        deny(431, "MR_LIVE_HEADERS", "Too many request headers.")
    for line in lines[1:]:
        key, colon, value = line.partition(b":")
        key = bytes(key.lower())
        if (not colon or not HEADER_NAME.fullmatch(key) or key in headers
                or any(c != 9 and not 32 <= c <= 126 for c in value)):
            deny(400, "MR_LIVE_HEADERS", "Invalid or duplicate request header.")
        headers[key] = bytes(value.strip(b" \t"))
    return bytes(method), bytes(path), headers, bytes(incoming[split + 4:])


def read_body(sock, body, length, deadline):
    if len(body) > length:
        deny(400, "MR_LIVE_HTTP", "Unexpected bytes after the request body.")
    collected = bytearray(body)
    while len(collected) < length:
        piece = timed_receive(sock, min(16384, length - len(collected)), deadline)
        if not piece:
            deny(400, "MR_LIVE_HTTP", "Incomplete request body.")
        collected.extend(piece)
    return bytes(collected)


def content_length(headers):
    raw = headers.get(b"content-length")
    if raw is None:
        deny(411, "MR_LIVE_LENGTH", "A Content-Length is required.")
    if not raw or not raw.isdigit():
        deny(400, "MR_LIVE_LENGTH", "Invalid Content-Length.")
    if len(raw) > 6 or int(raw) > MAX_BODY_BYTES:
        deny(413, "MR_LIVE_SIZE", "Scene request exceeds 128 KiB.")
    if int(raw) == 0:
        deny(400, "MR_LIVE_LENGTH", "Expected a nonempty JSON body.")
    return int(raw)


def fault_status(code):
    if code == "MR_LIVE_AUTH":
        return 401
    if code in ("MR_CONFLICT", "MR_BUSY", "MR_REVERT_CONFLICT"):
        return 409
    if isinstance(code, str) and code.startswith("MR_POLICY_"):
        return 403
    return 400


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            reply = self.route()
        except Rejected as exc:
            reply = error(exc.status, exc.data)
        except Fault as exc:
            reply = error(fault_status(exc.data.get("code")), exc.data)
        except Exception:
            reply = INTERNAL
        if reply is not None:
            try:
                self.request.settimeout(WRITE_SECONDS)
                self.request.sendall(reply)
            except OSError:
                pass

    def route(self):
        deadline = time.monotonic() + READ_SECONDS
        parsed = parse_head(self.request, deadline)
        if parsed is None:
            return None
        method, path, headers, body = parsed
        if headers.get(b"host") != self.server.expected_host:
            deny(403, "MR_LIVE_HOST", "Only the exact local editor Host is accepted.")
        if any(k in headers for k in (b"transfer-encoding", b"expect", b"upgrade", b"proxy-authorization")):
            deny(400, "MR_LIVE_HTTP", "Unsupported request framing or connection options.")
        if method == b"GET" and path == b"/":
            if body or headers.get(b"content-length", b"0") != b"0":
                deny(400, "MR_LIVE_HTTP", "Editor GET does not accept a request body.")
            if b"authorization" in headers:
                deny(400, "MR_LIVE_HTTP", "Credentials are accepted only by the scene API.")
            return response(200, self.server.editor, editor=True)
        if path not in (b"/", API):
            deny(404, "MR_LIVE_PATH", "Local editor route not found.")
        if method != b"POST" or path != API:
            deny(405, "MR_LIVE_METHOD", "Method is not allowed for this route.")
        if headers.get(b"origin") != self.server.expected_origin:
            deny(403, "MR_LIVE_ORIGIN", "Only the exact same editor Origin can call the scene API.")
        if not MEDIA.fullmatch(headers.get(b"content-type", b"")):
            deny(415, "MR_LIVE_MEDIA", "The scene API expects UTF-8 application/json.")
        token = TOKEN.fullmatch(headers.get(b"authorization", b""))
        if token is None:
            deny(401, "MR_LIVE_AUTH", "A valid live collaboration lane credential is required.")
        length = content_length(headers)
        raw = read_body(self.request, body, length, deadline)
        # Parser diagnostics can contain a caller-controlled key or fragment.
        # Return the stable error without reflecting untrusted input bytes.
        try:
            parsed = decode(raw)
        except Fault as exc:
            deny(400, exc.data.get("code", "MR_LIVE_JSON"), "Invalid scene request JSON.")
        result = self.server.dispatch(token[1].decode("ascii"), parsed)
        if type(result) is not dict:
            return INTERNAL
        packed = encode(result)
        if len(packed) > MAX_RESULT_BYTES:
            deny(500, "MR_LIVE_RESPONSE", "Scene response exceeds its byte limit.")
        return response(200, packed)


class Server(socketserver.ThreadingMixIn, socketserver.TCPServer):
    address_family = socket.AF_INET
    request_queue_size = MAX_CONNECTIONS * 2
    daemon_threads = True
    block_on_close = False

    def __init__(self, port, editor, dispatch):
        self.editor = editor
        self.dispatch = dispatch
        self.slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
        super().__init__((IP, port), Handler)
        self.expected_host = f"{IP}:{self.server_address[1]}".encode("ascii")
        self.expected_origin = b"http://" + self.expected_host

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            try:
                request.setblocking(False)
                request.send(BUSY)
            except OSError:
                pass
            finally:
                self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def handle_error(self, request, client_address):
        # Never send access logs or tracebacks with untrusted URL or auth data.
        pass


def serve(port, editor_bytes, handle):
    """Block on 127.0.0.1; emit one JSON readiness URL, then no request logs."""
    if type(port) is not int or not 0 <= port <= 65535:
        raise Fault("MR_LIVE_PORT", "Use a local HTTP port between 0 and 65535.")
    if type(editor_bytes) is not bytes or not 0 < len(editor_bytes) <= MAX_EDITOR_BYTES or not callable(handle):
        raise Fault("MR_LIVE_EDITOR", "Expected a bounded trusted editor and scene handler.")
    try:
        server = Server(port, editor_bytes, handle)
    except OSError:
        raise Fault("MR_LIVE_LISTEN", "Cannot bind the local editor HTTP listener.") from None
    with server:
        print(json.dumps({"url": server.expected_origin.decode("ascii") + "/"}, separators=(",", ":")), flush=True)
        try:
            server.serve_forever(poll_interval=0.25)
        except KeyboardInterrupt:
            pass
