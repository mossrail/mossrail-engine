"""Defensive argument authorization for Mossrail's local project agent.

No network, execution, route dispatch or approval issuer is implemented here.
The trusted launcher supplies account/project labels and approval verification state.
"""
from dataclasses import dataclass
import hashlib
import hmac
import json
import re
import secrets
import time

from mossrail_document import Fault, address

SCHEMA = "mossrail.access-policy/v1"
RECEIPT_SCHEMA = "mossrail.access-approval/v1"
MAX_POLICY_RULES = 128
MAX_SCOPE = 32
MAX_PARAMS_BYTES = 512 * 1024
APPROVAL_SECONDS = 300
METHODS = frozenset({
    "mossrail.capabilities", "npc.plan", "npc.apply_action",
    "scene.inspect", "scene.query", "scene.validate", "scene.apply",
    "scene.ecs_plan", "scene.physics_preview", "scene.diff", "scene.watch",
    "scene.audit", "scene.history", "scene.revert",
})
WRITES = frozenset({"scene.apply", "scene.revert"})
OP_FIELDS = {
    "add": ({"op", "id", "parent", "local"}, {"op", "id"}),
    "set_local": ({"op", "id", "local"}, {"op", "id", "local"}),
    "set_collider2d": ({"op", "id", "collider"}, {"op", "id", "collider"}),
    "reparent": ({"op", "id", "parent"}, {"op", "id", "parent"}),
    "rename": ({"op", "id", "new_id"}, {"op", "id", "new_id"}),
    "remove": ({"op", "id", "cascade"}, {"op", "id"}),
}
OPERATIONS = frozenset((*OP_FIELDS, "revert"))
DESTRUCTIVE = frozenset({"remove", "rename", "reparent", "revert"})
KEY_PREFIX = b"mossrail-access-approval/v1\0"
SUBJECT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.@-]{0,95}\Z")
HEX32 = re.compile(r"[0-9a-f]{32}\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
HEX_TRANSACTION = re.compile(r"[0-9]{20}-[0-9a-f]{16}\Z")
CAPABILITY_PATHS = {"scene.ecs_plan": ("path", "snapshot")}


class AccessPolicyError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require(condition, code, message):
    if not condition:
        raise AccessPolicyError(code, message)


def shape(value, required, allowed=None):
    return type(value) is dict and set(required) <= value.keys() <= set(required if allowed is None else allowed)


def identifier(value, rule=SUBJECT):
    return isinstance(value, str) and rule.fullmatch(value) is not None


def checked_list(value, validator, limit):
    return type(value) is list and len(value) <= limit and all(validator(item) for item in value) and len(set(value)) == len(value)


def allowed_relative(path, directory=False):
    if directory and path == ".":
        return ()
    try:
        return tuple(address(path))
    except (Fault, TypeError, UnicodeError) as error:
        raise AccessPolicyError("MR_POLICY_PATH", "Expected a workspace-relative file or directory.") from error


def canonical(value):
    try:
        raw = json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False,
                         separators=(",", ":")).encode("ascii")
    except (TypeError, ValueError, RecursionError, UnicodeError) as error:
        raise AccessPolicyError("MR_POLICY_ARGUMENT", "Arguments are not bounded JSON.") from error
    require(len(raw) <= MAX_PARAMS_BYTES, "MR_POLICY_LIMIT", "Arguments exceed the policy byte budget.")
    return raw


def epoch(now):
    now = int(time.time()) if now is None else now
    require(type(now) is int and 0 <= now <= 2**63-1, "MR_POLICY_APPROVAL", "Invalid approval clock.")
    return now


def valid_key(key):
    return isinstance(key, bytes) and 32 <= len(key) <= 128


def request_digest(method, params):
    return hashlib.sha256(canonical({"method": method, "params": params})).hexdigest()


def prefix_contains(directory, file):
    # Directory permissions do not match the equal spelling of a file or
    # similar prefixes such as rooms-old under the rooms grant.
    return len(file) > len(directory) and file[:len(directory)] == directory


@dataclass(frozen=True)
class Rule:
    project: str
    actor: str
    tools: frozenset
    directories: tuple
    operations: frozenset


@dataclass(frozen=True)
class Intent:
    paths: tuple
    operations: frozenset
    writes: bool
    destructive: bool


def intent_for(method, params, actor):
    require(isinstance(method, str) and method in METHODS, "MR_POLICY_TOOL", "Tool is not supported by this policy.")
    require(type(params) is dict, "MR_POLICY_ARGUMENT", "Policy requires named parameters.")
    canonical(params)
    path_fields = CAPABILITY_PATHS.get(method, ("path",) if method.startswith("scene.") else ())
    require(all(field in params for field in path_fields), "MR_POLICY_ARGUMENT", "Tool needs explicit workspace paths.")
    paths = tuple(allowed_relative(params[field]) for field in path_fields)
    if method not in WRITES:
        return Intent(paths, frozenset(), False, False)

    require(not "actor" in params or params["actor"] == actor, "MR_POLICY_ACTOR",
            "Edit label must match the trusted session actor.")
    require(identifier(params.get("expected_revision"), HEX64), "MR_POLICY_REVISION",
            "A write or plan needs an exact SHA-256 source revision.")
    if method == "scene.revert":
        require(shape(params, {"path", "expected_revision", "transaction"},
                      {"path", "expected_revision", "transaction", "actor"}) and
                identifier(params.get("transaction"), HEX_TRANSACTION),
                "MR_POLICY_ARGUMENT", "Restore needs a known transaction identifier.")
        return Intent(paths, frozenset({"revert"}), True, True)

    require(shape(params, {"path", "expected_revision", "operations"},
                  {"path", "expected_revision", "operations", "actor", "dry_run"}),
            "MR_POLICY_ARGUMENT", "Invalid edit parameters.")
    dry = params.get("dry_run", False)
    require(type(dry) is bool, "MR_POLICY_ARGUMENT", "dry_run must be Boolean.")
    operations = params.get("operations")
    require(type(operations) is list and 1 <= len(operations) <= 256,
            "MR_POLICY_ARGUMENT", "An edit must specify 1..256 operations.")
    kinds, destructive = set(), False
    for row in operations:
        kind = row.get("op") if type(row) is dict else None
        require(isinstance(kind, str) and kind in OP_FIELDS, "MR_POLICY_OPERATION", "Unknown authoring operation.")
        allowed, required = OP_FIELDS[kind]
        require(shape(row, required, allowed) and isinstance(row["id"], str)
                and 0 < len(row["id"]) <= 128, "MR_POLICY_OPERATION", "Malformed authoring operation.")
        kinds.add(kind)
        destructive |= kind in DESTRUCTIVE or kind == "set_collider2d" and row["collider"] is None
    return Intent(paths, frozenset(kinds), not dry, destructive)


def seal_approval(key, *, project, actor, method, params, expires_at, nonce=None, now=None):
    """Host-only helper. Call only after independent trusted user approval."""
    require(valid_key(key), "MR_POLICY_APPROVAL", "Approval verification key must be configured.")
    require(identifier(project) and identifier(actor), "MR_POLICY_SUBJECT", "A trusted project and actor are required.")
    intent = intent_for(method, params, actor)
    require(intent.writes and intent.destructive, "MR_POLICY_APPROVAL", "No destructive write to approve.")
    issued = epoch(now)
    require(type(expires_at) is int and issued < expires_at <= min(issued + APPROVAL_SECONDS, 2**63-1),
            "MR_POLICY_APPROVAL", "Approval expiry exceeds its short validity window.")
    nonce = secrets.token_hex(16) if nonce is None else nonce
    require(identifier(nonce, HEX32), "MR_POLICY_APPROVAL", "Approval nonce must be 128 lowercase hex bits.")
    body = {"schema": RECEIPT_SCHEMA, "project": project, "actor": actor, "method": method,
            "request_sha256": request_digest(method, params), "nonce": nonce,
            "issued_at": issued, "expires_at": expires_at}
    return {**body, "hmac_sha256": hmac.digest(key, KEY_PREFIX + canonical(body), "sha256").hex()}


def verify_approval(receipt, *, key, project, actor, method, params, now):
    fields = {"schema", "project", "actor", "method", "request_sha256", "issued_at", "expires_at", "nonce", "hmac_sha256"}
    require(valid_key(key) and shape(receipt, fields), "MR_POLICY_APPROVAL", "Destructive write needs an approval receipt.")
    require(receipt["schema"] == RECEIPT_SCHEMA and identifier(receipt["hmac_sha256"], HEX64)
            and identifier(receipt["nonce"], HEX32), "MR_POLICY_APPROVAL", "Malformed approval receipt.")
    require((receipt["project"], receipt["actor"], receipt["method"], receipt["request_sha256"]) ==
            (project, actor, method, request_digest(method, params)),
            "MR_POLICY_APPROVAL", "Approval does not match the exact requested edit.")
    issued, expires = receipt["issued_at"], receipt["expires_at"]
    require(type(issued) is int and type(expires) is int and
            0 <= issued <= now < expires <= min(issued + APPROVAL_SECONDS, 2**63-1),
            "MR_POLICY_APPROVAL", "Approval is expired or not yet valid.")
    body = {k: v for k, v in receipt.items() if k != "hmac_sha256"}
    expected = hmac.digest(key, KEY_PREFIX + canonical(body), "sha256").hex()
    require(hmac.compare_digest(expected, receipt["hmac_sha256"]), "MR_POLICY_APPROVAL", "Approval signature is invalid.")
    return receipt["nonce"]


class AccessPolicy:
    def __init__(self, rules):
        self._rules = tuple(rules)

    @classmethod
    def from_document(cls, doc):
        require(shape(doc, {"schema", "rules"}) and doc["schema"] == SCHEMA and
                type(doc["rules"]) is list and len(doc["rules"]) <= MAX_POLICY_RULES,
                "MR_POLICY_SCHEMA", "Expected a bounded v1 project access policy.")
        canonical(doc)
        rules = []
        for raw in doc["rules"]:
            require(shape(raw, {"project", "actor", "tools", "directories", "operations"}) and
                    identifier(raw["project"]) and identifier(raw["actor"]) and
                    checked_list(raw["tools"], lambda v: isinstance(v, str) and v in METHODS, len(METHODS)) and
                    checked_list(raw["directories"], lambda v: isinstance(v, str), MAX_SCOPE) and
                    checked_list(raw["operations"], lambda v: isinstance(v, str) and v in OPERATIONS, len(OPERATIONS)),
                    "MR_POLICY_SCHEMA", "Invalid project, actor, tool, directory or operation grant.")
            rules.append(Rule(raw["project"], raw["actor"], frozenset(raw["tools"]),
                              tuple(allowed_relative(p, directory=True) for p in raw["directories"]),
                              frozenset(raw["operations"])))
        return cls(rules)

    def tools_for(self, project, actor):
        """Potentially available method names; never return directories or grants."""
        require(identifier(project) and identifier(actor), "MR_POLICY_SUBJECT",
                "A trusted project and actor are required.")
        names = set()
        for rule in self._rules:
            if rule.project != project or rule.actor != actor:
                continue
            for method in rule.tools:
                if method.startswith("scene.") and not rule.directories:
                    continue
                if method == "scene.apply" and not (set(OP_FIELDS) & rule.operations):
                    continue
                if method == "scene.revert" and "revert" not in rule.operations:
                    continue
                names.add(method)
        return frozenset(names)

    def grant(self, method, params, *, project, actor, write_session=False):
        """Check scope and write mode without evaluating or consuming approval."""
        require(identifier(project) and identifier(actor), "MR_POLICY_SUBJECT",
                "A trusted project and actor are required.")
        intent = intent_for(method, params, actor)
        grant = any(rule.project == project and rule.actor == actor and method in rule.tools and
                    all(any(prefix_contains(p, f) for p in rule.directories) for f in intent.paths) and
                    intent.operations <= rule.operations for rule in self._rules)
        require(grant, "MR_POLICY_DENIED", "No single policy rule covers the requested project, tool, paths and edits.")
        require(not intent.writes or write_session is True, "MR_POLICY_READ_ONLY",
                "This session is not authorized to write.")
        return intent

    def authorize(self, method, params, *, project, actor, write_session=False,
                  receipt=None, approval_key=None, consume=None, now=None):
        """Evaluate one normalized operation. Raises on denial; never executes it.

        The nonce consumer, if needed, must atomically and durably return True
        exactly once for a verified receipt. Missing or broken storage denies.
        """
        intent = self.grant(method, params, project=project, actor=actor, write_session=write_session)
        accepted = False
        if intent.writes and intent.destructive:
            require(callable(consume), "MR_POLICY_APPROVAL", "A one-time approval store is required.")
            nonce = verify_approval(receipt, key=approval_key, project=project, actor=actor,
                                    method=method, params=params, now=epoch(now))
            try:
                accepted = consume(nonce) is True
            except Exception:
                raise AccessPolicyError("MR_POLICY_APPROVAL", "Cannot verify one-time approval consumption.") from None
            require(accepted, "MR_POLICY_APPROVAL_REPLAY", "This approval was already consumed or revoked.")
        return {"allowed": True, "writes": intent.writes, "destructive": intent.destructive,
                "approval_consumed": accepted}
