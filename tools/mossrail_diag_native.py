"""Normalize bounded native stderr without forwarding private raw text."""
import hashlib
import json
import re

from mossrail_document import Fault

MAX_BYTES = 16 * 1024
CODE = re.compile(r"MR_[A-Z][A-Z0-9_]{1,47}")
LEADING_CODE = re.compile(r"^(?:\[(MR_[A-Z][A-Z0-9_]{1,47})\]|(MR_[A-Z][A-Z0-9_]{1,47})(?=[:\s]|$))\s*:?\s*")
ANSI = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-?]*[ -/]*[@-~]|\x1b[@-_]")
MML_LOCATION = re.compile(r"\bMML channel ([1-4]) line ([1-9][0-9]{0,5}) token ")
POINTERS = frozenset(("/goal", "/actors", "/colliders", "/nodes", "/palette", "/frames",
                      "/scale", "/music", "/sfx", "/map", "/visual"))
SEVERITIES = ("error", "warning", "info")
DOMAINS = {
    "runtime": ("docs/REPLAY-CRASH.md", "Reproduza com a mesma entrada e o mesmo projeto.",
                "Valide o manifesto ou o documento de cena antes de reiniciar."),
    "rendering": ("docs/SCENE-VISUAL-QUALITY.md", "Valide a versão e as dependências da cena.",
                  "Renderize novamente em uma pasta vazia com a mesma câmera e o mesmo quadro."),
    "physics": ("docs/SCENE-PHYSICS-PREVIEW.md", "Revise a lista de colisores e as dimensões das caixas.",
                "Reexecute a consulta com a mesma entrada da física."),
    "audio": ("docs/generated/CLI-REFERENCE.md", "Valide a partitura MML e a definição do efeito sonoro.",
              "Isole o canal informado antes de repetir a exportação."),
    "assets": ("docs/MOSSRAIL-ASSET-INVENTORY.md", "Confirme que o arquivo corresponde ao formato declarado.",
               "Importe em um destino vazio e compare o hash do arquivo original."),
}
# Literal reasons emitted by current native entry points. Matching produces
# only the literal below, not neighboring stderr (which could hold paths,
# quoted scene fields, tokens, control sequences or arbitrary user text).
REASONS = {
    "runtime": ("provide exactly one of map or dungeon", "expected relative asset path",
                "asset path may not contain '..'", "unsupported schema"),
    "rendering": ("Expected scene graph version 1", "export exceeds image budget",
                  "PNG compression failed"),
    "physics": ("key 'colliders' not found", "scene must provide collider and query arrays within limits",
                "query scene exceeds work budget"),
    "audio": ("unknown MML token", "duration must be a power of two", "octave outside 0..8",
              "note outside C0..B8", "loops and jumps are forbidden in a score",
              "scale mode must be major or minor", "channel exceeds 600 seconds"),
    "assets": ("invalid PNG signature", "invalid PNG CRC", "invalid PNG header", "incomplete PNG",
               "truncated PNG chunk", "invalid PNG compressed data", "inflated PNG exceeds limit",
               "unknown critical PNG chunk"),
}


def observation(text):
    """Use known JSON diagnostic fields or an explicit leading/bracketed code."""
    clean = ANSI.sub("", text).strip()
    if clean.startswith("{"):
        try:
            item = json.loads(clean)
            if type(item) is dict and type(item.get("diagnostics")) is list and item["diagnostics"]:
                first = item["diagnostics"][0]
                if type(first) is dict:
                    return first.get("code"), first.get("severity"), first.get("message"), first.get("pointer")
            if type(item) is dict:
                return item.get("code"), item.get("severity"), item.get("message"), item.get("pointer")
        except (ValueError, RecursionError):
            pass
    first = clean.splitlines()[0] if clean else ""
    marker = LEADING_CODE.match(first)
    if marker:
        return marker[1] or marker[2], None, first[marker.end():], None
    return None, None, first, None


def convert(domain, text):
    """Return a safe diagnostic derived from stderr, without asserting provenance.

    Unknown text is withheld rather than relying on a secret detector. Its
    original UTF-8 byte count and digest are retained so an authorized caller
    holding the input can correlate it locally; no original paths are copied.
    """
    if type(domain) is not str or domain not in DOMAINS or type(text) is not str or len(text) > MAX_BYTES:
        raise Fault("MR_DIAG_INPUT", "Expected a supported native stderr domain and bounded UTF-8 text.")
    try:
        body = text.encode("utf-8")
    except UnicodeError:
        raise Fault("MR_DIAG_INPUT", "Native stderr is not valid UTF-8 text.") from None
    if not body or len(body) > MAX_BYTES:
        raise Fault("MR_DIAG_INPUT", "Native stderr must be nonempty and within 16 KiB.")

    observed, severity, message, pointer = observation(text)
    has_code = type(observed) is str and CODE.fullmatch(observed) is not None
    reason = next((known for known in REASONS[domain] if type(message) is str and known in message), None)
    doc, *actions = DOMAINS[domain]
    result = {
        "code": observed if has_code else "MR_DIAG_" + domain.upper(),
        "severity": severity if severity in SEVERITIES else "error",
        "message": reason or "O processo local emitiu um diagnóstico; o texto livre não foi reproduzido.",
        "cause": {"kind":"native-stderr-observation", "code_origin":"reported" if has_code else "adapter",
                  "bytes":len(body), "sha256":hashlib.sha256(body).hexdigest()},
        "suggested_actions": actions,
        "documentation": [doc],
    }
    if type(pointer) is str and pointer in POINTERS:
        result["location"] = {"pointer": pointer}
    elif domain == "audio" and reason is not None:
        match = MML_LOCATION.search(message)
        if match:
            result["location"] = {"channel":int(match[1]), "line":int(match[2])}
    return result
