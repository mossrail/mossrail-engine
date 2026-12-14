#!/usr/bin/env python3
"""Drive revision-bound context pages against the actual local scene CLI and native resolver."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/mossrail_context_delta.py"
LAUNCHER = ROOT / "mossrail"
USE_DISPATCHER = "--dispatcher" in sys.argv[1:]
ENGINE = Path(next((x for x in sys.argv[1:] if x != "--dispatcher"), ROOT/"build/engine")).resolve()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def get(args, status=0):
    p = subprocess.run(list(map(str, args)), capture_output=True, cwd=ROOT, timeout=20)
    assert p.returncode == status, (args, p.stdout.decode(), p.stderr.decode())
    if status:
        assert not p.stdout
        return json.loads(p.stderr)["diagnostics"][0]
    assert not p.stderr
    return json.loads(p.stdout)


def pack(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def main():
    with tempfile.TemporaryDirectory(prefix="mossrail-context-") as temp:
        work = Path(temp)
        target = work/"clareira.json"
        real = json.loads((ROOT/"demos/scene-visual/clareira.json").read_bytes())
        next(n for n in real["nodes"] if n["id"] == "Onça")["agent_uid"] = "guardia-onca"
        pack(target, real)
        baseline = digest(target)

        current = [LAUNCHER, "--workspace", work, "--engine", ENGINE]
        tool = [*current, "context"] if USE_DISPATCHER else [sys.executable, TOOL, "--workspace", work, "--engine", ENGINE]
        scene = [*tool, "summary", target.name]
        initial = get([*scene, "--expected-revision", baseline])
        assert initial["scope"]["descendants"] == {"nodes":4,"sprites":3,"tracks":2,"colliders":0,"height":1}
        assert initial["rows"][0]["id"] == "Clareira"
        assert initial["rows"][0]["children"] == 3
        branch_args = [*scene, "--expected-revision", baseline, "--parent", "Clareira", "--depth", 1, "--limit", 1]
        branch = get(branch_args)
        order = [branch["rows"][0]["stable_id"]]
        cursor = branch["next_cursor"]
        assert cursor
        while cursor:
            nxt = get([*branch_args, "--cursor", cursor])
            order += [nxt["rows"][0]["stable_id"]]
            cursor = nxt["next_cursor"]
        assert order == ["id:Batedora", "id:Fundo original", "uid:guardia-onca"]
        assert get([*branch_args, "--cursor", branch["next_cursor"], "--contains", "Onça"], 2)["code"] == "MR_CONTEXT_CURSOR"
        assert digest(target) == baseline and sorted(p.name for p in work.iterdir()) == ["clareira.json"]
        size_scene = target.stat().st_size
        assert len(json.dumps(initial)) < size_scene/30

        ops = work/"change.json"
        pack(ops, [{"op":"rename","id":"Onça","new_id":"Onça da trilha"},
                   {"op":"rename","id":"Batedora","new_id":"Guarda"},
                   {"op":"set_local","id":"Onça da trilha","local":{"position":[8,18]}},
                   {"op":"add","id":"Além","parent":"Clareira"},
                   {"op":"add","id":"Vigia","parent":"Clareira"}])
        edited = get([*current, "scene", "apply", target.name, "--expected-revision", baseline, "--ops", ops.name])
        tick = edited.get("revision", edited.get("after"))
        assert tick == digest(target)
        saved = {str(p.relative_to(work)): digest(p) for p in work.rglob("*") if p.is_file()}

        params = [*tool, "delta", target.name, "--base-revision", baseline, "--expected-revision", tick,
                  "--fields", "id,parent,local,world", "--limit", 2]
        one = get(params)
        assert one == get(params)
        assert one["journal_tip_matches"] is True and one["counts"] == {"added":3,"removed":1,"changed":1}
        assert "data:image" not in json.dumps(one)
        assert one["next_cursor"]
        two = get([*params, "--cursor", one["next_cursor"]])
        three = get([*params, "--cursor", two["next_cursor"]])
        assert [x["offset"] for x in (one,two,three)] == [0,2,4] and three["next_cursor"] is None
        listing = [*one["rows"], *two["rows"], *three["rows"]]
        assert len(set(r["stable_id"] for r in listing)) == 5
        stable = next(n for n in listing if n["stable_id"] == "uid:guardia-onca")
        assert stable["kind"] == "changed"
        assert stable["fields"]["id"] == {"before":"Onça","after":"Onça da trilha"}
        assert stable["fields"]["local"]["after"]["position"] == [8,18]
        assert stable["fields"]["world"]["after"] != stable["fields"]["world"]["before"]
        # A rename without opt-in stable identity is honestly a removal/addition.
        assert [(r["id"],r["kind"]) for r in listing if r["id"] in ("Batedora","Guarda")] == [("Batedora","removed"),("Guarda","added")]
        scope = get([*params, "--fields", "id", "--contains", "ONÇA", "--kind", "changed"])
        assert scope["rows"][0]["fields"] == {"id":{"before":"Onça","after":"Onça da trilha"}}
        assert "world" in scope["rows"][0]["changed_fields"]
        for option in (("--kind","changed"), ("--fields","local"), ("--limit","3"), ("--contains","x")):
            assert get([*params, "--cursor", one["next_cursor"], *option], 2)["code"] == "MR_CONTEXT_CURSOR"
        assert saved == {str(p.relative_to(work)): digest(p) for p in work.rglob("*") if p.is_file()}

        pack(ops, [{"op":"set_local","id":"Além","local":{"position":[7,11]}}])
        again = get([*current,"scene","apply",target.name,"--expected-revision",tick,"--ops",ops.name])
        head = again.get("revision",again.get("after"))
        assert get([*params,"--cursor",one["next_cursor"]], 3)["code"] == "MR_CONFLICT"
        assert get([*params,"--expected-revision",head,"--cursor",one["next_cursor"]], 2)["code"] == "MR_CONTEXT_CURSOR"
        assert get([*params,"--base-revision",head,"--expected-revision",head])["rows"] == []

        duplicates = work/"duplicado.json"
        data = json.loads(target.read_bytes())
        data["nodes"][0]["agent_uid"] = "guardia-onca"
        pack(duplicates,data)
        assert get([*tool,"summary",duplicates.name,"--expected-revision",digest(duplicates)],2)["code"] == "MR_CONTEXT_ID"
        alias=work/"alias.json"
        os.symlink(target.name,alias)
        assert get([*tool,"summary",alias.name,"--expected-revision",head],2)["code"] in {"MR_CONTEXT_IO","MR_PATH"}
    print("Contexto: Clareira real, hierarquia/seleção paginadas, UID preservado por rename na CLI, delta projetado/ordenado e rejeição de cursor obsoleto sem gravar.")


if __name__ == "__main__":
    main()
