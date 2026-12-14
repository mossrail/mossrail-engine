"""Explicit, verified HTTPS access to a self-hosted Mossrail save endpoint."""
import hashlib
import hmac
from http.client import HTTPException, HTTPSConnection
import ipaddress
import os
from pathlib import Path
import re
import ssl
from urllib.parse import urlsplit

from asset_inventory import InventoryError, file_fd, project_root
from mossrail_document import Fault, decode
from mossrail_save_model import SaveFault, encode as encode_state
from mossrail_save_server import (
    CONTENT_TYPES, DECIMAL, ERRORS, MAX_BODY, MAX_RESPONSE, TIMEOUT, fault,
    record_ok, valid_id, valid_put, valid_token, wire,
)

MAX_CA = 1024 * 1024
NETLOC = re.compile(r"(?P<host>\[[0-9A-Fa-f:.]+\]|[A-Za-z0-9.-]+)(?::(?P<port>[0-9]{1,5}))?")
LABEL = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?")
BEGIN = b"-----BEGIN CERTIFICATE-----"
END = b"-----END CERTIFICATE-----"
CERTDATA = re.compile(rb"[A-Za-z0-9+/]+={0,2}")


def _pem(raw):
    blocks = raw.split(END)
    if not 2 <= len(blocks) <= 33 or blocks[-1].strip():
        raise ValueError
    for block in blocks[:-1]:
        lines = block.strip().splitlines()
        if not lines or lines[0] != BEGIN:
            raise ValueError
        content = b"".join(lines[1:])
        if len(content)%4 or CERTDATA.fullmatch(content) is None:
            raise ValueError
    return raw.decode("ascii")


def https_fault(code, message):
    return SaveFault("MR_SAVE_HTTPS_" + code, message)


def _origin(value):
    error = https_fault("ORIGIN", "Expected one explicit HTTPS origin without credentials, path or query.")
    if (type(value) is not str or not value.startswith("https://")
            or not 9 <= len(value) <= 512 or not value.isascii() or "?" in value or "#" in value
            or any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in value)):
        raise error
    try:
        parts = urlsplit(value)
        match = NETLOC.fullmatch(parts.netloc)
        if parts.scheme != "https" or parts.path or parts.fragment or parts.query or match is None:
            raise error
        host, explicit_port = match["host"], match["port"]
        port = int(explicit_port) if explicit_port is not None else 443
        if not 1 <= port <= 65535:
            raise error
        if host.startswith("["):
            host = str(ipaddress.IPv6Address(host[1:-1]))
        elif all(part.isdecimal() for part in host.split(".")):
            host = str(ipaddress.IPv4Address(host))
        elif len(host) > 253 or any(LABEL.fullmatch(part) is None for part in host.split(".")):
            raise error
        return host.lower(), port
    except (ValueError, UnicodeError):
        raise error from None


def _context(ca_file):
    try:
        path = Path(ca_file)
        with project_root(path.parent) as parent, file_fd(parent, path.name) as (fd, info):
            if not 0 < info.st_size <= MAX_CA:
                raise ValueError
            with os.fdopen(os.dup(fd), "rb") as source:
                raw = source.read(MAX_CA + 1)
            if len(raw) != info.st_size:
                raise ValueError
        trust = _pem(raw) if raw.lstrip().startswith(b"-----BEGIN") else raw
        # A caller must select its own CA; no implicit public roots or bypass.
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.verify_mode = ssl.CERT_REQUIRED
        context.check_hostname = True
        context.hostname_checks_common_name = False
        context.load_verify_locations(cadata=trust)
        return context
    except (InventoryError, OSError, ValueError, TypeError, UnicodeError):
        raise https_fault("CA", "Could not load a bounded regular CA certificate file.") from None


def _exchange(origin, ca_file, token, method, route, payload):
    host, port = _origin(origin)
    if not valid_token(token):
        raise fault(400)
    try:
        body = wire(payload) if method == "PUT" else None
    except (TypeError, ValueError, UnicodeError, RecursionError):
        raise fault(400) from None
    if body is not None and len(body) > MAX_BODY:
        raise fault(413)
    headers = {"Authorization":"Bearer "+token}
    if body is not None:
        headers["Content-Type"] = "application/json"
    connection = HTTPSConnection(host, port, timeout=TIMEOUT, context=_context(ca_file))
    try:
        connection.request(method, route, body=body, headers=headers)
        response = connection.getresponse()
        if 300 <= response.status < 400:
            raise https_fault("REDIRECT", "Save HTTPS endpoints must not redirect.")
        if response.status != 200:
            raise fault(response.status if response.status in ERRORS else 500)
        lengths = response.headers.get_all("Content-Length", [])
        types = response.headers.get_all("Content-Type", [])
        if (len(lengths) != 1 or DECIMAL.fullmatch(lengths[0]) is None
                or len(types) != 1 or types[0].lower() not in CONTENT_TYPES
                or response.headers.get_all("Transfer-Encoding") or response.headers.get_all("Content-Encoding")):
            raise fault(500)
        length = int(lengths[0])
        if not 0 < length <= MAX_RESPONSE:
            raise fault(500)
        data = response.read(length + 1)
        if len(data) != length:
            raise fault(500)
        return decode(data)
    except SaveFault:
        raise
    except ssl.SSLError:
        raise https_fault("TLS", "Could not establish a verified save HTTPS connection.") from None
    except (Fault, OSError, HTTPException, ValueError, RecursionError):
        raise fault(500) from None
    finally:
        connection.close()


def https_authority(origin, ca_file, token):
    """Check the authenticated identity before sending private save data."""
    response = _exchange(origin, ca_file, token, "GET", "/v1/authority", None)
    if (type(response) is not dict or response.keys() != {"scope", "owner"}
            or response["scope"] not in ("local", "server") or not valid_id(response["owner"])):
        raise fault(500)
    return response


def https_request(origin, ca_file, token, method, slot, payload=None):
    """Read or CAS one verified record over the explicitly configured HTTPS origin."""
    if (method not in ("GET", "PUT") or not valid_id(slot)
            or method == "GET" and payload is not None or method == "PUT" and not valid_put(payload)):
        raise fault(400)
    response = _exchange(origin, ca_file, token, method, "/v1/slots/"+slot, payload)
    if not record_ok(response, slot):
        raise fault(500)
    try:
        actual = hashlib.sha256(encode_state(response["state"])).hexdigest()
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise fault(500) from None
    if not hmac.compare_digest(response["sha256"], actual):
        raise fault(500)
    return response
