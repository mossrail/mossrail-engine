#!/usr/bin/env python3
"""Capture and verify local requirement-level evidence from a trusted gate catalog."""
import argparse
import base64
import binascii
import hashlib
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess
import sys
import time

from asset_inventory import InventoryError, descend, file_fd, project_root
from scene_dependencies import ref_path, strict_json

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "mossrail.acceptance-evidence/v1"
SPEC = "MOSSRAIL_SPECIFICATION.md"
LEDGER = "docs/REQUIREMENTS.json"
SELF = "tools/mossrail_acceptance_evidence.py"
MAX_RECEIPT = 2 * 1024 * 1024
MAX_INPUT = 64 * 1024 * 1024
MAX_LOG = 128 * 1024
MAX_ARTIFACTS = 64

# Catalog belongs to the trusted checkout, never to input data.
GATES = {
    "ledger": {"kind": "structural", "requirements": (66, 75),
               "argv": ("tests/requirements_ledger.py",), "artifacts": ()},
    "asset-inventory": {"kind": "functional", "requirements": (36, 37),
                        "argv": ("tests/asset_inventory.py",), "artifacts": ("tools/asset_inventory.py",)},
    "dependency-graph": {"kind": "integration", "requirements": (7, 36),
                         "argv": ("tests/scene_dependencies.py",),
                         "artifacts": ("tools/scene_dependencies.py", "tools/asset_inventory.py",
                                       "fixtures/workshop/kiln.scene.json", "fixtures/workshop/mill.scene.json")},
    "semantic-index": {"kind": "integration", "requirements": (7, 9),
                       "argv": ("tests/test_mossrail_project_index.py",),
                       "artifacts": ("tools/mossrail_project_index.py", "tools/scene_dependencies.py",
                                     "tools/asset_inventory.py", "demos/scene-visual/clareira.json",
                                     "demos/portable/ronda-neon/project.json")},
    "semantic-workflow": {"kind": "integration", "requirements": (7,),
                          "argv": ("tests/test_mossrail_semantic_workflow.py",),
                          "artifacts": ("mossrail", "tools/mossrail_agent.py", "tools/mossrail_semantic.py",
                                        "tools/mossrail_semantic_sources.py", "tools/mossrail_semantic_docs.py",
                                        "tools/mossrail_semantic_code.py", "tools/mossrail_semantic_graph.py",
                                        "docs/CONTEXTO-SEMANTICO.md", "demos/scene-visual/clareira.json")},
    "gameplay-colliders": {"kind": "runtime", "requirements": (3, 4, 20, 24, 49, 57),
                           "argv": ("tests/runtime_scene_colliders.py", "build/engine"),
                           "artifacts": ("mossrail", "tools/mossrail_agent.py", "tools/mossrail_document.py",
                                         "demos/portable/ronda-neon/project.json")},
    "scene-audit": {"kind": "integration", "requirements": (7, 9, 13, 51, 57),
                    "argv": ("tests/mossrail_scene_audit.py", "build/engine"),
                    "artifacts": ("mossrail", "tools/mossrail_agent.py", "tools/mossrail_document.py",
                                  "tools/mossrail_mcp.py", "tools/mossrail_scene_audit.py")},
    "npc-goap": {"kind": "integration", "requirements": (30,),
                 "argv": ("tests/mossrail_npc_surface.py",),
                 "artifacts": ("mossrail", "tools/mossrail_agent.py", "tools/mossrail_document.py",
                               "tools/mossrail_mcp.py", "tools/game_goap.py")},
    "combat": {"kind": "functional", "requirements": (26,),
               "argv": ("tests/combat_rules_test.py",), "artifacts": ("tools/combat_rules.py",)},
    "native-localization": {"kind": "runtime", "requirements": (40,),
                            "argv": ("tests/localization_cli.py", "build/engine"),
                            "artifacts": ("cli/localization.cpp", "core/localization_native.cpp",
                                          "core/localization_native.hpp")},
    "agent-workflow": {"kind": "integration", "requirements": (5, 6, 9, 10, 51, 57),
                       "argv": ("tests/test_mossrail_agent_workflow.py", "build/engine"),
                       "artifacts": ("mossrail", "tools/mossrail_agent.py", "tools/mossrail_document.py",
                                     "tools/mossrail_mcp.py", "demos/scene-visual/clareira.json")},
    "project-manifest-native": {"kind": "runtime", "requirements": (71,),
                                "argv": ("tests/native_project_manifest.py", "build/engine"),
                                "artifacts": ("parsers/project.cpp", "parsers/project_manifest.cpp",
                                              "parsers/project_manifest.hpp", "cli/main.cpp",
                                              "docs/PROJETO-MANIFESTO-NATIVO.md",
                                              "demos/portable/ronda-neon/project.json")},
    "editor-workbench-embed": {"kind": "structural", "requirements": (48,),
                               "argv": ("tools/embed_editor_workbench.py",), "flags": ("--check",),
                               "artifacts": ("tools/scene-editor.html", "tools/editor-game-view.js",
                                             "tools/editor-workspace.js", "tools/editor-command-workbench.js",
                                             "tools/editor-scene-history.js", "tools/portable_runtime/player.html",
                                             "tools/portable_runtime/player.js", "docs/EDITOR-INTERFACE.md",
                                             "docs/evidence/BYOA-15-EDITOR-WORKBENCH.json", "docs/evidence/BYOA-15-EDITOR-INTERFACE.json")},
    "editor-scene-authoring-embed": {"kind": "structural", "requirements": (49,),
                                     "argv": ("tools/embed_editor_workbench.py",), "flags": ("--check",),
                                     "artifacts": ("tools/scene-editor.html", "tools/editor-scene-gizmos.js",
                                                   "tools/editor-scene-arrange.js", "tools/editor-scene-snap.js",
                                                   "tools/editor-scene-selection.js", "tools/editor-scene-geometry.js",
                                                   "tools/editor-scene-terrain.js", "tools/editor-scene-effects.js",
                                                   "tests/test_editor_scene_authoring.py", "tests/test_editor_scene_gizmos.cjs",
                                                   "tests/scene_editor_snap.cjs", "tests/test_editor_scene_arrange.cjs",
                                                   "tests/editor_scene_selection.cjs", "tests/test_mossrail_editor_scene_geometry.cjs",
                                                   "tests/test_mossrail_editor_scene_terrain.cjs", "tests/test_editor_scene_effects.cjs",
                                                   "docs/EDITOR-SCENE-AUTHORING.md",
                                                   "docs/evidence/BYOA-16-SCENE-AUTHORING.json")},
    "scene-authoring-runtime": {"kind":"runtime","requirements":(49,),
                                "argv":("tests/runtime_scene_effects.py","build/engine"),
                                "artifacts":("core/scene_effects.cpp","parsers/scene_effects.cpp",
                                             "core/render.cpp","core/project.hpp","core/scene.cpp",
                                             "parsers/project.cpp","tools/portable_runtime/project_codec.hpp",
                                             "tests/runtime_scene_effects.py","docs/RUNTIME-SCENE-EFFECTS.md")},
    "scene-authoring-volumes": {"kind":"runtime","requirements":(49,),
                                "argv":("tests/runtime_scene_volumes.py","build/engine"),
                                "artifacts":("core/scene.cpp","core/checkpoint.cpp","core/scene_checkpoint.cpp",
                                             "tests/runtime_scene_volumes.py","docs/RUNTIME-SCENE-VOLUMES.md")},
    "scene-authoring-spatial-entry": {"kind":"structural","requirements":(49,),
                                      "argv":("tools/embed_editor_workbench.py",),"flags":("--check",),
                                      "artifacts":("tools/scene-editor.html","tools/scene-space-editor.html",
                                                   "tools/editor-scene-space.js","tools/editor-scene-space.css",
                                                   "tools/editor-scene-prefab-plan.js","tools/mossrail_linked_prefabs.py",
                                                   "tools/mossrail_terrain3d.py","docs/EDITOR-SCENE-SPACE.md",
                                                   "docs/evidence/BYOA-17-SCENE-EDITING.json")},
    "visual-reference": {"kind": "runtime", "requirements": (54,),
                         "argv": ("tests/test_mossrail_visual_diff.py", "build/engine"),
                         "artifacts": ("tools/mossrail_visual_diff.py", "docs/VISUAL-DIFF.md",
                                       "demos/scene-visual/clareira.json")},
    "visual-scene-contracts": {"kind": "runtime", "requirements": (54,),
                              "argv": ("tests/test_mossrail_scene_visual_quality.py", "build/engine"),
                              "artifacts": ("tools/mossrail_scene_visual_quality.py", "docs/SCENE-VISUAL-QUALITY.md",
                                            "fixtures/visual-quality/ronda-neon.json", "fixtures/visual-quality/clareira.json")},
    "production-workflow": {"kind": "integration", "requirements": (66,),
                            "argv": ("tests/test_mossrail_production.py",),
                            "artifacts": ("tools/mossrail_production.py", "tools/mossrail_production_model.py",
                                          "tools/mossrail_production_trace.py", "tools/mossrail_production_exchange.py",
                                          "docs/PRODUCTION.md", "docs/PRODUCTION-TRACE.md",
                                          "schemas/production.schema.json", "fixtures/production/mossrail.json")},
    "engine-layout": {"kind": "structural", "requirements": (70,),
                      "argv": ("tests/test_engine_layout.py",),
                      "flags": ("--source-release",),
                      "artifacts": ("engine.layout.json", "schemas/engine-layout.schema.json",
                                    "tools/source_release.py", "tools/mossrail_engine_layout.py",
                                    "CONTRIBUTING.md", "SECURITY.md", "docs/ENGINE-LAYOUT.md",
                                    "mcp/serve", "scripts/check-engine-layout",
                                    "docs/evidence/BYOA-12-ENGINE-STRUCTURE.json")},
    "release-readiness": {"kind": "functional", "requirements": (66, 75),
                          "argv": ("tests/test_mossrail_release_readiness.py",),
                          "artifacts": ("tools/mossrail_release_readiness.py", "docs/RELEASE-READINESS.md",
                                        "docs/evidence/BYOA-10-PROJECT-STRUCTURE.json",
                                        "docs/evidence/BYOA-12-ENGINE-STRUCTURE.json")},
    "visual-graph-native": {"kind": "runtime", "requirements": (11, 45, 46, 57),
                            "argv": ("tests/test_native_visual_graph_integration.py", "build/engine"),
                            "flags": ("--native-only",),
                            "artifacts": ("game/visual_graph.cpp", "game/visual_graph.hpp", "core/run.cpp",
                                          "core/run_graph.hpp", "cli/main.cpp", "docs/VISUAL-GRAPH-NATIVE.md",
                                          "fixtures/visual-script/ronda-neon.json", "tools/portable_runtime/visual-script-host.js")},
    "replay-capsule": {"kind": "integration", "requirements": (57,),
                       "argv": ("tests/replay_capsule.py", "build/engine"),
                       "artifacts": ("tools/replay_capsule.py", "docs/REPLAY-CAPSULE.md",
                                     "demos/portable/ronda-neon/input.json")},
    "replay-workflow": {"kind":"integration","requirements":(57,),
                        "argv":("tests/test_mossrail_replay_workflow.py","build/engine"),
                        "artifacts":("tools/mossrail_agent.py","tools/replay_capsule.py",
                                     "tools/replay_compare.py","tools/mossrail_replay_time_travel.py",
                                     "tools/mossrail_replay_share.py","tools/replay_crash.py")},
    "replay-browser-entry": {"kind":"structural","requirements":(57,),
                             "argv":("tools/embed_editor_workbench.py",),"flags":("--check",),
                             "artifacts":("tools/scene-editor.html","tools/replay-inspector.html",
                                          "tools/replay-inspector.js","tools/replay-inspector.css",
                                          "tools/portable_runtime/player.html","tools/portable_runtime/player.js",
                                          "tests/replay_inspector.cjs","tests/test_replay_live_recording.cjs",
                                          "docs/REPLAY-WORKFLOW.md","docs/evidence/BYOA-18-REPLAY-BUGS.json")},
    "agent-doc-index": {"kind":"structural","requirements":(8,),
                         "argv":("tools/mossrail_docs_index.py",),"flags":("--check",),
                         "artifacts":("AGENTS.md","llms.txt","docs/agent-docs.v1.json",
                                      "docs/REFERENCIA-AGENTES.md","docs/GUIAS-AGENTES.md",
                                      "docs/AGENT-OPERATIONS.v1.json","schemas/interface-catalog.v1.json",
                                      "docs/generated/CLI-REFERENCE.json","docs/generated/RPC-MCP-REFERENCE.json",
                                      "docs/evidence/BYOA-19-AGENT-DOCS.json")},
    "context-bundle": {"kind":"integration","requirements":(9,),
                       "argv":("tests/test_mossrail_context_gather.py",),
                       "artifacts":("tools/mossrail_context_gather.py","tools/mossrail_agent.py",
                                    "tools/mossrail_context_delta.py","tools/mossrail_compact_query.py",
                                    "tools/mossrail_index_cache.py","docs/agent-docs.v1.json",
                                    "docs/AGENT-OPERATIONS.md","docs/CONTEXTO-AGENTES.md",
                                    "docs/evidence/BYOA-20-TOKEN-EFFICIENCY.json",
                                    "docs/evidence/BYOA-20-EFFICIENCY-BENCH.json")},
    "mission-softlock": {"kind": "integration", "requirements": (53, 64),
                         "argv": ("tests/test_mossrail_level_mission.py", "build/engine"),
                         "artifacts": ("tools/mossrail_level_check.py", "tools/mossrail_level_mission.py",
                                       "fixtures/level-check/mission-door-softlock.json", "docs/LEVEL-DESIGN-CHECK.md")},
    "project-kit": {"kind": "integration", "requirements": (71,),
                    "argv": ("tests/test_mossrail_project_kit.py", "build/engine"),
                    "artifacts": ("mossrail", "tools/mossrail_agent.py", "tools/mossrail_project_kit.py",
                                  "docs/PROJECT-KIT.md", "demos/portable/ronda-neon/project.json")},
    "visual-script": {"kind": "functional", "requirements": (45, 46),
                      "argv": ("tests/test_mossrail_visual_script.py",),
                      "artifacts": ("tools/mossrail_visual_script.py", "docs/VISUAL-SCRIPT.md",
                                    "fixtures/visual-script/harvest.json",
                                    "fixtures/visual-script/harvest-inputs.json")},
    "art-consistency": {"kind": "integration", "requirements": (36, 63),
                        "argv": ("tests/test_mossrail_art_check.py",),
                        "artifacts": ("tools/mossrail_art_check.py", "docs/ART-CONSISTENCY.md",
                                      "fixtures/art-consistency/clareira.json",
                                      "demos/scene-visual/clareira.json")},
    "level-check": {"kind": "integration", "requirements": (53, 64),
                    "argv": ("tests/test_mossrail_level_check.py", "build/engine"),
                    "artifacts": ("tools/mossrail_level_check.py", "docs/LEVEL-DESIGN-CHECK.md",
                                  "fixtures/level-check/ronda-neon.json",
                                  "demos/portable/ronda-neon/project.json")},
    "native-checkpoints": {"kind": "runtime", "requirements": (44, 57),
                           "argv": ("tests/native_checkpoints.py", "build/engine"),
                           "artifacts": ("core/checkpoint.cpp", "core/checkpoint.hpp",
                                         "core/scene_checkpoint.cpp", "core/run.cpp", "cli/main.cpp")},
    "evidence-verifier": {"kind": "functional", "requirements": (66,),
                          "argv": ("tests/test_mossrail_acceptance_evidence.py",),
                          "artifacts": ("tools/asset_inventory.py", "tools/scene_dependencies.py")},
}


class EvidenceError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require(valid, code, message):
    if not valid:
        raise EvidenceError(code, message)


def encode(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=True, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def hex_digest(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def read_file(root, path, maximum):
    parts = ref_path(path)
    blob = bytearray()
    with descend(root, parts[:-1]) as parent, file_fd(parent, parts[-1]) as (fd, info):
        require(info.st_size <= maximum, "MR_EVIDENCE_LIMIT", "Artifact exceeds the input budget.")
        while len(blob) < info.st_size:
            chunk = os.read(fd, min(256 * 1024, info.st_size - len(blob)))
            require(bool(chunk), "MR_EVIDENCE_CHANGED", "Artifact changed during read.")
            blob.extend(chunk)
    return bytes(blob)


def needed(gate_ids):
    result = {SPEC, LEDGER, SELF}
    for ident in gate_ids:
        result.update(GATES[ident]["argv"])
        result.update(GATES[ident]["artifacts"])
    return sorted(result)


def get_artifacts(root, paths):
    require(len(paths) <= MAX_ARTIFACTS, "MR_EVIDENCE_LIMIT", "Too many files in the evidence footprint.")
    files, study, total = {}, {}, 0
    for path in paths:
        raw = read_file(root, path, MAX_INPUT - total)
        total += len(raw)
        files[path] = {"sha256": sha(raw), "bytes": len(raw)}
        if path in {LEDGER, SPEC}:
            study[path] = raw
    ledger = strict_json(study[LEDGER])
    require(isinstance(ledger, dict) and ledger.get("specification") == SPEC
            and ledger.get("specification_sha256") == files[SPEC]["sha256"]
            and isinstance(ledger.get("requirements"), list)
            and all(isinstance(row, dict) and type(row.get("id")) is int for row in ledger["requirements"]),
            "MR_EVIDENCE_LEDGER", "Ledger or specification identity is invalid.")
    require([r["id"] for r in ledger["requirements"]] == list(range(1, 76)),
            "MR_EVIDENCE_LEDGER", "The evidence ledger needs specification IDs 1 through 75.")
    require(all(isinstance(row.get("title"), str) and 1 <= len(row["title"]) <= 256
                for row in ledger["requirements"]), "MR_EVIDENCE_LEDGER", "Invalid requirement title.")
    return files, {r["id"]: r["title"] for r in ledger["requirements"]}


def run_gate(argv):
    """Run only a catalog gate. Logs are byte-bounded; kill its group if exceeded."""
    env = {k: os.environ[k] for k in ("LANG", "LC_ALL") if k in os.environ}
    env.update({"PATH": os.defpath, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"})
    argv = [sys.executable, "-I", "-B", *argv]
    with subprocess.Popen(argv, cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True) as p:
        buffers = [bytearray(), bytearray()]
        deadline = time.monotonic() + 120
        try:
            with selectors.DefaultSelector() as watch:
                for index, file in enumerate((p.stdout, p.stderr)):
                    watch.register(file, selectors.EVENT_READ, index)
                while watch.get_map():
                    budget = deadline - time.monotonic()
                    require(budget > 0, "MR_EVIDENCE_TIMEOUT", "Gate exceeded 120 seconds.")
                    ready = watch.select(budget)
                    require(bool(ready), "MR_EVIDENCE_TIMEOUT", "Gate exceeded 120 seconds.")
                    for key, _ in ready:
                        chunk = os.read(key.fd, 32768)
                        if not chunk:
                            watch.unregister(key.fileobj)
                            continue
                        dst = buffers[key.data]
                        require(len(dst) + len(chunk) <= MAX_LOG, "MR_EVIDENCE_LIMIT",
                                "Gate log exceeded 128 KiB.")
                        dst.extend(chunk)
            rc = p.wait(timeout=max(deadline - time.monotonic(), 0.01))
        except BaseException:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            raise
    return rc, buffers


def log(raw):
    return {"encoding": "base64", "bytes": len(raw), "sha256": sha(raw),
            "data": base64.b64encode(raw).decode("ascii")}


def check_log(data):
    require(isinstance(data, dict) and set(data) == {"encoding", "bytes", "sha256", "data"}
            and data["encoding"] == "base64" and type(data["bytes"]) is int
            and 0 <= data["bytes"] <= MAX_LOG and hex_digest(data["sha256"])
            and isinstance(data["data"], str) and len(data["data"]) <= 4 * ((MAX_LOG + 2) // 3),
            "MR_EVIDENCE_LOG", "Invalid embedded log metadata.")
    try:
        raw = base64.b64decode(data["data"], validate=True)
    except (ValueError, binascii.Error):
        raise EvidenceError("MR_EVIDENCE_LOG", "Invalid embedded log encoding.") from None
    require(len(raw) == data["bytes"] and sha(raw) == data["sha256"],
            "MR_EVIDENCE_LOG", "Embedded log digest or length mismatch.")


def details(gate, titles):
    meta = GATES[gate]
    return {"gate": gate, "kind": meta["kind"], "command": ["python3", "-I", "-B", *meta["argv"], *meta.get("flags", ())],
            "requirements": [{"id": key, "title": titles[key]} for key in meta["requirements"]]}


def capture(gate_ids):
    require(1 <= len(gate_ids) <= len(GATES) and len(set(gate_ids)) == len(gate_ids)
            and all(i in GATES for i in gate_ids), "MR_EVIDENCE_GATE", "Select unique catalog gates.")
    gate_ids = sorted(gate_ids)
    paths = needed(gate_ids)
    with project_root(ROOT) as root:
        before, titles = get_artifacts(root, paths)
        tests = []
        for gate in gate_ids:
            code, (out, err) = run_gate((*GATES[gate]["argv"], *GATES[gate].get("flags", ())))
            tests.append({**details(gate, titles), "exit_code": code, "passed": code == 0,
                          "stdout": log(out), "stderr": log(err)})
        require(get_artifacts(root, paths)[0] == before, "MR_EVIDENCE_CHANGED",
                "Artifact bytes changed across the test run.")
    payload = {"schema": SCHEMA, "claim_scope": "partial-gate-evidence", "artifacts": before, "tests": tests}
    result = {"receipt_sha256": sha(encode(payload)), **payload}
    require(len(encode(result)) <= MAX_RECEIPT, "MR_EVIDENCE_LIMIT", "Run fewer gates per receipt.")
    return result


def verify(receipt, workspace=ROOT):
    """Verify bytes and expected gate mapping, never execute a receipt command."""
    require(isinstance(receipt, dict) and set(receipt) == {"receipt_sha256", "schema", "claim_scope",
                                                         "artifacts", "tests"}
            and receipt["schema"] == SCHEMA and receipt["claim_scope"] == "partial-gate-evidence"
            and hex_digest(receipt["receipt_sha256"]),
            "MR_EVIDENCE_FORMAT", "Unknown or malformed evidence receipt.")
    require(sha(encode({k: v for k, v in receipt.items() if k != "receipt_sha256"})) == receipt["receipt_sha256"],
            "MR_EVIDENCE_DIGEST", "Receipt SHA-256 does not match its report.")
    tests = receipt["tests"]
    require(isinstance(tests, list) and 1 <= len(tests) <= len(GATES)
            and all(isinstance(t, dict) and isinstance(t.get("gate"), str) and t["gate"] in GATES for t in tests),
            "MR_EVIDENCE_GATE", "Receipt contains an unknown gate.")
    gate_ids = [test["gate"] for test in tests]
    require(gate_ids == sorted(set(gate_ids)), "MR_EVIDENCE_GATE", "Gates are duplicated or unordered.")
    paths = needed(gate_ids)
    require(isinstance(receipt["artifacts"], dict) and set(receipt["artifacts"]) == set(paths),
            "MR_EVIDENCE_ARTIFACT", "Artifact list does not match the trusted gate catalog.")
    with project_root(workspace) as root:
        got, titles = get_artifacts(root, paths)
    for path, actual in got.items():
        stored = receipt["artifacts"][path]
        require(isinstance(stored, dict) and set(stored) == {"sha256", "bytes"}
                and type(stored["bytes"]) is int and actual == stored,
                "MR_EVIDENCE_ARTIFACT", f"Artifact digest or length mismatch: {path}")
    covered = set()
    for test in tests:
        gate = test["gate"]
        expect = details(gate, titles)
        require(set(test) == {*expect, "exit_code", "passed", "stdout", "stderr"}
                and encode({k: test[k] for k in expect}) == encode(expect),
                "MR_EVIDENCE_GATE", "Test metadata does not match the trusted gate catalog.")
        require(type(test["exit_code"]) is int and type(test["passed"]) is bool
                and test["passed"] == (test["exit_code"] == 0),
                "MR_EVIDENCE_GATE", "Recorded gate status is inconsistent.")
        check_log(test["stdout"])
        check_log(test["stderr"])
        if test["passed"]:
            covered.update(GATES[gate]["requirements"])
    return {"schema": SCHEMA, "verified": True, "commands_executed": 0,
            "receipt_sha256": receipt["receipt_sha256"], "artifact_count": len(paths),
            "gates_passed": sum(t["passed"] for t in tests), "gate_count": len(tests),
            "partial_evidence_for": sorted(covered), "requirements_accepted": 0}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    produce = sub.add_parser("capture", help="Run explicitly selected trusted gates in this checkout.")
    produce.add_argument("--gate", action="append", choices=sorted(GATES), required=True)
    check = sub.add_parser("verify", help="Check a JSON receipt on stdin without executing its commands.")
    check.add_argument("--workspace", type=Path, default=ROOT)
    a = p.parse_args(argv)
    try:
        if a.action == "capture":
            output = capture(a.gate)
            status = 0 if all(t["passed"] for t in output["tests"]) else 1
        else:
            raw = sys.stdin.buffer.read(MAX_RECEIPT + 1)
            require(len(raw) <= MAX_RECEIPT, "MR_EVIDENCE_LIMIT", "Receipt exceeds 2 MiB.")
            output = verify(strict_json(raw), a.workspace)
            status = 0 if output["gates_passed"] == output["gate_count"] else 1
        print(encode(output).decode())
        return status
    except (EvidenceError, InventoryError) as e:
        error = {"code": e.code, "message": str(e)}
    except subprocess.TimeoutExpired:
        error = {"code": "MR_EVIDENCE_TIMEOUT", "message": "Gate exceeded 120 seconds."}
    except OSError:
        error = {"code": "MR_EVIDENCE_IO", "message": "Cannot access a trusted gate or a verified artifact."}
    except (ValueError, UnicodeError, RecursionError, TypeError):
        error = {"code": "MR_EVIDENCE_FORMAT", "message": "Expected valid bounded evidence JSON."}
    print(encode({"verified": False, "error": error}).decode(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
