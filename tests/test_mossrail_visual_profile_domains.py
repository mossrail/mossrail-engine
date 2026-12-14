"""The profile dispatcher binds real rendering parameters and an actual GLSL link."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]

def constant(values):
    return {"inputs":{},"subgraphs":{},"outputs":dict(zip(values,values)),
            "nodes":[{"id":key,"op":"const","value":value} for key,value in values.items()]}


class ProfileDomains(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))

    def profile(self,domain,graph,bindings=None,scene=None):
        body={"schema":"mossrail.visual-profile/v1","domain":domain,"graph":graph,
              "samples":[{"time_ms":0,"bindings":bindings or {}}],"scene":scene,"target":None}
        p=self.root/"test.json"
        p.write_text(json.dumps(body))
        output=subprocess.check_output([ROOT/"mossrail","--workspace",self.root,"visual-script","profile",
                                        "--plan","test.json"],timeout=30)
        return json.loads(output)["artifact"]

    def test_actual_staged_material_and_typed_effects_and_behavior(self):
        scene=self.root/"approved.scene.json"
        scene.write_bytes((ROOT/"demos/scene-visual/clareira.json").read_bytes())
        source=scene.read_bytes()
        vals={"strength_ppm":500000,"saturation_pct":80,"contrast_pct":115,"r":220,"g":240,"b":255}
        result=self.profile("material",constant(vals),scene=scene.name)
        self.assertGreater(result["preview"]["changed_pixels"],0)
        self.assertEqual(result["rules"]["light_rgb"],[220,240,255])
        self.assertEqual(scene.read_bytes(),source)
        fx=self.profile("vfx",constant({"x":86,"y":120,"light":True,"radius":60,"power":.9,
                                       "r":255,"g":220,"b":120,"particles":True,"rate":25,
                                       "audio":False,"midi":57,"level":.2}))
        self.assertEqual(fx["editor_effects"]["anchor"],[86,120])
        self.assertTrue(fx["editor_effects"]["particles"])
        result=self.profile("behavior",constant({"enabled":False,"intent":2,"priority":50}))
        self.assertEqual(result["intent"],"idle")

    def test_generated_uv_shader_sources_actually_link(self):
        graph={"inputs":{"uv_x":"number","uv_y":"number"},"subgraphs":{},
               "nodes":[{"id":"ux","op":"input","name":"uv_x"},{"id":"uy","op":"input","name":"uv_y"},
                        {"id":"blend","op":"mul","args":["ux","uy"]},{"id":"one","op":"const","value":1}],
               "outputs":{"r":"ux","g":"uy","b":"blend","a":"one"}}
        r=self.profile("shader",graph,bindings={"uv_x":.5,"uv_y":.25})
        self.assertIn("#version 300 es",r["sources"]["fragment"])
        self.assertIn("void main",r["sources"]["vertex"])
        self.assertTrue(r["check"]["ok"])


if __name__=="__main__":
    unittest.main()
