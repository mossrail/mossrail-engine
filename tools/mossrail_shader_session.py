"""In-memory compare-and-swap publication of validated shader recipe reports."""
import hashlib
import json
import math
import re
from threading import Lock

from mossrail_document import Fault


REV = re.compile(r"[0-9a-f]{64}\Z")
MAX_BYTES = 4 * 1024 * 1024
MAX_NODES = 50_000
MAX_DEPTH = 32


def canonical(data):
    """Serialize exact bounded JSON values to a stable recipe identity."""
    if type(data) is not dict:
        raise Fault("MR_SHADER_SESSION", "Expected a bounded shader recipe or report object.")
    visits = budget = 0
    pending = [(data, 0)]
    while pending:
        value, depth = pending.pop()
        visits += 1
        kind = type(value)
        if visits > MAX_NODES or depth > MAX_DEPTH:
            raise Fault("MR_SHADER_SESSION", "Shader data exceeds its structure budget.")
        if kind is dict:
            if len(value) > MAX_NODES - visits - len(pending) or any(type(field) is not str for field in value):
                raise Fault("MR_SHADER_SESSION", "Expected bounded shader object fields.")
            budget += sum(len(field) for field in value)
            pending.extend((item, depth + 1) for item in value.values())
        elif kind is list:
            if len(value) > MAX_NODES - visits - len(pending):
                raise Fault("MR_SHADER_SESSION", "Shader data exceeds its structure budget.")
            pending.extend((item, depth + 1) for item in value)
        elif kind is str:
            budget += len(value)
        elif not (value is None or kind is bool or kind is int and -(2**63) <= value <= 2**64 - 1
                  or kind is float and math.isfinite(value)):
            raise Fault("MR_SHADER_SESSION", "Shader data must use exact finite JSON values.")
        if budget > MAX_BYTES:
            raise Fault("MR_SHADER_SESSION", "Shader data exceeds its byte budget.")
    try:
        raw = json.dumps(data, sort_keys=True, ensure_ascii=True, allow_nan=False,
                         separators=(",", ":")).encode("ascii")
    except (TypeError, ValueError, OverflowError, RecursionError) as exc:
        raise Fault("MR_SHADER_SESSION", "Cannot canonicalize the shader recipe or report.") from exc
    if len(raw) > MAX_BYTES:
        raise Fault("MR_SHADER_SESSION", "Shader data exceeds its byte budget.")
    return raw


class Session:
    """One active build at a time; matching content uses the same revision.

    The builder is controlled by the local caller, validates the entire
    candidate, and throws Fault if any target variant is unacceptable.
    Recipe identities are content hashes, not ever-increasing versions:
    an A→B→A history cannot be distinguished from A by revision alone.
    """

    def __init__(self, build):
        if not callable(build):
            raise Fault("MR_SHADER_SESSION", "Expected a local shader validation callback.")
        self._build = build
        self._lock = Lock()
        self._revision = None
        self._active = None  # canonical serialized report; never share caller-owned objects

    def _snapshot(self, accepted, diagnostic=None):
        return {
            "accepted": accepted, "revision": self._revision,
            "active": None if self._active is None else json.loads(self._active),
            "diagnostic": diagnostic,
        }

    def apply(self, recipe, expected_revision):
        """CAS the active result, keeping the prior validated build on rejection."""
        with self._lock:
            if not (expected_revision is None or type(expected_revision) is str
                    and REV.fullmatch(expected_revision) is not None) or expected_revision != self._revision:
                return self._snapshot(False, Fault("MR_SHADER_REVISION",
                    "Expected shader revision does not match the active build.").data)
            try:
                source = canonical(recipe)
                revision = hashlib.sha256(source).hexdigest()
                if revision == self._revision and self._active is not None:
                    return self._snapshot(True)
                candidate = json.loads(source)
                result = self._build(candidate)
                if canonical(candidate) != source:
                    raise Fault("MR_SHADER_BUILD", "Shader validator changed the candidate recipe.")
                observed = canonical(result)
            except Fault as exc:
                try:
                    diagnostic = json.loads(canonical(exc.data))
                except Fault:
                    diagnostic = Fault("MR_SHADER_BUILD", "Shader validation did not complete.").data
                return self._snapshot(False, diagnostic)
            except (ValueError, TypeError, OSError, RuntimeError, RecursionError):
                return self._snapshot(False, Fault("MR_SHADER_BUILD",
                    "Shader validation did not complete.").data)
            self._revision, self._active = revision, observed
            return self._snapshot(True)
