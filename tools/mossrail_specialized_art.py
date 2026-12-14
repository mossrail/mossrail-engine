"""Fixed, executable specialized authoring recipes and observed report projections."""
from mossrail_document import Fault

MATERIAL = "fixtures/shader-materials/surface.json"
MATERIAL_SCHEMA = "mossrail.material-report/v1"

TOOLS = {
    "animation-editor": {
        "title": "Amostragem de perfil editável de animação 2D",
        "backend": "engine",
        "argv": ["animation-2d", "sample", "{profile}", "--rig", "{rig}"],
        "sample": {"profile": "fixtures/animation2d/harpia.json",
                   "rig": "demos/studio/harpia-mesh.rig.json"},
        "schema": "mossrail.animation-2d/v1",
    },
    "animation-graph": {
        "title": "Grafo de animação 3D com pose, skinning e stream",
        "argv": ["animation3d", "run", "--plan", "{plan}"],
        "sample": {"plan": "fixtures/anim3d-flow/workshop.json"},
        "schema": "mossrail.anim3d-flow-report/v1",
    },
    "shader": {
        "title": "Compilação GLSL dupla e preservação da revisão após falha",
        "argv": ["material", "build", "--recipe", "{recipe}", "--reload", "{candidate}"],
        "sample": {"recipe": MATERIAL, "candidate": "fixtures/shader-materials/surface-broken.json"},
        "schema": MATERIAL_SCHEMA,
    },
    "material": {
        "title": "Material por instância, prévia RGBA e atualização",
        "argv": ["material", "build", "--recipe", "{recipe}", "--reload", "{candidate}"],
        "sample": {"recipe": MATERIAL, "candidate": "fixtures/shader-materials/surface-edit.json"},
        "schema": MATERIAL_SCHEMA,
    },
    "vfx": {
        "title": "Grafo de partículas e estatísticas de simulação",
        "argv": ["vfx", "run", "--graph", "{graph}"],
        "sample": {"graph": "fixtures/vfx-graph/impact.json"},
        "schema": "mossrail.vfx-report/v1",
    },
}


def observations(tool, report):
    """Project measurements already present in a completed backend report."""
    if (tool not in TOOLS or type(report) is not dict
            or report.get("schema") != TOOLS[tool]["schema"]):
        raise Fault("MR_SPECIALIZED_ART_REPORT", "Unexpected specialized art backend report.")
    try:
        if tool == "animation-editor":
            frames = report["frames"]
            if report["ok"] is not True or not frames:
                raise ValueError()
            return {"sampled_frames": len(frames),
                    "states": sorted({r["motion"]["state"] for r in frames}),
                    "transition_frames": sum(r["motion"]["transition"] is not None for r in frames),
                    "cue_events": sum(len(r["events"]) for r in frames)}
        if tool == "animation-graph":
            flags = report["validation"]
            checks = {k: flags[k] is True for k in ("native_pose", "native_skin", "stream_roundtrip")}
            if not all(checks.values()) or not report["frames"]:
                raise ValueError()
            return {"sampled_frames": len(report["frames"]), **checks}
        if tool in ("shader", "material"):
            active = report["active"]
            targets = {}
            for key in ("desktop", "gles"):
                instances = active["targets"][key]["instances"]
                if not instances:
                    raise ValueError()
                targets[key] = {name: record["rgba"] for name, record in sorted(instances.items())}
            reloads = [{"accepted": row["accepted"], "revision": row["revision"],
                        "diagnostic": (row["diagnostic"] or {}).get("code")}
                       for row in report["history"]]
            return {"revision": report["revision"], "targets_rgba": targets, "reloads": reloads}
        return {"sampled_frames": len(report["frames"]),
                **{k: report["totals"][k] for k in ("spawned", "collisions", "dropped", "peak_live")}}
    except (KeyError, TypeError, ValueError, AttributeError):
        raise Fault("MR_SPECIALIZED_ART_REPORT", "Incomplete specialized art backend evidence.") from None
