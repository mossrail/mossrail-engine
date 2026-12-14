"""Exercise the live integrated CLI: code, docs, native scene graph, and change watching."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "mossrail"

class IntegratedSemantic(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.ws = Path(self.temp.name)
        self.put("src/game.cpp", "int friction() { return 1; }\nint step() { return friction(); }\n")
        self.put("docs/play.md", "---\ntitle: Caderno do motor\npurpose: diagnosticar movimento\n---\n# Controle\nUse [o código](../src/game.cpp).\n\n## Passo\n")
        self.put("docs/links.md", "# Links\n[passo](play.md#passo)\n[inválido](play.md#ausente)\n")
        self.put("level.json", json.dumps({"version":1,"nodes":[{"id":"Chão"},{"id":"Avatar","parent":"Chão"}]}))
        self.put("assets/unused.png", "place-holder bytes for metadata only")
        self.sources = ["--source","src","--source","docs","--source","level.json", "--asset","assets/unused.png"]

    def put(self, path, data):
        f = self.ws/path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(data, encoding="utf-8")
        return f

    def argv(self, *args):
        return [str(CLI),"--workspace",str(self.ws),"context","semantic",*self.sources,*args]

    def query(self, *args):
        reply = subprocess.run(self.argv(*args),check=True,capture_output=True,text=True, timeout=8)
        self.assertLessEqual(len(reply.stdout.encode()), 16000)
        return json.loads(reply.stdout)

    def test_linked_facets_and_scoped_diagnostics(self):
        c = self.query("--kind","function","--contains","step","--role","call")
        self.assertEqual(c["total"], 1)
        self.assertEqual(c["rows"][0]["line"], 2)
        self.assertEqual(c["rows"][0]["references"][0]["resolution"], "resolved")
        feature = self.query("--kind","document","--purpose","diagnosticar","--property","purpose")
        self.assertEqual(feature["rows"][0]["name"], "Caderno do motor")
        link = self.query("--role","doc-link","--target","docs/play.md")["rows"][0]["references"]
        self.assertTrue(any(e["status"]=="ok" and e["target_anchor"]=="passo" for e in link))
        doc_issues = self.query("--diagnostics")["rows"]
        self.assertTrue(any(d["code"]=="MR_SEMANTIC_DOC_ANCHOR" for d in doc_issues))
        actor = self.query("--kind","node","--role","parent")["rows"][0]
        self.assertEqual(actor["references"][0]["pointer"], "/nodes/1/parent")
        unused = self.query("--kind","asset","--usage","unused-within-scope")["rows"]
        self.assertEqual([x["file"] for x in unused],["assets/unused.png"])

    def test_revision_pages_watch_noop_and_filesystem_changes(self):
        first = self.query("--limit","1","--max-bytes","1024")
        revision = first["revision"]
        second = self.query("--limit","1","--offset",str(first["next_offset"]),"--expected-revision",revision)
        self.assertNotEqual(first["rows"][0]["id"],second["rows"][0]["id"])
        nochange = self.query("--wait-ms","100","--expected-revision",revision)
        self.assertEqual(nochange,{"schema":"mossrail.semantic/v1","revision":revision,"changed":False})
        watcher = subprocess.Popen(self.argv("--wait-ms","6000","--expected-revision",revision),
                                   stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            time.sleep(0.65)
            self.put("src/game.cpp","int friction() { return 2; }\nint step() { return friction(); }\n")
            response, errors = watcher.communicate(timeout=8)
        finally:
            if watcher.poll() is None: watcher.kill()
        self.assertEqual(watcher.returncode,0,errors)
        status=json.loads(response)
        self.assertTrue(status["changed"] and status["file_delta_known"])
        self.assertEqual(status["changed_files"],["src/game.cpp"])
        self.assertGreaterEqual(status["reused_sources"],3)
        conflict=subprocess.run(self.argv("--expected-revision",revision),capture_output=True,text=True,timeout=8)
        self.assertNotEqual(conflict.returncode,0)
        self.assertEqual(json.loads(conflict.stderr)["diagnostics"][0]["code"],"MR_SEMANTIC_REVISION")
        before = status["revision"]
        self.put("assets/unused.png","new dimensions/bytes")
        self.assertNotEqual(self.query()["revision"],before)

    def test_no_secret_source_or_traversal(self):
        (self.ws/"docs/link.md").symlink_to("/etc/passwd")
        self.put("docs/credentials.md","SECRET_SHOULD_NOT_ESCAPE")
        self.assertNotIn("SECRET_SHOULD_NOT_ESCAPE",json.dumps(self.query()))
        explicit = subprocess.run(self.argv("--source","docs/link.md"),capture_output=True,text=True,timeout=8)
        self.assertNotEqual(explicit.returncode,0)
        self.assertIn("MR_SEMANTIC_PATH",explicit.stderr)

    def test_baseline_across_processes(self):
        manifest=self.query("--fingerprints")
        self.put("baseline.json",json.dumps(manifest))
        self.put("src/game.cpp","int friction() { return 3; }\n")
        self.put("src/ai.cpp","int behavior() { return 7; }\n")
        (self.ws/"docs/links.md").unlink()
        changes=self.query("--baseline","baseline.json")
        self.assertEqual(changes["baseline_revision"],manifest["revision"])
        self.assertEqual({(r["file"],r["change"]) for r in changes["rows"]},
                         {("docs/links.md","removed"),("src/ai.cpp","added"),("src/game.cpp","modified")})

    def test_real_checkout(self):
        r=subprocess.run([str(CLI),"--workspace",str(ROOT),"context","semantic",
            "--source","core/scene_graph.cpp","--source","docs/ECS.md",
            "--source","demos/scene-visual/clareira.json","--contains","Onça"],
            capture_output=True,text=True,check=True,timeout=8)
        rows=json.loads(r.stdout)["rows"]
        self.assertEqual({x["kind"] for x in rows},{"node","sprite","asset"})

if __name__=="__main__":
    unittest.main()
