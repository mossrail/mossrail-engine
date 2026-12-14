"""Real engine archive, deterministic verification and offline launcher proof."""
import gzip
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "build/engine"
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_cycle_package import build, verify
from mossrail_document import Fault


class CyclePackage(unittest.TestCase):
    def test_actual_game_and_deterministic_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "staged"
            subprocess.run([str(ENGINE), "--new", str(project), "--template", "platformer"],
                           capture_output=True, check=True, timeout=30)
            if not (project / "input.json").exists():
                (project / "input.json").write_text('{"events":[]}')
            one, two = root / "one.tar.gz", root / "two.tar.gz"
            generated = build(ENGINE, project, one, {"frames": 4})
            self.assertEqual(generated, build(ENGINE, project, two, {"frames": 4}))
            self.assertEqual(one.read_bytes(), two.read_bytes())
            self.assertEqual(verify(one), generated)
            unpack = root / "My play-test"
            unpack.mkdir()
            # Only extract our own verified archive; never extract tool input.
            with tarfile.open(one) as archive:
                for item in archive:
                    dest = unpack / item.name
                    dest.parent.mkdir(exist_ok=True, parents=True)
                    with archive.extractfile(item) as f:
                        dest.write_bytes(f.read())
                    dest.chmod(item.mode)
            output = "saved run ; not a command"
            play = [str(unpack / "play.sh"), output]
            proc = subprocess.run(play, cwd=root, capture_output=True, timeout=30)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            evidence = json.loads((root / output / "telemetry.json").read_text())
            self.assertEqual(evidence["frame_count"], 4)
            self.assertTrue((root / output / "world.ecs.json").is_file())
            self.assertNotEqual(subprocess.run(play, cwd=root, capture_output=True,
                                               timeout=30).returncode, 0)
            with self.assertRaises(Fault):
                build(ENGINE, project, one, {"frames": 4})
            with tarfile.open(one) as archive:
                item = archive.getmember("project/input.json")
                modified = bytearray(gzip.decompress(one.read_bytes()))
                modified[item.offset_data] = 0
            two.write_bytes(gzip.compress(modified, mtime=0))
            with self.assertRaises(Fault):
                verify(two)

    def test_unsafe_member_is_rejected_without_extraction(self):
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory) / "invalid.tar.gz"
            payload = BytesIO()
            with tarfile.open(fileobj=payload, mode="w:gz") as archive:
                entry = tarfile.TarInfo("project/project.json")
                entry.type = tarfile.SYMTYPE
                entry.linkname = "input.json"
                archive.addfile(entry)
            tmp.write_bytes(payload.getvalue())
            with self.assertRaises(Fault) as caught:
                verify(tmp)
            self.assertEqual(caught.exception.data["code"], "MR_CYCLE_PACKAGE")
            self.assertEqual(list(tmp.parent.iterdir()), [tmp])


if __name__ == "__main__":
    if len(sys.argv) == 2 and not sys.argv[1].startswith("-"):
        ENGINE = Path(sys.argv.pop()).resolve()
    unittest.main()
