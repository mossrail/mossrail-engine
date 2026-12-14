"""Optional bounded local HTTP transport for independently scoped save slots."""
import hashlib
import hmac
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import re

from mossrail_document import Fault, decode
from mossrail_save_model import MAX_BYTES as MAX_STATE_BYTES, SaveFault, encode as encode_state

HOST = "127.0.0.1"
MAX_BODY = MAX_STATE_BYTES + 4096
MAX_RESPONSE = MAX_STATE_BYTES + 4096
MAX_BINDINGS = 64
MAX_REVISION = (1 << 63) - 2
TIMEOUT = 4
ID_PATTERN = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}"
IDENT = re.compile(ID_PATTERN)
TOKEN = re.compile(r"[A-Za-z0-9_-]{32,128}")
HASH = re.compile(r"[a-f0-9]{64}")
RECORD = {"scope", "owner", "slot", "rev", "sha256", "state"}
ROUTE = re.compile(r"/v1/slots/(" + ID_PATTERN + ")")
DECIMAL = re.compile(r"[0-9]{1,8}")
CONTENT_TYPES = ("application/json", "application/json; charset=utf-8")
ERRORS = {
    400: ("MR_SAVE_SCHEMA", "Invalid save transport request."),
    401: ("MR_SAVE_AUTH", "Save transport authentication required."),
    404: ("MR_SAVE_NOT_FOUND", "Save slot is not available."),
    405: ("MR_SAVE_METHOD", "Unsupported save transport method."),
    409: ("MR_SAVE_CONFLICT", "Save revision did not match."),
    413: ("MR_SAVE_LIMIT", "Save transport limit exceeded."),
    500: ("MR_SAVE_STORAGE", "Save transport operation failed."),
}
STORE_STATUS = {"MR_SAVE_NOT_FOUND": 404, "MR_SAVE_CONFLICT": 409, "MR_SAVE_LIMIT": 413,
                "MR_SAVE_SCHEMA": 400}


def valid_id(value):
    return type(value) is str and IDENT.fullmatch(value) is not None


def valid_token(value):
    return type(value) is str and TOKEN.fullmatch(value) is not None


def token_digest(value):
    return hashlib.sha256(value.encode("ascii")).digest()


def fault(status):
    return SaveFault(*ERRORS[status])


def wire(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def valid_put(value):
    return (type(value) is dict and value.keys() == {"expected", "state"}
            and type(value["expected"]) is int and 0 <= value["expected"] <= MAX_REVISION
            and type(value["state"]) is dict)


def record_ok(value, slot, binding=None):
    return (type(value) is dict and value.keys() in (RECORD, RECORD | {"recovered"})
            and value["scope"] in ("local", "server") and valid_id(value["owner"])
            and value["slot"] == slot and (binding is None or (value["scope"],value["owner"]) == binding)
            and type(value["rev"]) is int and 1 <= value["rev"] <= MAX_REVISION
            and type(value["sha256"]) is str and HASH.fullmatch(value["sha256"]) is not None
            and type(value["state"]) is dict and type(value.get("recovered",False)) is bool)


def error_code(exc):
    if isinstance(getattr(exc, "data", None), dict):
        return exc.data.get("code")
    return getattr(exc, "code", None)


class _LoopbackServer(HTTPServer):
    request_queue_size = 8

    def handle_error(self, request, client_address):
        # Do not write a traceback or any handler inputs into process logs.
        pass


def make_server(store, bindings, port=0):
    """Create, but do not start, a loopback-only server.

    Each operator-supplied bearer token maps to exactly one namespace and
    owner. Only hashes of validated tokens are retained by the handler.
    """
    if (type(bindings) is not dict or not 1 <= len(bindings) <= MAX_BINDINGS
            or type(port) is not int or not 0 <= port <= 65535):
        raise fault(400)
    principals = []
    for token, value in bindings.items():
        if (not valid_token(token) or type(value) is not tuple or len(value) != 2
                or value[0] not in ("local", "server") or not valid_id(value[1])):
            raise fault(400)
        principals.append((token_digest(token), value))
    entries = tuple(principals)

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"

        def setup(self):
            self.request.settimeout(TIMEOUT)
            super().setup()

        def log_message(self, *args):
            pass

        def log_error(self, *args):
            pass

        def response(self, status, body):
            self.close_connection = True
            self.send_response_only(status)
            self.send_header("Connection", "close")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if getattr(self, "command", None) != "HEAD":
                self.wfile.write(body)

        def reject(self, status):
            code, message = ERRORS[status]
            self.response(status, wire({"error":{"code":code, "message":message}}))

        def send_error(self, code, message=None, explain=None):
            # BaseHTTPRequestHandler would otherwise echo the request line,
            # method or parser exception in some HTTP errors.
            self.reject(405 if code == 501 else 400)

        def principal(self):
            values = self.headers.get_all("Authorization", [])
            if len(values) != 1 or not values[0].startswith("Bearer "):
                return None
            token = values[0][7:]
            if not valid_token(token):
                return None
            incoming = token_digest(token)
            matched = None
            for expected, binding in entries:
                if hmac.compare_digest(expected, incoming):
                    matched = binding
            return matched

        def transfer(self, method):
            binding = self.principal()
            if binding is None:
                return self.reject(401)
            if self.headers.get_all("Transfer-Encoding") or self.headers.get_all("Expect"):
                return self.reject(400)
            scope, owner = binding
            lengths = self.headers.get_all("Content-Length", [])
            if method == "GET" and self.path == "/v1/authority":
                if lengths not in ([], ["0"]):
                    return self.reject(400)
                return self.response(200, wire({"scope":scope, "owner":owner}))
            match = ROUTE.fullmatch(self.path)
            if match is None:
                return self.reject(404)
            slot = match[1]
            if method == "GET":
                if lengths not in ([], ["0"]):
                    return self.reject(400)
                try:
                    record = store.load(scope, owner, slot)
                except SaveFault as exc:
                    return self.reject(STORE_STATUS.get(error_code(exc), 500))
                except Exception:
                    return self.reject(500)
                if record is None:
                    return self.reject(404)
            else:
                types = self.headers.get_all("Content-Type", [])
                if (len(lengths) != 1 or DECIMAL.fullmatch(lengths[0]) is None
                        or len(types) != 1 or types[0].lower() not in CONTENT_TYPES):
                    return self.reject(400)
                length = int(lengths[0])
                if length > MAX_BODY:
                    return self.reject(413)
                if length == 0:
                    return self.reject(400)
                try:
                    body = self.rfile.read(length)
                    if len(body) != length:
                        return self.reject(400)
                    payload = decode(body)
                except (Fault, OSError, ValueError, RecursionError):
                    return self.reject(400)
                if not valid_put(payload):
                    return self.reject(400)
                try:
                    record = store.commit(scope, owner, slot, payload["state"], expected=payload["expected"])
                except SaveFault as exc:
                    return self.reject(STORE_STATUS.get(error_code(exc), 500))
                except Exception:
                    return self.reject(500)
            if not record_ok(record, slot, binding):
                return self.reject(500)
            try:
                body = wire(record)
            except (TypeError, ValueError, UnicodeError, RecursionError):
                return self.reject(500)
            if len(body) > MAX_RESPONSE:
                return self.reject(500)
            self.response(200, body)

        def do_GET(self):
            self.transfer("GET")

        def do_PUT(self):
            self.transfer("PUT")

    try:
        return _LoopbackServer((HOST, port), Handler)
    except OSError:
        raise fault(500) from None


def client_request(port, token, method, slot, payload=None):
    """Send one bounded JSON request to the same computer, without redirects."""
    if (type(port) is not int or not 1 <= port <= 65535 or not valid_token(token)
            or method not in ("GET", "PUT") or not valid_id(slot)
            or (method == "GET" and payload is not None)
            or (method == "PUT" and not valid_put(payload))):
        raise fault(400)
    value = _client(port, token, method, "/v1/slots/"+slot, payload)
    if not record_ok(value, slot):
        raise fault(500)
    try:
        digest = hashlib.sha256(encode_state(value["state"])).hexdigest()
    except (SaveFault, TypeError, ValueError, UnicodeError, RecursionError):
        raise fault(500) from None
    if not hmac.compare_digest(value["sha256"], digest):
        raise fault(500)
    return value


def client_authority(port, token):
    """Return the authenticated principal, without transferring save data."""
    if type(port) is not int or not 1 <= port <= 65535 or not valid_token(token):
        raise fault(400)
    value = _client(port, token, "GET", "/v1/authority", None)
    if (type(value) is not dict or value.keys() != {"scope", "owner"}
            or value["scope"] not in ("local", "server") or not valid_id(value["owner"])):
        raise fault(500)
    return value


def _client(port, token, method, route, payload):
    try:
        body = wire(payload) if method == "PUT" else None
    except (TypeError, ValueError, UnicodeError, RecursionError):
        raise fault(400) from None
    if body is not None and len(body) > MAX_BODY:
        raise fault(413)
    headers = {"Authorization":"Bearer "+token}
    if body is not None:
        headers["Content-Type"] = "application/json"
    connection = HTTPConnection(HOST, port, timeout=TIMEOUT)
    try:
        connection.request(method, route, body=body, headers=headers)
        response = connection.getresponse()
        if response.status != 200:
            raise fault(response.status if response.status in ERRORS else 500)
        lengths = response.headers.get_all("Content-Length", [])
        types = response.headers.get_all("Content-Type", [])
        if (len(lengths) != 1 or DECIMAL.fullmatch(lengths[0]) is None
                or len(types) != 1 or types[0].lower() not in CONTENT_TYPES
                or response.headers.get_all("Transfer-Encoding")):
            raise fault(500)
        count = int(lengths[0])
        if not 0 < count <= MAX_RESPONSE:
            raise fault(500)
        raw = response.read(count + 1)
        if len(raw) != count:
            raise fault(500)
        return decode(raw)
    except SaveFault:
        raise
    except (Fault, HTTPException, OSError, ValueError, RecursionError):
        raise fault(500) from None
    finally:
        connection.close()
