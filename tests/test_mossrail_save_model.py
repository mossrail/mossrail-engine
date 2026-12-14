#!/usr/bin/env python3
"""Validate save migration, native ECS/checkpoint preservation and size bounds."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT/"build/engine"
sys.path.insert(0, str(ROOT/"tools"))
from mossrail_save_model import SaveFault, encode, identifier, state


def model():
    return {"version": 2, "profile": {"id": "local", "settings": {}, "preferences": {}},
            "worlds": {"ronda": {"entities": {}, "components": {}, "checkpoint": None}}}


class SaveModel(unittest.TestCase):
    def deny(self, data, code):
        with self.assertRaises(SaveFault) as error:
            state(data)
        self.assertEqual(error.exception.code, code)

    def test_explicit_v1_migration_stable_utf8_and_detached_copy(self):
        source = {"version": 1, "profile": {"id": "sample", "options": {"idioma": "português"}},
                  "worlds": {"estacao": {"entities": {"some/id": [{"hp": 8}]},
                                          "components": {"mossrail::Vitals": {"count": 1}}}}}
        upgraded = state(source)
        self.assertEqual(upgraded, {"version": 2, "profile": {"id": "sample", "settings": {},
                                                             "preferences": {"idioma": "português"}},
                                    "worlds": {"estacao": {"entities": {"some/id": [{"hp": 8}]},
                                                           "components": {"mossrail::Vitals": {"count": 1}},
                                                           "checkpoint": None}}})
        canonical = encode(upgraded)
        self.assertIn("português".encode("utf-8"),canonical)
        self.assertEqual(canonical,encode(source))
        self.assertEqual(canonical,encode(json.loads(canonical)))
        source["worlds"]["estacao"]["entities"]["some/id"][0]["hp"]=0
        self.assertEqual(upgraded["worlds"]["estacao"]["entities"]["some/id"][0]["hp"],8)
        self.assertNotEqual(encode(source), canonical)

    def test_native_ecs_and_checkpoint_remain_exact_typed_json(self):
        with tempfile.TemporaryDirectory(prefix="mossrail-save-model-") as temp:
            temp=Path(temp)
            demo=ROOT/"demos/portable/ronda-neon"
            p=subprocess.run([str(ENGINE),"--project",str(demo/"project.json"),"--input",str(demo/"input.json"),
                              "--frames","24","--headless","1","--ecs","1","--out",str(temp/"output"),
                              "--save-root",str(temp/"slots"),"--save-slot","native"],
                             cwd=ROOT,capture_output=True,text=True,timeout=30)
            self.assertEqual(p.returncode,0,p.stderr)
            ecs=json.loads((temp/"output/world.ecs.json").read_bytes())
            checkpoint=json.loads((temp/"slots/native.save.json").read_bytes())
        document=model()
        document["worlds"]["ronda"]={"entities":{"slots":ecs["slots"],"version":ecs["version"]},
                                    "components":{"types":ecs["types"]},"checkpoint":checkpoint}
        result=json.loads(encode(document))["worlds"]["ronda"]
        self.assertEqual(result["entities"]["slots"],ecs["slots"])
        self.assertEqual(result["components"]["types"],ecs["types"])
        self.assertEqual(result["checkpoint"],checkpoint)
        document["worlds"]["ronda"]["checkpoint"]["max_unsigned_engine_id"]=(1<<64)-1
        self.assertEqual(json.loads(encode(document))["worlds"]["ronda"]["checkpoint"]["max_unsigned_engine_id"],(1<<64)-1)

    def test_version_structure_path_and_scalar_denials(self):
        for value in ("..","a/b","demo.json","name space","Á","",True,None):
            self.assertFalse(identifier(value))
        self.assertTrue(identifier("save_One-2"))
        self.deny({**model(),"version":10},"MR_SAVE_VERSION")
        self.deny({**model(),"version":True},"MR_SAVE_SCHEMA")
        v=model()
        v["worlds"]["../bad"]=v["worlds"]["ronda"]
        self.deny(v,"MR_SAVE_SCHEMA")
        for value in (float("nan"),float("inf"),"\ud800","\x00",(1,2),1<<64,-(1<<63)-1):
            v=model()
            v["profile"]["settings"]["bad"]=value
            self.deny(v,"MR_SAVE_SCHEMA")

    def test_recursive_and_encoded_limits(self):
        v=model()
        cycle=[]
        cycle.append(cycle)
        v["profile"]["settings"]["cycle"]=cycle
        self.deny(v,"MR_SAVE_LIMIT")
        v=model()
        v["profile"]["settings"]["array"]=[None]*4097
        self.deny(v,"MR_SAVE_LIMIT")
        v=model()
        # Escaped tabs cost one byte as text but two in canonical JSON.
        v["profile"]["settings"]["tabs"]=["\t"*(128*1024)]*17
        self.deny(v,"MR_SAVE_LIMIT")


if __name__ == "__main__":
    if len(sys.argv)>1 and not sys.argv[1].startswith("-") and Path(sys.argv[1]).is_file():
        ENGINE=Path(sys.argv.pop(1)).resolve()
    unittest.main()
