"""Read-only media specialist workbench previews backed by the real producers."""

from mossrail_document import decode

_SCENE = "fixtures/render2d/workshop.json"
_CAP = 512 * 1024


def inspect_audio(workspace, score):
    from mossrail_audio_mix import compose

    data = decode(workspace.read(score, _CAP)[0])
    report, wav = compose(data, None, workspace.path / "fixtures" / "workshop")
    return {**report, "wav_bytes": len(wav), "output_written": False}


def _frame(workspace, scene, tick):
    from mossrail_render2d import frame

    data = decode(workspace.read(scene, _CAP)[0])
    _, receipt = frame(data, workspace, tick)
    return data, receipt


def inspect_frame(workspace, scene, tick):
    data, receipt = _frame(workspace, scene, tick)
    return {**receipt, "pass_order": [stage["id"] for stage in data["passes"]]}


def inspect_graph(workspace, scene, tick):
    from mossrail_render2d_primitives import expand
    from mossrail_render2d_tiles import tile_commands

    data, receipt = _frame(workspace, scene, tick)
    textures = {key: src["path"] for key, src in data.get("sprites", {}).items()}
    for sheet in data.get("sheets", {}).values():
        textures.update({key: sheet["path"] for key in sheet["sprites"]})
    prior, edges, passes = set(), [], []
    for i, stage in enumerate(data["passes"]):
        key = stage["id"]
        refs = set()

        def add(ref, use):
            refs.add((ref, use))

        for command in stage.get("commands", ()):
            add(command["sprite"], "sprite")
            if "mask" in command:
                add(command["mask"], "mask")
        for group in stage.get("tiles", ()):
            for command in tile_commands(group["map"], tick):
                add(command["sprite"], "tile")
        for primitive in stage.get("primitives", ()):
            for command in expand(primitive["shape"], tick):
                if command["type"] == "sprite":
                    add(command["sprite"], "primitive-texture")
        if "normals" in stage:
            add(stage["normals"], "normal-map")
        for ref, use in sorted(refs):
            edges.append({"from": ref, "to": key, "use": use,
                          "kind": "render-target" if ref in prior else "texture"})
        prior.add(key)
        passes.append({"id": key, "order": i, **receipt["passes"][key]})
    return {"schema": "mossrail.render2d-graph/v1", "tick": receipt["tick"],
            "present": receipt["present"], "passes": passes, "edges": edges,
            "textures": dict(sorted(textures.items())), "resources": receipt["resources"],
            "commands": receipt["commands"], "raster_work": receipt["raster_work"],
            "dependency_scope": "Inputs of expanded frame commands; a referenced input can be culled."}


TOOLS = {
    "audio-mixer": {
        "title": "Mixer de áudio: processar buses e inspecionar a mixagem PCM",
        "handler": inspect_audio,
        "sample": {"score": "fixtures/audio-mix/score.json"},
        "schema": "mossrail.audio-mix/v1",
    },
    "cinematic-sequencer": {
        "title": "Sequenciador: inspecionar uma linha do tempo com escolha",
        "argv": ["cinematic", "render", "--sequence", "{sequence}", "--choices", "{choices}", "--skip"],
        "sample": {"sequence": "fixtures/cinematic/clareira-branches.json",
                   "choices": "fixtures/cinematic/clareira-choice.json"},
    },
    "frame-debugger": {
        "title": "Depurador de quadro: executar passes e inspecionar lotes e hashes",
        "handler": inspect_frame,
        "sample": {"scene": _SCENE, "tick": 4},
        "types": {"tick": {"min": 0, "max": 1_000_000}},
        "schema": "mossrail.render2d-report/v1",
    },
    "render-graph-viewer": {
        "title": "Grafo de renderização: inspecionar dependências por passe",
        "handler": inspect_graph,
        "sample": {"scene": _SCENE, "tick": 4},
        "types": {"tick": {"min": 0, "max": 1_000_000}},
        "schema": "mossrail.render2d-graph/v1",
    },
}
