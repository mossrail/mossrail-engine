#!/usr/bin/env python3
"""Fixed tool CLI routes: bounded native evidence, precise handoffs, no writes."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(os.environ.get("MOSSRAIL_ENGINE",ROOT/"build/engine"))
CLI = ROOT/"mossrail"


class ToolCLI(unittest.TestCase):
    def setUp(self):
        self.workspace = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="mossrail-tool-cli-")))
        self.req = self.workspace/"request.json"

    def snapshot(self):
        return {p.relative_to(self.workspace): (("symlink",p.readlink()) if p.is_symlink()
                                                else ("file",p.read_bytes()) if p.is_file()
                                                else ("directory",None))
                for p in self.workspace.rglob("*")}

    def command(self,*args,deny=None):
        prior = self.snapshot()
        result = subprocess.run([CLI,"--workspace",self.workspace,"--engine",ENGINE,"tool",*args],
                                capture_output=True,timeout=12)
        self.assertEqual(self.snapshot(),prior)
        if deny:
            self.assertNotEqual(result.returncode,0,result.stdout)
            self.assertFalse(result.stdout)
            self.assertEqual(json.loads(result.stderr)["diagnostics"][0]["code"],deny)
            return json.loads(result.stderr)["diagnostics"][0]
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertFalse(result.stderr)
        return json.loads(result.stdout)

    def run_tool(self,name,request,deny=None):
        self.req.write_text(json.dumps(request),encoding="utf-8")
        row = self.command("run",name,"--request",self.req.name,deny=deny)
        if deny:
            return row
        self.assertEqual(row["schema"],"mossrail.tool-result/v1")
        self.assertEqual(row["tool"],name)
        return row["result"]

    def write(self,name,body):
        (self.workspace/name).write_text(json.dumps(body),encoding="utf-8")
        return name

    def test_catalog_covers_families_and_distinguishes_designated_artifact_commands(self):
        catalog = self.command("list")
        self.assertEqual(catalog["schema"],"mossrail.tool-catalog/v1")
        rows = {row["name"]:row for row in catalog["tools"]}
        self.assertEqual(len(rows),len(catalog["tools"]))
        self.assertEqual(set(row["family"] for row in rows.values()),{
            "asset","material","shader","animation","physics","audio","ui","input","terrain","navigation",
            "script","entity","component","test","simulate","capture","profile","build","export","package"
        })
        self.assertTrue(all((ROOT/row["documentation"]).is_file() for row in rows.values()))
        for name in ("build.cycle","export.replay","package.portable"):
            detail = self.command("schema",name)
            self.assertEqual(detail["mode"],"delegate")
            self.assertEqual(detail["effects"],"explicit-local-write")
            self.assertIsNone(detail["request"])
            fault = self.run_tool(name,{},deny="MR_TOOL_DELEGATE")
            self.assertEqual(fault["entrypoint"],detail["entrypoint"])

    def test_native_navigation_physics_and_animation_results(self):
        grid = self.write("grid.json",{"grid":["...",".#.","..."],"start":[0,0],"goal":[2,2]})
        route = self.run_tool("navigation.path",{"path":grid})
        self.assertTrue(route["found"])
        self.assertEqual((route["cost"],route["cells"][0],route["cells"][-1]),(4000,[0,0],[2,2]))
        model = self.write("query.json",{"colliders":[{"id":1,"box":[0,0,4,4]}],
                                         "queries":[{"type":"overlap","box":[1,1,1,1]}]})
        self.assertEqual(self.run_tool("physics.query",{"path":model})["results"],[[1]])
        clip = self.workspace/"arm.json"
        shutil.copyfile(ROOT/"demos/pose3d/arm.json",clip)
        pose = self.run_tool("animation.pose.inspect",{"path":clip.name,"time":.5})
        self.assertEqual(pose["samples"][0]["time"],.5)

    def test_scene_components_and_ui_dependencies_use_checked_workspace_reads(self):
        scene = self.write("scene.json",{"version":1,"nodes":[{"id":"Root","collider2d":{
            "box":[0,0,2,3],"layer":1,"mask":1}}]})
        self.assertEqual(self.run_tool("entity.scene.inspect",{"path":scene})["colliders2d"],1)
        result = self.run_tool("component.scene.query",{"path":scene,"has":"collider2d"})
        self.assertEqual(result["total"],1)
        self.assertEqual(result["rows"][0]["collider2d"]["box"],[0,0,2,3])
        shutil.copytree(ROOT/"fixtures/workshop",self.workspace/"workshop")
        ui = {"path":"workshop/courier.interface.json","size":[320,180],"view":"title"}
        self.assertEqual(self.run_tool("ui.inspect",ui)["viewport"],[320,180])
        (self.workspace/"workshop/letras.png").unlink()
        (self.workspace/"workshop/letras.png").symlink_to(ROOT/"fixtures/workshop/letras.png")
        self.run_tool("ui.inspect",ui,deny="MR_PATH")

    def test_png_input_material_and_unknown_fields_are_explicit(self):
        picture = self.workspace/"letters.png"
        shutil.copyfile(ROOT/"demos/studio/art/letras.png",picture)
        png = self.run_tool("asset.png.inspect",{"path":picture.name})
        self.assertEqual(png["kind"],"png")
        self.assertEqual(png["authority"],"none")
        script = self.write("inputs.json",{"events":[{"frame":0,"keys":["right"]},{"frame":5,"keys":[]}]})
        self.assertEqual(self.run_tool("input.script.validate",{"path":script}),{"event_count":2,"last_frame":5})
        outputs = {"strength_ppm":123,"saturation_pct":125,"contrast_pct":100,"r":240,"g":230,"b":220}
        self.assertEqual(self.run_tool("material.grade.validate",{"outputs":outputs})["light_rgb"],[240,230,220])
        self.run_tool("material.grade.validate",{"outputs":outputs,"override":True},deny="MR_TOOL_SCHEMA")
        self.run_tool("asset.png.inspect",{"path":str(picture)},deny="MR_PATH")
        self.command("schema","not.a.tool",deny="MR_TOOL_UNKNOWN")


if __name__ == "__main__":
    unittest.main()
