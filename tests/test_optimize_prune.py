"""Real inputs and byte-verified reachable-only optimization archives."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_document import Fault
from mossrail_optimize_prune import PLAN, run

CPP = "tests/runtime_ecs.cpp"
HEADER = "core/runtime_ecs.hpp"
ENTITY = "core/ecs_entity.hpp"
OTHER_CPP = "core/profile.hpp"
SCENE = "demos/studio/posto-luz.scene.json"
PROJECT = "demos/studio/posto-game/project.json"
INPUT = "demos/studio/posto-game/input.json"
OTHER_ART = "fixtures/workshop/courier-front.png"
ENGINE = "build/engine"
FILES = {CPP: "code", HEADER: "code", ENTITY: "code", OTHER_CPP: "code",
         SCENE: "asset", PROJECT: "asset", INPUT: "asset", OTHER_ART: "asset", ENGINE: "artifact"}


class Prune(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="mr-opt-prune-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.pins = {}
        for path in FILES:
            source = ROOT / path
            dest = self.root / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
            dest.chmod(source.stat().st_mode & 0o777)
            self.pins[path] = sha256(dest.read_bytes()).hexdigest()
        self.spec = {"schema": PLAN, "entrypoints": [CPP, ENGINE], "scene_roots": [SCENE],
                     "inputs": [{"path": path, "sha256": self.pins[path], "deps": [], "kind": kind}
                                for path, kind in FILES.items()]}

    def test_real_source_and_asset_graph_with_verifiable_archive_savings(self):
        first = run(self.root, self.spec)
        self.assertIsNone(first["staged"])
        self.assertEqual(first, run(self.root, self.spec))
        staged = run(self.root, {**self.spec, "output": "candidate"})
        self.assertEqual(first["after"], staged["after"])
        self.assertEqual(staged["kept"], sorted(set(FILES) - {OTHER_CPP, OTHER_ART}))
        self.assertEqual(staged["resolved_dependencies"][CPP], [HEADER])
        self.assertEqual(staged["resolved_dependencies"][HEADER], [ENTITY])
        self.assertEqual(staged["resolved_dependencies"][SCENE], sorted([INPUT, PROJECT]))
        self.assertEqual({row["kind"] for row in staged["excluded"]}, {"code", "asset"})
        self.assertEqual(staged["savings"]["files"], 2)
        self.assertGreater(staged["savings"]["bytes"], 0)
        self.assertEqual(staged["savings"]["bytes"], staged["before"]["bytes"]-staged["after"]["bytes"])
        archive = self.root / staged["staged"]
        self.assertEqual(len(archive.read_bytes()), staged["after"]["bytes"])
        self.assertEqual(sha256(archive.read_bytes()).hexdigest(), staged["after"]["sha256"])
        isolated = self.root / "compile-only-source"
        isolated.mkdir()
        with tarfile.open(archive, "r:gz") as packed:
            self.assertEqual(packed.getnames(), staged["kept"])
            self.assertEqual(packed.getmember(ENGINE).mode, 0o755)
            for entry in packed:
                content = packed.extractfile(entry).read()
                self.assertEqual(sha256(content).hexdigest(), self.pins[entry.name])
                if FILES[entry.name] == "code":
                    compiled = isolated / entry.name
                    compiled.parent.mkdir(parents=True, exist_ok=True)
                    compiled.write_bytes(content)
        compiled = subprocess.run(["/usr/bin/g++", "-std=c++20", "-I.", "-fsyntax-only", CPP],
                                  cwd=isolated, capture_output=True, timeout=20)
        self.assertEqual(compiled.returncode, 0, compiled.stderr.decode())
        self.assertFalse((isolated / OTHER_CPP).exists())
        for path, pin in self.pins.items():
            self.assertEqual(sha256((self.root / path).read_bytes()).hexdigest(), pin)
        with self.assertRaises(Fault) as caught:
            run(self.root, {**self.spec, "output": "candidate"})
        self.assertEqual(caught.exception.data["code"], "MR_OPTIMIZE_PRUNE_OUTPUT")

    def test_stale_pin_incomplete_dependencies_and_unlinked_input_refused(self):
        for path in (HEADER, INPUT):
            incomplete = {**self.spec, "inputs": [r for r in self.spec["inputs"] if r["path"] != path]}
            with self.assertRaises(Fault) as caught:
                run(self.root, {**incomplete, "output": "attempt"})
            self.assertEqual(caught.exception.data["code"], "MR_OPTIMIZE_PRUNE_DEPENDENCY")
        (self.root / OTHER_ART).write_bytes(b"changed local test bytes")
        with self.assertRaises(Fault) as stale:
            run(self.root, {**self.spec, "output": "attempt"})
        self.assertEqual(stale.exception.data["code"], "MR_OPTIMIZE_PRUNE_PIN")
        (self.root / OTHER_ART).unlink()
        (self.root / OTHER_ART).symlink_to(ROOT / OTHER_ART)
        with self.assertRaises(Fault) as alias:
            run(self.root, {**self.spec, "output": "attempt"})
        self.assertEqual(alias.exception.data["code"], "MR_OPTIMIZE_PRUNE_PATH")
        self.assertFalse((self.root / "attempt").exists())


if __name__ == "__main__":
    unittest.main()
