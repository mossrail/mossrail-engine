"""Trusted local host's opaque token-to-actor mapping for collaboration."""
from dataclasses import dataclass, field
import hashlib
import hmac
from pathlib import Path

from mossrail_access_policy import HEX64, identifier
from mossrail_document import Fault, decode
from mossrail_managed_session import _read_owned


SCHEMA = "mossrail.live-lanes/v1"
MAX_LANES = 16
MAX_CONFIG_BYTES = 16_384


def _settings_fault():
    return Fault("MR_LIVE_LANES", "Expected a private, valid live collaboration lane configuration outside the project.")


def _auth_fault():
    return Fault("MR_LIVE_AUTH", "A valid live collaboration lane credential is required.")


@dataclass(frozen=True)
class LiveLanes:
    """Only retain actor names and digests, never submitted bearer tokens."""

    _lanes: tuple[tuple[str, bytes], ...] = field(repr=False)

    def actor_for(self, token):
        if type(token) is not str or not identifier(token, HEX64):
            raise _auth_fault()
        candidate = hashlib.sha256(token.encode("ascii")).digest()
        match = None
        # Always compare all configured digests, including after a match.
        for actor, expected in self._lanes:
            if hmac.compare_digest(candidate, expected):
                match = actor
        if match is None:
            raise _auth_fault()
        return match


def load_lanes(path, workspace):
    """Load a host-selected managed lane mapping, or raise a sanitized Fault."""
    try:
        root = Path(workspace).resolve(strict=True)
        if not root.is_dir():
            raise _settings_fault()
        document = decode(_read_owned(path, root, MAX_CONFIG_BYTES, private=True))
    except (Fault, OSError, TypeError, ValueError, RuntimeError):
        # Do not echo untrusted strings from JSON faults or filesystem errors.
        raise _settings_fault() from None
    if (type(document) is not dict or document.keys() != {"schema", "lanes"}
            or document["schema"] != SCHEMA or type(document["lanes"]) is not list
            or not 1 <= len(document["lanes"]) <= MAX_LANES):
        raise _settings_fault()
    actors, digests, lanes = set(), set(), []
    for lane in document["lanes"]:
        if type(lane) is not dict or lane.keys() != {"actor", "token_sha256"}:
            raise _settings_fault()
        actor, encoded = lane["actor"], lane["token_sha256"]
        if type(actor) is not str or not identifier(actor) or type(encoded) is not str or not identifier(encoded, HEX64):
            raise _settings_fault()
        digest = bytes.fromhex(encoded)
        if actor in actors or digest in digests:
            raise _settings_fault()
        actors.add(actor)
        digests.add(digest)
        lanes.append((actor, digest))
    return LiveLanes(tuple(lanes))
