"""Every conceptual §5 command has a documented real route in the local CLI."""
import json
from pathlib import Path
import re
import subprocess
import unittest

ROOT=Path(__file__).resolve().parents[1]


class Concepts(unittest.TestCase):
    def launch(self,*argv):
        proc=subprocess.run([ROOT/"mossrail",*argv],cwd=ROOT,capture_output=True,timeout=20)
        self.assertEqual(proc.returncode,0,proc.stderr.decode())
        return proc.stdout

    def test_catalog_exactly_covers_normative_command_families(self):
        spec=(ROOT/"MOSSRAIL_SPECIFICATION.md").read_text()
        section=spec.split("## 5. CLI completa",1)[1].split("## 6.",1)[0]
        concepts=set(re.findall(r"^mossrail\s+([a-z]+)",section,re.M))
        catalog=json.loads(self.launch("tool","list"))
        direct={row["family"] for row in catalog["direct"]}
        routed={row["family"] for row in catalog["tools"]}
        self.assertEqual(concepts,direct|routed)
        self.assertFalse(direct&routed)
        self.assertEqual(28,len(concepts))
        for row in catalog["direct"]:
            self.launch(*row["entrypoint"].split()[1:],"--help")
        for row in catalog["tools"]:
            self.assertTrue((ROOT/row["documentation"]).is_file(),row)
            detail=json.loads(self.launch("tool","schema",row["name"]))
            self.assertEqual(row["mode"]=="runnable",detail["request"] is not None)


if __name__=="__main__":
    unittest.main()
