"""Validate caller-reported display observations, never execution or authority."""
import re

from mossrail_document import Fault


KINDS = ("files", "entities", "components", "imports", "tests", "errors", "proposals", "applied",
         "diffs", "approvals", "snapshots", "conflicts", "logs")
STATUSES = ("observed", "pass", "fail", "pending", "applied", "rejected")
FIELDS = {"kind", "operation", "subject", "status", "detail"}
OPERATION = re.compile(r"[A-Za-z][A-Za-z0-9_.:-]{0,63}\Z")
# Explicit secret markers are refused, not echoed or heuristically rewritten.
# This is a backstop, not a guarantee that free text contains no secrets.
SECRET = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\b(?:Bearer|Basic)\s+[A-Za-z0-9_./+~-]{8,}"
    r"|\b(?:pass(?:word|wd|phrase)?|(?:api|private|signing)[_-]?key|secret"
    r"|(?:access|refresh|auth)[_-]?token|token|credential|authorization)\b[\"']?\s*[:=]",
    re.IGNORECASE,
)
SUBJECT_BYTES = 256
DETAIL_BYTES = 512


def need(condition, message):
    if not condition:
        raise Fault("MR_MONITOR_SCHEMA", message)


def text(value, limit, *, empty=False):
    return (type(value) is str and len(value) <= limit
            and (value == "" and empty or value.isprintable() and bool(value.strip()))
            and len(value.encode("utf-8")) <= limit)


def validate(event):
    """Return one detached display-only record.

    This is deliberately not a log sink. Callers should provide pre-redacted
    summaries, never raw tool output, arguments, keys, or session tokens.
    The kind/status describe what somebody reported, not what is verified.
    """
    need(type(event) is dict and event.keys() == FIELDS, "Expected exact observation fields.")
    kind, operation, subject, status, detail = (event[key] for key in
                                                ("kind", "operation", "subject", "status", "detail"))
    need(kind in KINDS and status in STATUSES, "Unsupported observation kind or status.")
    need(type(operation) is str and OPERATION.fullmatch(operation) is not None,
         "Expected a symbolic observation operation.")
    need(text(subject, SUBJECT_BYTES) and text(detail, DETAIL_BYTES, empty=True),
         "Expected bounded single-line observation text.")
    need(not SECRET.search(subject) and not SECRET.search(detail),
         "Observation text must not contain credential material.")
    return {"kind": kind, "operation": operation, "subject": subject, "status": status, "detail": detail}
