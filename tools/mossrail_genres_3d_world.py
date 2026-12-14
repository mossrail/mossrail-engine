"""Deterministic 3D world-template rules; the host renders/presents these as Space3D."""
from copy import deepcopy
from hashlib import sha256
import json

from mossrail_region_height import field

_DIR = {"north": (0, 1), "south": (0, -1), "east": (1, 0), "west": (-1, 0)}
_NATIVE = {word: word[0] for word in _DIR}
_SNEAK = {"sneak-" + word: word for word in _DIR}
_CHUNK = 8
_REGION = {"sea_level": -4, "amplitude": 12, "road": [[-32, 0], [32, 0]], "river_z": 27,
           "lake": {"x": -12, "z": 18, "radius": 4}, "cave_ppm": 180000}


def _demo(*actions):
    return [{"action": action} for action in actions]


def _row(name, instructions, actions, demo, sneak=False):
    return {"name": name, "help": instructions, "actions": [*_DIR, *actions], "demo": demo,
            "native_moves": {**_NATIVE, **({"sneak-" + word: value for word, value in _NATIVE.items()}
                                          if sneak else {})}}


TEMPLATES = {
    "horror": _row("Luz de Emergência",
         ["Ligue a lanterna, pegue o fusível ao norte e restaure a saída no corredor leste.",
          "A ameaça segue seu último ruído. O feixe a mantém longe enquanto houver bateria."],
         ["lamp", "take-fuse", "wait", "exit"],
         _demo("lamp", "north", "take-fuse", "east", "north", "exit")),
    "adventure": _row("Bússola da Ponte",
         ["Aceite a busca com o guia, recupere a bússola e ative o santuário antes de cruzar."],
         ["talk", "recover", "restore", "cross"],
         _demo("talk", "east", "recover", "north", "restore", "east", "cross")),
    "stealth": _row("Sinais no Pátio",
         ["Aproxime-se do rádio pela sombra usando passos silenciosos; desligue-o e retorne ao início.",
          "A ronda combina ruído, distância, direção do olhar e sombra. Três pontos de alerta encerram a tentativa."],
         [*_SNEAK, "disable-radio", "extract", "wait"],
         _demo("sneak-north", "sneak-east", "disable-radio", "sneak-west", "sneak-south", "extract"),
         sneak=True),
    "exploration": _row("Carta de Três Marcos",
         ["Mapeie a nascente, o mirante e o arco. Volte à mesa de desenho com as três observações."],
         ["observe", "return-map"],
         _demo("north", "observe", "east", "observe", "east", "observe", "west", "west", "south", "return-map")),
    "open-world": _row("Estrada dos Três Postos",
         ["Siga a estrada a leste e pesquise três regiões; volte ao primeiro posto com seu diário.",
          "Viagens cruzam chunks procedurais; cabem dois em memória e os dados retornam iguais ao revisitar."],
         ["survey", "return-journal"],
         _demo("survey", "east", "east", "survey", "east", "east", "survey",
               "west", "west", "west", "west", "return-journal"))
}
_LANDMARKS = {(0, 1): ("nascente", "água"), (1, 1): ("mirante", "altitude"),
              (2, 1): ("arco", "arquitetura")}
# Tiles with line-of-sight cover (shade is a softer cue than geometry).
_SHADOWS = {(0, 0), (0, 1), (1, 1)}
_COVERS = {(2, 0), (2, 1)}


def _need(ok, text):
    if not ok:
        raise ValueError(text)


def _distance(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _chunk(seed, rx, rz):
    key = f"{rx}:{rz}"
    samples = []
    for z in range(rz * _CHUNK, (rz + 1) * _CHUNK):
        for x in range(rx * _CHUNK, (rx + 1) * _CHUNK):
            tile = field(seed, x, z, _REGION)
            samples.append([tile["height"], tile["material"], tile["water"] is not None, tile["opening"]])
    digest = sha256(json.dumps(samples, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()
    return {"id": key, "coord": [rx, rz], "sha256": digest,
            "height_range": [min(s[0] for s in samples), max(s[0] for s in samples)],
            "water_cells": sum(s[2] for s in samples), "samples": len(samples),
            "surface": samples}


def _load(state):
    x, z = state["pos"]
    rx, rz = x // _CHUNK, z // _CHUNK
    key = f"{rx}:{rz}"
    state["chunk"] = key
    active = state["active_chunks"]
    if key in active:
        state["stream"] = {"loaded": [], "unloaded": [], "revisited": False}
        state["lru"].remove(key)
        state["lru"].append(key)
    else:
        chunk = _chunk(state["seed"], rx, rz)
        prior = state["seen_chunks"].get(key)
        if prior is not None:
            _need(prior == chunk["sha256"], "Revisited terrain no longer matches this world.")
        else:
            state["seen_chunks"][key] = chunk["sha256"]
        if len(active) >= 2:
            moved_out = state["lru"].pop(0)
            del active[moved_out]
        else:
            moved_out = None
        active[key] = chunk
        state["lru"].append(key)
        state["stream"] = {"loaded": [key], "unloaded": [moved_out] if moved_out is not None else [],
                           "revisited": prior is not None}
    tile = active[key]["surface"][(z % _CHUNK) * _CHUNK + x % _CHUNK]
    state["underfoot"] = {"height": tile[0], "material": tile[1], "water": tile[2], "cave": tile[3]}


def start(slug, seed):
    _need(type(slug) is str and slug in TEMPLATES and type(seed) is int and
          0 <= seed < 2**32, "Unknown world template or invalid unsigned seed.")
    state = {"template": slug, "seed": seed, "status": "playing", "tick": 0, "pos": [0, 0], "event": "started"}
    if slug == "horror":
        state.update(battery=8, lamp=False, fuse=False, threat=[3 + seed % 2, 4], last_noise=None)
    elif slug == "adventure":
        state.update(quest="unassigned", compass=False, bridge=False)
    elif slug == "stealth":
        state.update(alert=0, radio=True, guard=[2, 3], target_noise=None, perception=None)
    elif slug == "exploration":
        state.update(marks={}, journal_returned=False)
    else:
        state.update(active_chunks={}, lru=[], seen_chunks={}, journal={}, underfoot=None)
        _load(state)
    return state


def _move(state, direction, stride, bound):
    dx, dz = _DIR[direction]
    x, z = state["pos"]
    point = [x + dx * stride, z + dz * stride]
    _need(all(-bound <= p <= bound for p in point), "That tile is outside the playable course.")
    state["pos"] = point
    state["event"] = "moved"


def _horror(s, action):
    if action == "lamp":
        _need(s["battery"] > 0, "The lantern is drained.")
        s["lamp"] = not s["lamp"]
        s["event"] = "light-on" if s["lamp"] else "light-off"
    elif action == "take-fuse":
        _need(s["pos"] == [0, 1] and s["lamp"] and not s["fuse"], "Search the north shelf with the lamp on.")
        s["fuse"] = True
        s["event"] = "fuse-found"
    elif action == "exit":
        _need(s["pos"] == [1, 2] and s["fuse"], "The exit is locked until the fuse is in place.")
        s["status"], s["event"] = "won", "power-restored"
        return
    if action in _DIR or action == "take-fuse":
        s["last_noise"] = s["pos"][:]
    if s["lamp"]:
        s["battery"] -= 1
        if not s["battery"]:
            s["lamp"] = False
    if not s["lamp"] and s["last_noise"] is not None:
        for axis in (0, 1):
            diff = s["last_noise"][axis] - s["threat"][axis]
            if diff:
                s["threat"][axis] += 1 if diff > 0 else -1
                break
    if s["pos"] == s["threat"] and not s["lamp"]:
        s["status"], s["event"] = "lost", "caught"


def _adventure(s, action):
    if action == "talk":
        _need(s["pos"] == [0, 0] and s["quest"] == "unassigned", "Speak with the guide at the trailhead.")
        s["quest"], s["event"] = "find-compass", "quest-started"
    elif action == "recover":
        _need(s["pos"] == [1, 0] and s["quest"] == "find-compass", "The compass requires an active quest at the clearing.")
        s["compass"], s["quest"], s["event"] = True, "restore-shrine", "compass-recovered"
    elif action == "restore":
        _need(s["pos"] == [1, 1] and s["compass"] and not s["bridge"], "Bring the compass to the old shrine.")
        s["bridge"], s["quest"], s["event"] = True, "cross-bridge", "bridge-powered"
    elif action == "cross":
        _need(s["pos"] == [2, 1] and s["bridge"], "Restore the shrine before crossing the bridge.")
        s["quest"], s["status"], s["event"] = "complete", "won", "bridge-crossed"


def _stealth(s, action):
    if action == "disable-radio":
        _need(s["pos"] == [1, 1] and s["radio"], "The radio is on the shadowed ledge.")
        s["radio"], s["event"] = False, "radio-disabled"
    elif action == "extract":
        _need(s["pos"] == [0, 0] and not s["radio"], "Silence the radio and return to the entry.")
        s["status"], s["event"] = "won", "extracted"
        return
    guard = [1 + ((s["tick"] // 2 + s["seed"]) % 2), 3]
    s["guard"] = guard
    x, z = s["pos"]
    dark = (x, z) in _SHADOWS
    covered = any((x, q) in _COVERS for q in range(z + 1, guard[1]))
    visual = x == guard[0] and 0 < guard[1] - z <= 3 and not covered and not dark
    loudness = 0 if action in _SNEAK or action == "wait" else (1 if action == "disable-radio" else 3)
    audible = loudness > 0 and _distance(s["pos"], guard) <= loudness
    s["perception"] = {"visible": visual, "audible": audible, "in_shadow": dark, "noise": loudness}
    if audible:
        s["target_noise"] = s["pos"][:]
    s["alert"] = min(3, s["alert"] + (2 if visual else int(audible)))
    if s["alert"] >= 3:
        s["status"], s["event"] = "lost", "alarm"


def _exploration(s, action):
    if action == "observe":
        site = _LANDMARKS.get(tuple(s["pos"]))
        _need(site is not None and site[0] not in s["marks"], "Find an unmapped landmark first.")
        name, feature = site
        s["marks"][name] = {"pos": s["pos"][:], "feature": feature}
        s["event"] = "landmark-mapped"
    elif action == "return-map":
        _need(s["pos"] == [0, 0] and len(s["marks"]) == len(_LANDMARKS), "Complete all three surveys at the map table.")
        s["journal_returned"], s["status"], s["event"] = True, "won", "map-complete"


def _world(s, action):
    if action in _DIR:
        _load(s)
    else:
        s["stream"] = {"loaded": [], "unloaded": [], "revisited": False}
    key = s["chunk"]
    if action == "survey":
        _need(key not in s["journal"], "This region already has a field survey.")
        row = s["active_chunks"][key]
        s["journal"][key] = {"terrain_sha256": row["sha256"], "height_range": row["height_range"][:],
                             "surveyed_from": s["pos"][:]}
        s["event"] = "region-surveyed"
    elif action == "return-journal":
        _need(s["pos"] == [0, 0] and len(s["journal"]) >= 3, "Survey three regions before returning to the camp.")
        s["status"], s["event"] = "won", "journal-delivered"


def step(slug, state, cmd):
    _need(type(slug) is str and slug in TEMPLATES and type(state) is dict and
          state.get("template") == slug and state.get("status") == "playing" and
          type(state.get("tick")) is int and 0 <= state["tick"] < 128,
          "Expected an active, bounded world template state.")
    _need(type(cmd) is dict and cmd.keys() == {"action"} and type(cmd["action"]) is str
          and cmd["action"] in TEMPLATES[slug]["actions"], "Unknown world template action.")
    action = cmd["action"]
    s = deepcopy(state)
    s["tick"] += 1
    s["event"] = "waited"
    direction = _SNEAK.get(action, action)
    if direction in _DIR:
        _move(s, direction, 4 if slug == "open-world" else 1, 64 if slug == "open-world" else 4)
    handlers = {"horror": _horror, "adventure": _adventure, "stealth": _stealth,
                "exploration": _exploration, "open-world": _world}
    handlers[slug](s, action)
    return s
