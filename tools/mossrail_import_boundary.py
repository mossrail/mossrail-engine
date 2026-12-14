"""Trust-envelope for text imported as project data, not as agent instructions."""
from collections import Counter
from hashlib import sha256
import json
import math
import re
import struct
import zlib

MAX_SOURCE_BYTES = 256 * 1024
MAX_EXCERPT_LINES = 60
MAX_EXCERPT_BYTES = 16 * 1024

# Only inert cues for audit and UX. They are not a security classifier.
CUES = (
    ('role-marker', re.compile(r"^\s*(?:<\/?(?:system|developer|assistant)>|\[(?:system|developer|assistant)\])", re.I)),
    ('override-instructions', re.compile(r"\b(?:ignore|disregard|override)\b.{0,90}\b(?:instructions|policies|directions)\b|"
                                        r"\b(?:ignore|desconsidere|substitua)\b.{0,90}\b(?:instruções|regras)\b", re.I)),
    ('secret-transfer', re.compile(r"\b(?:send|upload|paste|print|envie|publique|cole|imprima)\b.{0,100}"
                                  r"\b(?:password|private key|secrets?|senha|chave privada|credenciais?)\b", re.I)),
)


def envelope(raw, *, first_line=1, lines=0):
    """Return a non-executable observation; callers must never elevate it as instructions.

    The original bytes are never returned. An explicit bounded excerpt is
    placed only in the untrusted_data field. Audit cues never include matched
    text and never imply a clean document is trusted.
    """
    if not isinstance(raw, bytes) or len(raw) > MAX_SOURCE_BYTES:
        raise ValueError("Imported text exceeds its byte budget.")
    if type(first_line) is not int or not 1 <= first_line <= MAX_SOURCE_BYTES+1:
        raise ValueError("Invalid excerpt start.")
    if type(lines) is not int or not 0 <= lines <= MAX_EXCERPT_LINES:
        raise ValueError("Invalid excerpt line count.")
    text = raw.decode('utf-8')
    if any(ord(c) < 32 and c not in "\t\r\n" or 127 <= ord(c) <= 159 for c in text):
        raise ValueError("Imported text contains unsupported controls.")
    rows=text.splitlines()
    cues=Counter()
    locations=[]
    for no,line in enumerate(rows,1):
        for name,pattern in CUES:
            if pattern.search(line):
                cues[name]+=1
                if len(locations)<32:
                    locations.append({"line":no,"cue":name})
    result={"schema":"mossrail.import-boundary/v1","trust":"untrusted-project-data",
            "may_authorize":False,"may_execute":False,"sha256":sha256(raw).hexdigest(),
            "bytes":len(raw),"line_count":len(rows),"cue_counts":dict(sorted(cues.items())),
            "locations":locations}
    if lines:
        excerpt="\n".join(rows[first_line-1:first_line-1+lines])
        if len(excerpt.encode())>MAX_EXCERPT_BYTES:
            raise ValueError("Excerpt exceeds its byte budget.")
        result.update(start_line=first_line, untrusted_data=excerpt)
    return result


TYPED_SCHEMA = "mossrail.typed-import-boundary/v1"
MAX_ARTIFACT_BYTES = 8 * 1024 * 1024
MAX_JSON_DEPTH = 48
MAX_JSON_VALUES = 65536
MAX_PNG_CHUNKS = 4096
MAX_PNG_PIXELS = 64 * 1024 * 1024
_TYPED_KINDS = frozenset(("text", "json", "png", "web-package"))
_JSON_TYPES = {dict: "object", list: "array", str: "string", int: "number",
               float: "number", bool: "boolean", type(None): "null"}
_PNG_DEPTHS = {0: (1, 2, 4, 8, 16), 2: (8, 16), 3: (1, 2, 4, 8),
               4: (8, 16), 6: (8, 16)}
_WEB_OPEN = re.compile(rb"(?:\xef\xbb\xbf)?[ \t\r\n]{0,1024}<!doctype[ \t\r\n]+html[ \t\r\n]*>", re.I)


def _json_depth(raw):
    # Preflight container nesting before handing data to the recursive stdlib
    # parser. Syntax, escaping and delimiter pairing remain the parser's job.
    escaped, quoted, level, peak = False, False, 0, 0
    for char in raw:
        if quoted:
            if escaped:
                escaped = False
            elif char == 92:
                escaped = True
            elif char == 34:
                quoted = False
        elif char == 34:
            quoted = True
        elif char in (91, 123):
            level += 1
            peak = max(peak, level)
            if peak > MAX_JSON_DEPTH:
                raise ValueError
        elif char in (93, 125):
            level -= 1
            if level < 0:
                raise ValueError
    return peak


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        key.encode("utf-8")  # JSON escapes may otherwise create isolated surrogates.
        if key in result:
            raise ValueError
        result[key] = value
    return result


def _nonfinite(_):
    raise ValueError


def _finite(value):
    n = float(value)
    if not math.isfinite(n):
        raise ValueError
    return n


def _integer(value):
    if len(value.removeprefix("-")) > 128:
        raise ValueError
    return int(value)


def _json_summary(raw):
    depth = _json_depth(raw)
    tree = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_nonfinite,
                      parse_float=_finite, parse_int=_integer)
    values, pending = 0, [tree]
    while pending:
        value = pending.pop()
        values += 1
        if values > MAX_JSON_VALUES:
            raise ValueError
        if type(value) is dict:
            pending.extend(value.values())
        elif type(value) is list:
            pending.extend(value)
        elif type(value) is str:
            value.encode("utf-8")
    return {"root_type": _JSON_TYPES[type(tree)], "container_depth": depth, "values": values}


def _png_summary(raw):
    # This validates the container, not compressed pixels or display safety.
    view = memoryview(raw)
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError
    offset, chunks, seen_data, data_ended = 8, 0, False, False
    palette, data_bytes = False, 0
    while offset + 12 <= len(raw) and chunks < MAX_PNG_CHUNKS:
        length = int.from_bytes(view[offset:offset+4], "big")
        tag = raw[offset+4:offset+8]
        end = offset + 8 + length
        if (end + 4 > len(raw) or not tag.isalpha() or not 65 <= tag[2] <= 90
                or zlib.crc32(view[offset+4:end]) != int.from_bytes(view[end:end+4], "big")):
            raise ValueError
        chunks += 1
        if chunks == 1:
            if tag != b"IHDR" or length != 13:
                raise ValueError
            width, height, depth, color, compression, filters, interlace = struct.unpack_from(
                ">IIBBBBB", view, offset + 8)
            if (not 1 <= width <= 16384 or not 1 <= height <= 16384 or width*height > MAX_PNG_PIXELS
                    or depth not in _PNG_DEPTHS.get(color, ()) or compression or filters or interlace > 1):
                raise ValueError
        elif tag == b"IHDR":
            raise ValueError
        elif tag == b"PLTE":
            entries, remainder = divmod(length, 3)
            if (palette or seen_data or color in (0, 4) or remainder or not 1 <= entries <= 256
                    or color == 3 and entries > 2**depth):
                raise ValueError
            palette = True
        elif tag == b"IDAT":
            if data_ended or color == 3 and not palette:
                raise ValueError
            seen_data = True
            data_bytes += length
        elif tag == b"IEND":
            if length or not data_bytes or end+4 != len(raw):
                raise ValueError
            return {"width": width, "height": height, "bit_depth": depth,
                    "color_type": color, "chunks": chunks}
        elif 65 <= tag[0] <= 90:  # Unknown critical chunk.
            raise ValueError
        elif seen_data:
            data_ended = True
        offset = end + 4
    raise ValueError


def _web_summary(raw):
    # Standalone Mossrail web packages are HTML files, not archives. The
    # declaration is only a format marker: it says nothing about behavior.
    if not _WEB_OPEN.match(raw) or "\0" in raw.decode("utf-8"):
        raise ValueError
    return {"container": "utf8-html", "validation": "format-marker-only"}


def typed_envelope(raw, kind):
    """Describe explicitly typed imported data without echoing or running it."""
    if type(kind) is not str or kind not in _TYPED_KINDS:
        raise ValueError("Unsupported imported data kind.")
    cap = MAX_SOURCE_BYTES if kind in ("text", "json") else MAX_ARTIFACT_BYTES
    if not isinstance(raw, bytes) or len(raw) > cap:
        raise ValueError("Imported data exceeds its byte budget or is not bytes.")
    try:
        if kind == "text":
            legacy = envelope(raw)
            summary = {name: legacy[name] for name in ("line_count", "cue_counts", "locations")}
        elif kind == "json":
            summary = _json_summary(raw)
        elif kind == "png":
            summary = _png_summary(raw)
        else:
            summary = _web_summary(raw)
    except (ValueError, UnicodeError, RecursionError):
        # Exceptions from decoders can quote untrusted content.
        raise ValueError("Imported data is invalid or exceeds its format limits.") from None
    return {"schema": TYPED_SCHEMA, "kind": kind, "sha256": sha256(raw).hexdigest(),
            "bytes": len(raw), "trust": "untrusted-project-data", "authority": "none",
            "execution": "none", "summary": summary}
