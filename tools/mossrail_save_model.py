"""Bounded, detached save data and explicit v1 -> v2 migration."""
import json
import math
import re

MAX_BYTES = 4 * 1024 * 1024
MAX_WORLDS = 64
MAX_DEPTH = 32
MAX_CONTAINER = 4096
MAX_NODES = 100_000
MAX_KEY_BYTES = 256
MAX_TEXT_BYTES = 128 * 1024
MIN_INTEGER = -(1 << 63)
MAX_INTEGER = (1 << 64) - 1
IDENT = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}\Z")
SCHEMA = "MR_SAVE_SCHEMA"
LIMIT = "MR_SAVE_LIMIT"
VERSION = "MR_SAVE_VERSION"


class SaveFault(ValueError):
    """Sanitized error for a rejected local save document."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def identifier(value):
    """Return whether an owner, slot, profile or world ID is path-safe."""
    return type(value) is str and IDENT.fullmatch(value) is not None


def need(ok, code, message):
    if not ok:
        raise SaveFault(code, message)


def shape(value, fields):
    return type(value) is dict and value.keys() == fields


class _Copy:
    """Validate/charge all recursive content before canonical serialization."""

    def __init__(self):
        self.nodes = 0
        self.text_bytes = 0

    def text(self, value, *, key=False):
        cap = MAX_KEY_BYTES if key else MAX_TEXT_BYTES
        need(type(value) is str and (not key or bool(value)),
             SCHEMA, "Save maps require nonempty text keys.")
        need(len(value) <= cap, LIMIT, "Save text exceeds its byte budget.")
        need(not any((ord(ch) < 32 and (key or ch not in "\t\r\n"))
                     or 127 <= ord(ch) <= 159 for ch in value),
             SCHEMA, "Save text contains an unsupported control character.")
        try:
            encoded = value.encode("utf-8")
        except UnicodeError:
            raise SaveFault(SCHEMA, "Save text must be valid UTF-8.") from None
        need(len(encoded) <= cap, LIMIT, "Save text exceeds its byte budget.")
        self.text_bytes += len(encoded)
        need(self.text_bytes <= MAX_BYTES, LIMIT, "Save text exceeds its aggregate byte budget.")
        return value

    def visit(self, value, depth):
        self.nodes += 1
        need(depth <= MAX_DEPTH and self.nodes <= MAX_NODES, LIMIT,
             "Save data exceeds its recursive structure budget.")
        kind = type(value)
        if value is None or kind is bool:
            return value
        if kind is int:
            # Native ECS/checkpoints contain unsigned IDs and RNG state.
            need(MIN_INTEGER <= value <= MAX_INTEGER, SCHEMA, "Save integer exceeds its signed/unsigned native range.")
            return value
        if kind is float:
            need(math.isfinite(value), SCHEMA, "Save number must be finite.")
            return value
        if kind is str:
            return self.text(value)
        if kind is list or kind is dict:
            need(len(value) <= MAX_CONTAINER, LIMIT, "Save array or map exceeds its entry budget.")
            if kind is list:
                return [self.visit(item, depth+1) for item in value]
            # Inner map keys are data, not identifiers. Keep existing engine
            # namespaces, component spellings and arbitrary JSON map keys.
            return {self.text(key, key=True): self.visit(item, depth+1) for key, item in value.items()}
        raise SaveFault(SCHEMA, "Save data must use exact JSON object, array and scalar types.")


def _normalize(raw):
    need(shape(raw, {"version", "profile", "worlds"}) and type(raw["version"]) is int,
         SCHEMA, "Expected exact save state fields and integer version.")
    version = raw["version"]
    need(version in (1, 2), VERSION, "Unsupported save state version.")
    profile, worlds = raw["profile"], raw["worlds"]
    expected = {"id", "options"} if version == 1 else {"id", "settings", "preferences"}
    need(shape(profile, expected) and identifier(profile["id"]) and type(worlds) is dict,
         SCHEMA, "Expected an exact save profile and world map with valid identifiers.")
    need(len(worlds) <= MAX_WORLDS, LIMIT, "Too many worlds in this save.")
    settings = {} if version == 1 else profile["settings"]
    preferences = profile["options"] if version == 1 else profile["preferences"]
    need(type(settings) is dict and type(preferences) is dict, SCHEMA,
         "Save settings and preferences must be data maps.")

    walk = _Copy()
    result = {}
    for name, world in worlds.items():
        expected = {"entities", "components"} if version == 1 else {"entities", "components", "checkpoint"}
        need(identifier(name) and shape(world, expected)
             and type(world["entities"]) is dict and type(world["components"]) is dict,
             SCHEMA, "Expected a valid world identifier and exact world data maps.")
        checkpoint = None if version == 1 else world["checkpoint"]
        need(checkpoint is None or type(checkpoint) is dict, SCHEMA,
             "Engine checkpoint must be an opaque JSON map or null.")
        result[name] = {"entities": walk.visit(world["entities"], 3),
                        "components": walk.visit(world["components"], 3),
                        "checkpoint": walk.visit(checkpoint, 3)}
    return {"version": 2,
            "profile": {"id": profile["id"], "settings": walk.visit(settings, 2),
                        "preferences": walk.visit(preferences, 2)},
            "worlds": result}


def _encoded(model):
    raw = json.dumps(model, ensure_ascii=False, allow_nan=False, sort_keys=True,
                     separators=(",", ":")).encode("utf-8")
    need(len(raw) <= MAX_BYTES, LIMIT, "Canonical save exceeds its byte budget.")
    return raw


def state(raw):
    """Return a detached, bounded v2 save; explicitly migrate v1 options."""
    model = _normalize(raw)
    _encoded(model)
    return model


def encode(model):
    """Return canonical compact UTF-8 for the exact normalized save."""
    return _encoded(_normalize(model))
