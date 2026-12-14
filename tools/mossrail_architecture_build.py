"""Inspect a local Mossrail portable/editor distribution, without executing it."""
import base64
import binascii
import json
import re
from hashlib import sha256
from pathlib import Path

from mossrail_document import Workspace, Fault, address


def _check(condition, message):
    if not condition:
        raise Fault("MR_ARCH_BUILD", message)


def _json(raw):
    def object_pairs(rows):
        result = dict(rows)
        if len(rows) != len(result):
            raise ValueError("duplicate member")
        return result

    try:
        return json.loads(raw, object_pairs_hook=object_pairs)
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise Fault("MR_ARCH_BUILD", "Invalid distribution JSON.") from None


def _sha(raw):
    return sha256(raw).hexdigest()


def run(root, spec):
    """Return artifact identities only. Export and browser/native replay are separate host gates."""
    _check(type(spec) is dict and set(spec) == {"schema", "build", "project", "input", "editor"}
           and spec["schema"] == "mossrail.architecture-build/v1", "Invalid build audit specification.")
    for name in ("build", "project", "input", "editor"):
        _check(type(spec[name]) is str, "Build audit paths must be relative strings.")
        address(spec[name])
    base = spec["build"]
    with Workspace(Path(root), Path(__file__).resolve().parents[1] / "build/engine",
                   read_only=True) as workspace:
        def get(name, cap):
            return workspace.read(name, cap)[0]

        index = get(base + "/index.html", 16 * 1024 * 1024)
        manifest = _json(get(base + "/game.json", 8192))
        receipt = _json(get(base + "/IDENTIDADE.json", 8192))
        native = get(base + "/oficina-replay", 16 * 1024 * 1024)
        project = get(spec["project"], 1024 * 1024)
        inputs = get(spec["input"], 1024 * 1024)
        editor = get(spec["editor"], 16 * 1024 * 1024)
    _check(type(manifest) is dict and set(manifest) == {"version", "title", "entry", "files"}
           and type(manifest["version"]) is int and manifest["version"] == 1
           and manifest["entry"] == "index.html" and manifest["files"] == ["index.html"]
           and type(manifest["title"]) is str and 1 <= len(manifest["title"]) <= 80,
           "Unexpected single-file Web distribution manifest.")
    _check(type(receipt) is dict and set(receipt) == {"runtime", "wasm_sha256", "seed",
           "project_snapshot_inc_sha256", "index_sha256"} and receipt["runtime"] == "Oficina C++/WASM"
           and type(receipt["seed"]) is int and 0 <= receipt["seed"] <= 0xffffffff
           and type(receipt["project_snapshot_inc_sha256"]) is str
           and re.fullmatch("[0-9a-f]{64}", receipt["project_snapshot_inc_sha256"]) is not None
           and receipt["index_sha256"] == _sha(index), "Portable HTML receipt does not match.")
    match = re.findall(rb'<script id="oficina-wasm" type="application/octet-stream">'
                       rb'([A-Za-z0-9+/=]+)</script>', index)
    _check(len(match) == 1, "Expected one embedded WASM asset.")
    try:
        wasm = base64.b64decode(match[0], validate=True)
    except binascii.Error:
        raise Fault("MR_ARCH_BUILD", "Malformed embedded WASM encoding.") from None
    _check(wasm.startswith(b"\0asm\x01\0\0\0") and _sha(wasm) == receipt["wasm_sha256"],
           "Portable WASM receipt does not match.")
    _check(native.startswith(b"\x7fELF"), "Expected a Linux replay object.")
    _check(all(marker in editor for marker in (b"mossrail-workbench:begin",
           b"mossrail-workbench:end", b"game-build-input")), "Editor Game View markers not found.")
    return {"schema": "mossrail.architecture-build-report/v1", "ok": True,
            "artifact": {"html_sha256": _sha(index), "wasm_sha256": _sha(wasm),
                         "wasm_bytes": len(wasm), "replay_sha256": _sha(native),
                         "replay_bytes": len(native), "editor_sha256": _sha(editor)},
            "source": {"declared_project_snapshot_inc_sha256": receipt["project_snapshot_inc_sha256"],
                       "observed_project_sha256": _sha(project), "observed_input_sha256": _sha(inputs)},
            "executes_artifacts": False, "checks_source_build_binding": False}
