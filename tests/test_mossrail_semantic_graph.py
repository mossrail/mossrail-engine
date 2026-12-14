"""Real scene and ECS fixtures; mutation and scope regressions."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_semantic_graph import project
from mossrail_project_index import IndexErrorReport
from asset_inventory import InventoryError


def wire(doc):
    return json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode()


def lookup(report, kind, name):
    return next(n for n in report["nodes"] if n["kind"] == kind and n["name"] == name)


class SemanticGraphTest(unittest.TestCase):
    def test_clareira_and_shared_game_assets(self):
        scene = (ROOT / "demos/scene-visual/clareira.json").read_bytes()
        native = ROOT / "demos/portable/ronda-neon"
        config = (native / "project.json").read_bytes()
        # Same-root siblings genuinely share the fixture's existing asset declarations.
        sources = {"clareira.json":scene, "game/project.json":config, "game/sibling.json":config}
        discovered = project(sources)
        self.assertTrue(discovered["ok"], discovered["diagnostics"])
        self.assertIn("outside-scope", {e["status"] for e in discovered["edges"]})
        assets = {f"game/{p.relative_to(native)}":("music" if p.suffix == ".mml" else "data")
                  for p in native.rglob("*") if p.is_file() and p.name != "project.json"}
        for f in sorted(assets):
            p = native / f.removeprefix("game/")
            if f.startswith(("game/sprites/","game/sfx/")):
                sources[f] = p.read_bytes()
        assets["game/orphan.png"] = "image"
        report = project(sources, asset_kinds=assets)
        self.assertTrue(report["ok"], report["diagnostics"])
        node = lookup(report, "node", "Onça")
        self.assertEqual(node["file"], "clareira.json")
        sprite = lookup(report, "sprite", "Onça")
        asset = lookup(report, "asset", "Onça")
        self.assertNotIn("data:image", json.dumps(report))
        self.assertTrue(any(e.get("target") == node["id"] and e["from"] == sprite["id"] and e["status"]=="ok"
                            for e in report["edges"]))
        self.assertTrue(any(e.get("target") == asset["id"] and e["role"] == "uses-inline-image"
                            for e in report["edges"]))
        references = [e for e in report["edges"] if e["role"] == "sprite-file"]
        self.assertEqual(sorted(e["target_file"] for e in references if e["file"]=="game/project.json"),
                         sorted(e["target_file"] for e in references if e["file"]=="game/sibling.json"))
        self.assertTrue(all(e["status"] == "ok" for e in references))
        self.assertIn("game/orphan.png",[r["file"] for r in report["unused_within_scope"]])
        self.assertEqual(report, project(dict(reversed(list(sources.items()))), asset_kinds=assets))

    def test_cycles_missing_and_incompatible(self):
        scene = {"version":1,"nodes":[{"id":"A","parent":"B"},{"id":"B","parent":"A"},{"id":"C","parent":"D"}]}
        game = {"version":1,"genre":"platformer","collision_scene":"sound.json",
                "sprites":{"test":"wall.png","absent":"gone.json"},"player":{"sprite":"test"},
                "layers":[{"sprite":"absent"}]}
        report = project({"scene.json":wire(scene),"game.json":wire(game),"sound.json":wire({"wave":"sine"})},
                         asset_kinds={"wall.png":"image"})
        self.assertFalse(report["ok"])
        statuses = {e["role"]:e["status"] for e in report["edges"] if e["status"] not in ("ok","outside-scope")}
        self.assertEqual(statuses["collision_scene"],"incompatible")
        self.assertEqual(statuses["parent"],"missing")
        self.assertEqual({e["status"] for e in report["edges"] if e["role"]=="sprite-file"},
                         {"incompatible","missing-within-scope"})
        cycle = next(d for d in report["diagnostics"] if d["code"]=="MR_SEM_CYCLE")
        self.assertEqual(cycle["cycle"][0],cycle["cycle"][-1])
        self.assertEqual(len(cycle["cycle"]),3)

    def test_native_ecs_snapshot_and_system_relationship(self):
        scene = ROOT/"fixtures/scene-graph/stage.json"
        engine = ROOT/"build/engine"
        world = json.loads(subprocess.check_output([engine,"ecs","import-scene",scene]))
        wrapper = {"version":1,"world":world,"ops":[{"op":"resolve_transforms_2d"}]}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"batch.json"
            path.write_bytes(wire(wrapper))
            executed = json.loads(subprocess.check_output([engine,"ecs","apply",path,"--summary"]))
        self.assertTrue(executed["ok"])
        report = project({"world.json":wire(wrapper)})
        system = lookup(report,"system","resolve_transforms_2d")
        self.assertTrue(report["ok"], report["diagnostics"])
        self.assertEqual({e["role"] for e in report["edges"] if e["from"]==system["id"]},
                         {"reads-component","writes-component"})
        self.assertTrue(any(e["role"]=="ecs-parent" and e["status"]=="ok" for e in report["edges"]))
        self.assertTrue(any(e["role"]=="has-component" for e in report["edges"]))
        world["types"]["Parent"]["rows"][0][1]["generation"] += 1
        report = project({"world.json":wire(wrapper)})
        self.assertTrue(any(e["role"]=="ecs-parent" and e["status"]=="missing" for e in report["edges"]))
        world["types"]["Transform2D"]["fields"]["x"] = "string"
        report = project({"world.json":wire(wrapper)})
        self.assertTrue(any(e["role"]=="reads-component" and e["status"]=="incompatible" for e in report["edges"]))

    def test_rig_resource_projection_and_dependency_cycle(self):
        workshop = ROOT / "fixtures/workshop"
        rig = json.loads((workshop/"lino.rig.json").read_bytes())
        sources = {"lino.rig.json":wire(rig)}
        for path in rig["assets"].values():
            sources[path] = (workshop/path).read_bytes()
        ready = project(sources)
        self.assertTrue(ready["ok"],ready["diagnostics"])
        self.assertEqual(lookup(ready,"resource","body")["meta"]["purpose"],"Rig sprite alias")
        a = dict(rig, extends="b.rig.json")
        b = dict(rig, extends="lino.rig.json")
        report = project({**sources,"lino.rig.json":wire(a),"b.rig.json":wire(b)})
        self.assertTrue(any(d["code"]=="MR_SEM_CYCLE" and d["role"]=="rig-extends" for d in report["diagnostics"]))

    def test_unsafe_and_malformed_input_refused(self):
        with self.assertRaises(InventoryError):
            project({"../secret.json":b'{}'})
        with self.assertRaises(IndexErrorReport):
            project({"duplicate.json":b'{"x":1,"x":2}'})
        with self.assertRaises(IndexErrorReport):
            project({"nested.json": b'{"deep":'+b'['*1300+b'0'+b']'*1300+b'}'})
        game = {"version":1,"genre":"platformer","sprites":{"unsafe":"../secret.json"}}
        report = project({"game.json":wire(game)})
        self.assertFalse(report["ok"])
        self.assertFalse(any(e.get("target_file")=="../secret.json" for e in report["edges"]))


if __name__ == "__main__":
    unittest.main()
