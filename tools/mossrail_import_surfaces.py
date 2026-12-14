"""Static, typed inventory of selected Mossrail imported-data entry points.

No importer is loaded or invoked. Fixture references describe repository test
coverage, not results of running tests or a certification of all importers.
"""
from dataclasses import dataclass
from typing import Literal

SCHEMA = "mossrail.import-surfaces/v1"
KIB = 1024
MIB = 1024 * KIB
Execution = Literal["none", "declarative-interpreter", "sandboxed-wasm-guest", "written-not-run"]
Authority = Literal["none", "local-ui-only", "host-selected-output", "host-policy-and-revision"]
Coverage = Literal["boundary-fixtures", "functional-fixtures", "legacy-unverified"]
Pin = Literal["none", "reported-digest", "expected-revision", "pinned-source",
              "consistency-only", "managed-approval"]
Domain = Literal["context", "editor", "collaboration", "web-package", "native"]


@dataclass(frozen=True)
class Entrypoint:
    entry: str
    source: str
    anchor: str


@dataclass(frozen=True)
class Limit:
    field: str
    maximum: int
    unit: Literal["bytes", "rows", "nodes", "lines", "steps", "levels", "pixels", "triangles"]


@dataclass(frozen=True)
class Surface:
    id: str
    domain: Domain
    format: str
    entrypoints: tuple[Entrypoint, ...]
    execution: Execution
    authority: Authority
    pin: Pin
    limits: tuple[Limit, ...]
    coverage: Coverage
    fixtures: tuple[str, ...]
    qualification: str


def point(entry, source, anchor):
    return Entrypoint(entry, source, anchor)


def cap(field, maximum, unit="bytes"):
    return Limit(field, maximum, unit)


SURFACES = (
    Surface("context-import-audit", "context", "UTF-8 Markdown/text",
        (point("context gather: import-audit", "tools/mossrail_context_gather.py", 'verb=="import-audit"'),
         point("text envelope", "tools/mossrail_import_boundary.py", "def envelope(")),
        "none", "none", "reported-digest",
        (cap("plan", 64*KIB), cap("source", 256*KIB), cap("bundle", 64*KIB),
         cap("explicit excerpt", 16*KIB), cap("explicit excerpt lines", 60, "lines")),
        "boundary-fixtures", ("tests/test_mossrail_import_boundary.py",),
        "Heuristic cues are not a classifier; audit does not echo the source. Optional direct envelope excerpts are explicitly untrusted."),
    Surface("context-typed-import-audit", "context", "Explicit text, JSON, PNG or portable HTML kind",
        (point("context gather: typed import-audit", "tools/mossrail_context_gather.py", "typed_envelope(raw,kind)"),
         point("Typed metadata-only envelope", "tools/mossrail_import_boundary.py", "def typed_envelope(")),
        "none", "none", "reported-digest",
        (cap("plan", 64*KIB), cap("text or JSON", 256*KIB), cap("PNG or HTML wrapper", 8*MIB),
         cap("JSON nesting", 48, "levels"), cap("JSON values", 65536, "rows"),
         cap("PNG chunks", 4096, "rows"), cap("PNG pixel count", 64*MIB, "pixels")),
        "boundary-fixtures", ("tests/test_mossrail_typed_import_boundary.py",),
        "File extension must match the requested kind; projected metadata only. No PNG decode or WASM compilation occurs on this context route."),
    Surface("context-pinned-doc", "context", "Indexed Markdown/text",
        (point("context gather: doc", "tools/mossrail_context_gather.py", "def docs("),),
        "none", "none", "pinned-source",
        (cap("plan", 64*KIB), cap("document", 512*KIB), cap("excerpt lines", 60, "lines")),
        "boundary-fixtures", ("tests/test_import_context_consumers_boundary.py", "tests/test_mossrail_context_gather.py",),
        "Trusted documentation index pins bytes, not authority of statements in the document. File provenance is not an execution grant."),
    Surface("context-diagnostics", "context", "Bounded UTF-8 JSON lines",
        (point("context gather: diagnostics", "tools/mossrail_context_gather.py", "def diagnostics("),),
        "none", "none", "reported-digest",
        (cap("log", 256*KIB), cap("nonempty line position", 4096, "lines"), cap("reported groups", 100, "rows")),
        "boundary-fixtures", ("tests/test_import_context_consumers_boundary.py", "tests/test_mossrail_context_gather.py",),
        "Groups allowlisted diagnostic code/severity; drops message/detail contents rather than interpreting them."),
    Surface("editor-scene", "editor", "Scene graph v1 JSON",
        (point("Import scene file", "tools/scene-editor.html", "$('file').addEventListener('change'"),
         point("Import editable prefab branch", "tools/scene-editor.html", "$('prefab-file').onchange=")),
        "none", "local-ui-only", "none", (cap("scene or branch file", 8*MIB),),
        "boundary-fixtures", ("tests/test_editor_scene_import_inert.cjs", "tests/scene_editor.cjs",
                              "tests/test_editor_scene_authoring.py",
                                "tests/test_editor_prefab_plan.cjs"),
        "Scene-picker boundary fixture checks inert labels and unknown fields, edits, export and rejected reads; separate prefab fixtures are functional. Uses browser JSON.parse; no duplicate-key or host write claim."),
    Surface("editor-art", "editor", "Map JSON and PNG",
        (point("Import authored map", "tools/scene-editor.html", "$('map-file').onchange="),
         point("Import PNG sheet", "tools/scene-editor.html", "$('png-file').onchange=")),
        "none", "local-ui-only", "none",
        (cap("map file", 128000), cap("PNG file", 3000000), cap("frame width or height", 2048, "pixels")),
        "functional-fixtures", ("tests/test_editor_scene_authoring.py", "tests/test_mossrail_editor_scene_terrain.cjs"),
        "Uses map/PNG validation and browser image decoding; no guarantee about unrelated image formats or decoders."),
    Surface("editor-collab-handoff", "editor", "Scene and edit-result JSON",
        (point("Editor handoff scene/receipt picker", "tools/editor-collab-handoff.js", "const MAX_SCENE="),),
        "none", "local-ui-only", "expected-revision",
        (cap("scene", 8*MIB), cap("receipt", 128*KIB), cap("nodes", 16384, "nodes"), cap("queued operations", 32, "rows")),
        "boundary-fixtures", ("tests/test_editor_collab_handoff.cjs", "tests/test_mossrail_collab_handoff.py"),
        "A pinned draft and an imported result are local review data, not an authenticated host action."),
    Surface("editor-collab-review", "editor", "Git review, scene transaction, approval and merge-plan JSON",
        (point("Collaboration report inspector", "tools/editor-collab-review.js", "async function inspect("),),
        "none", "none", "consistency-only",
        (cap("report", 512*KIB), cap("optional witness each", 8*MIB)),
        "boundary-fixtures", ("tests/test_editor_collab_review.cjs", "tests/test_editor_approval_review.cjs",
                              "tests/test_editor_collab_merge.cjs"),
        "Checks report format and optional witness consistency, displays text; digests never authenticate actor or grant permission."),
    Surface("editor-game-view", "editor", "One encoded WASM payload extracted from portable HTML",
        (point("Game View upload", "tools/scene-editor.html", "async function load(file)"),
         point("Trusted player template in sandboxed iframe", "tools/scene-editor.html", "sandbox:'allow-scripts'")),
        "sandboxed-wasm-guest", "none", "reported-digest",
        (cap("HTML wrapper", 2*MIB), cap("encoded guest", 2*MIB)),
        "boundary-fixtures", ("tests/test_editor_game_view.cjs", "tests/test_editor_import_boundary.cjs"),
        "Imported wrapper markup and scripts are not run; source SHA-256 is reported as unauthenticated. Guest compilation and trusted-player instantiation are real execution, not a provenance or native resource-limit guarantee."),
    Surface("collab-handoff", "collaboration", "Editor edit request v1 JSON",
        (point("mossrail_collab_handoff.py REQUEST", "tools/mossrail_collab_handoff.py", "def read_request_payload("),),
        "none", "host-policy-and-revision", "managed-approval",
        (cap("request", 512*KIB), cap("scene operations", 256, "rows")),
        "boundary-fixtures", ("tests/test_mossrail_collab_handoff.py",),
        "Default dry-run. Only explicit host commit through managed ACL, expected revision and applicable trusted approval can write; input cannot select actor or include authority."),
    Surface("collab-live", "collaboration", "Same-origin loopback scene action JSON",
        (point("POST /api/scene", "tools/mossrail_collab_live_http.py", 'API = b"/api/scene"'),
         point("Managed scene dispatch", "tools/mossrail_collab_live.py", "def requested(")),
        "none", "host-policy-and-revision", "expected-revision",
        (cap("HTTP headers", 8192), cap("request body", 128*KIB), cap("result", 512*KIB), cap("scene positions per apply", 32, "rows")),
        "boundary-fixtures", ("tests/test_mossrail_collab_live.py", "tests/test_mossrail_collab_live_auth.py",
                              "tests/test_editor_collab_live.cjs"),
        "Host-selected scene and token-to-actor binding; allowed action is inspect or bounded position edit, not imported authority or arbitrary command."),
    Surface("collab-approval-request", "collaboration", "Exact destructive edit/revert parameters",
        (point("Trusted-host review and optional issue", "tools/mossrail_approval_operator.py", "def operate("),
         point("Existing handoff file reader", "tools/mossrail_collab_handoff.py", "def read_request_payload(")),
        "none", "host-policy-and-revision", "managed-approval",
        (cap("request file reader", 512*KIB), cap("scene operations", 256, "rows")),
        "boundary-fixtures", ("tests/test_mossrail_approval_operator.py", "tests/test_mossrail_managed_approvals.py"),
        "Review cannot issue or execute. Issuance checks freshly recomputed host-approved digest and external key/inbox; caller-supplied approval content has no authority."),
    Surface("web-package-scene-zip", "web-package", "Canonical Mossrail scene ZIP",
        (point("Verify or extract scene bundle", "tools/scene_bundle_verify.py", "def process("),),
        "none", "host-selected-output", "consistency-only",
        (cap("archive", 140*MIB), cap("manifest", 2*MIB), cap("central directory", 5*MIB),
         cap("file member", 64*MIB), cap("unpacked bytes", 128*MIB), cap("asset members", 1024, "rows")),
        "boundary-fixtures", ("tests/scene_bundle_verify.py",),
        "Checks ZIP structure and manifest digests; optional extraction to an explicitly supplied new directory. Matching bundle hashes are not publisher authentication."),
    Surface("web-package-visual-script", "web-package", "Portable player identity, WASM and visual graph JSON",
        (point("package_visual_script.py", "tools/portable_runtime/package_visual_script.py", "def verified_wasm("),),
        "written-not-run", "host-selected-output", "consistency-only",
        (cap("portable input HTML", 12*MIB), cap("visual graph JSON", 256*KIB)),
        "boundary-fixtures", ("tests/test_import_web_visual_script_boundary.py", "tests/test_mossrail_visual_script.py", "tests/test_mossrail_visual_script_browser.cjs"),
        "Extracts one WASM payload and checks identity-file digests, re-embeds with reviewed host JS. The generated build may run the guest; local identity data is not a signature."),
    Surface("native-scene-graph", "native", "Scene graph v1 JSON",
        (point("engine scene-graph resolve FILE", "core/scene_graph.cpp", "Json resolveDocument("),
         point("Optional managed bounded runner", "tools/mossrail_bounded_engine.py", "def prepare_scene(")),
        "none", "none", "pinned-source",
        (cap("direct native scene", 8*MIB), cap("direct native nodes", 16384, "nodes"),
         cap("bounded runner scene", MIB), cap("bounded runner nodes", 4096, "nodes")),
        "boundary-fixtures", ("tests/test_mossrail_bounded_engine.py", "tests/test_mossrail_bounded_preview.py",
                              "tests/test_mossrail_managed_native.py"),
        "Pin applies only to the staged static engine in the configured managed bounded runner; direct CLI does not enforce that isolation."),
    Surface("native-art-png", "native", "PNG and bounded JSON import settings",
        (point("engine asset import", "cli/author.cpp", 'group=="asset" && action=="import"'),
         point("Native PNG decoder", "author/png.cpp", "Image decodePng("),
         point("Native asset byte reader limit", "author/io.hpp", "cap = 64 * 1024 * 1024"),
         point("Faithful asset import", "author/faithful.cpp", "Json importFaithful(")),
        "none", "host-selected-output", "reported-digest",
        (cap("settings text", 8*MIB), cap("source PNG", 64*MIB), cap("inflated PNG data", 72*MIB),
         cap("PNG header width or height", 16384, "pixels"), cap("faithful frames", 128, "rows")),
        "boundary-fixtures", ("tests/test_import_native_png_boundary.py", "tests/authoring.py",),
        "PNG decompression and asset graph decoding are native trusted code, not an execution grant; legacy author CLI is not proven managed-sandboxed."),
    Surface("native-art-gltf", "native", "glTF/GLB static mesh data",
        (point("engine mesh import", "cli/main.cpp", 'if (command=="mesh")'),
         point("Static mesh parser and importer", "author/gltf_import.cpp", "Json importGltf(")),
        "none", "host-selected-output", "none",
        (cap("input envelope", 17*MIB + KIB), cap("JSON member", MIB),
         cap("combined buffers", 16*MIB), cap("texture source each", 512*KIB), cap("triangles", 384, "triangles")),
        "boundary-fixtures", ("tests/test_import_native_gltf_boundary.py", "tests/gltf_import.py", "tests/gltf_texture.py"),
        "Static data subset and vetted dependency paths are source controls; not a coverage claim for other 3D formats or arbitrary native execution isolation."),
    Surface("native-visual-graph", "native", "Typed visual gameplay graph JSON",
        (point("engine --project/--validate --visual-graph", "cli/main.cpp", '"--visual-graph"'),
         point("Native graph loader", "game/visual_graph.cpp", "Graph load(")),
        "declarative-interpreter", "none", "none",
        (cap("graph file", 256*KIB), cap("JSON depth", 64, "levels"), cap("dispatch steps", 10000, "steps")),
        "boundary-fixtures", ("tests/test_import_native_visual_boundary.py", "tests/test_visual_graph_native.py", "tests/test_native_visual_graph_integration.py"),
        "Allowlisted graph logic performs real runtime effects inside the engine. No claim of an OS-level sandbox for this direct CLI."),
    Surface("native-project-manifest", "native", "mossrail.toml v1 and typed project JSON/TOML",
        (point("engine --project or --validate manifest", "parsers/project_manifest.cpp", "Source openManifest("),
         point("Native project parser", "parsers/project.cpp", "Project loadProject("),
         point("Separate project integrity CLI", "tools/mossrail_project_kit.py", "def check(")),
        "declarative-interpreter", "none", "none",
        (cap("manifest", 16*KIB), cap("project text", 8*MIB), cap("JSON nesting", 64, "levels")),
        "boundary-fixtures", ("tests/native_project_manifest.py", "tests/test_mossrail_project_kit.py"),
        "Manifest loader checks strict paths; standalone project check can verify project lock. Native run does not automatically verify that lock."),
    Surface("native-project-legacy", "native", "Legacy direct project JSON/TOML and directory fallback",
        (point("engine --project/--validate legacy entry", "parsers/project_manifest.cpp", "Source resolve("),
         point("Legacy project dependency", "parsers/project.cpp", "Path asset("),
         point("Bounded text loader", "parsers/data.cpp", "std::string readText(")),
        "declarative-interpreter", "none", "none",
        (cap("project text", 8*MIB), cap("JSON nesting", 64, "levels")),
        "boundary-fixtures", ("tests/native_project_manifest.py", "tests/test_import_legacy_project_boundary.py"),
        "Implicit entries and imported asset paths require regular unaliased files under the selected root. The explicitly selected legacy entry is a caller input. No native pin, concurrent filesystem isolation, or inherited managed sandbox."),
)


def catalog():
    """Fresh JSON-style report of the known source-level boundary catalog."""
    return {
        "schema": SCHEMA, "scope": "source-inventory-not-global-certification",
        "surfaces": [{
            "id": row.id, "domain": row.domain, "format": row.format,
            "entrypoints": [{"entry": e.entry, "source": e.source, "anchor": e.anchor} for e in row.entrypoints],
            "execution": row.execution,
            "may_run_imported_code": row.execution == "sandboxed-wasm-guest",
            "may_authorize": False,
            "authority": row.authority, "pin": row.pin,
            "limits": [{"field": limit.field, "maximum": limit.maximum, "unit": limit.unit} for limit in row.limits],
            "coverage": row.coverage, "fixtures": list(row.fixtures), "qualification": row.qualification,
        } for row in SURFACES],
    }
