"""Typed network events and privacy-minimized Python traceback summaries."""
import re

from mossrail_document import Fault, decode


MAX_TEXT_BYTES = 64 * 1024
PHASES = ("connect", "handshake", "read", "write")
NETWORK = {
    "timeout": ("A network step exceeded its time limit.", "Check the endpoint and timeout configuration."),
    "refused": ("The endpoint refused the connection.", "Check that the intended local service is listening."),
    "reset": ("The peer reset the connection.", "Check the peer's service status and connection lifecycle."),
    "protocol": ("The network protocol exchange did not match expectations.", "Check the configured protocol and message schema."),
    "address": ("The configured endpoint address was not usable.", "Check the configured endpoint address."),
    "closed": ("The peer closed the connection.", "Check whether the peer closed normally or before completing the exchange."),
}
FRAME = re.compile(r'^  File "([^"\r\n]{1,1024})", line ([1-9][0-9]{0,7}), in ([^\r\n]{1,256})$')
SAFE_FILE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}\.pyw?\Z")
SAFE_FUNCTION = re.compile(r"(?:[A-Za-z_][A-Za-z0-9_]{0,47}|<(?:module|lambda|listcomp|dictcomp|setcomp|genexpr)>)\Z")
EXCEPTION = re.compile(r"^([A-Za-z_][A-Za-z0-9_]{0,63})(?::.*)?$")
SAFE_CLASSES = frozenset(("ValueError", "TypeError", "RuntimeError", "KeyError", "IndexError",
                          "AssertionError", "OSError", "FileNotFoundError", "PermissionError",
                          "TimeoutError", "ZeroDivisionError", "AttributeError", "NameError",
                          "NotImplementedError", "ImportError", "ModuleNotFoundError",
                          "ConnectionError", "ConnectionRefusedError", "ConnectionResetError"))
HEADER = "Traceback (most recent call last):"


def invalid():
    return Fault("MR_DIAGNOSTICS_SCHEMA", "Expected a bounded, valid diagnostic source for this domain.")


def as_bytes(text):
    try:
        if type(text) is str and len(text) <= MAX_TEXT_BYTES:
            raw = text.encode("utf-8")
            if 0 < len(raw) <= MAX_TEXT_BYTES:
                return raw
    except UnicodeError:
        pass
    raise invalid()


def network(raw):
    try:
        event = decode(raw)
    except Fault:
        raise invalid() from None
    if (type(event) is not dict or event.keys() != {"phase", "code", "retryable"}
            or event["phase"] not in PHASES or type(event["code"]) is not str
            or event["code"] not in NETWORK or type(event["retryable"]) is not bool):
        raise invalid()
    code = event["code"]
    message, action = NETWORK[code]
    actions = [action]
    if event["retryable"]:
        actions.append("Retry only if the operation is safe to repeat.")
    return {"code": "MR_NETWORK_" + code.upper(), "severity": "error",
            "message": message, "cause": dict(event), "suggested_actions": actions,
            "documentation": "docs/DIAGNOSTICO-ESTRUTURADO.md#rede"}


def stack(text):
    frames = []
    last_class = None
    started = False
    for line in text.splitlines():
        if line == HEADER:
            started = True
            last_class = None
            continue
        if not started:
            continue
        matched = FRAME.fullmatch(line)
        if matched:
            path, number, function = matched.groups()
            basename = path.replace("\\", "/").rsplit("/", 1)[-1]
            frames.append({
                "file": basename if SAFE_FILE.fullmatch(basename) else "source.py",
                "line": int(number),
                "function": function if SAFE_FUNCTION.fullmatch(function) else "<unknown>",
            })
            if len(frames) > 8:
                del frames[0]
        elif (ending := EXCEPTION.fullmatch(line)) and last_class is None:
            # Only a known class name, never free-form exception message or
            # source text. Ignore continuation lines after the first class.
            candidate = ending.group(1)
            last_class = candidate if candidate in SAFE_CLASSES else "Exception"
    if not started or not frames:
        raise invalid()
    return {"code": "MR_PYTHON_TRACEBACK", "severity": "error",
            "message": "Python raised an exception; traceback source lines and details were omitted.",
            "stack": frames, "location": dict(frames[-1]), "cause": last_class or "Exception",
            "suggested_actions": ["Inspect the last reported frame in the trusted local source.",
                                  "Re-run the failing task with an authorized local test fixture."],
            "documentation": "docs/DIAGNOSTICO-ESTRUTURADO.md#pilha"}


def convert(domain, text):
    """Convert only text and emit no commands, addresses, or execution authority."""
    raw = as_bytes(text)
    if domain == "network":
        return network(raw)
    if domain == "stack":
        return stack(text)
    raise invalid()
