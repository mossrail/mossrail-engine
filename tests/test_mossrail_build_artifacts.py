"""Inspect authentic ELF dependencies and separate symbols without executing targets."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_build_artifacts import inspect, inspect_bytes, split_debug
from mossrail_document import Fault

GCC = shutil.which("gcc")


def field(value):
    b = value.encode("ascii")
    assert len(b) < 128
    return bytes([len(b)]) + b


def section(kind, data):
    assert len(data) < 128
    return bytes([kind, len(data)]) + data


class Artifacts(unittest.TestCase):
    @unittest.skipUnless(GCC, "requires local GCC fixture builder")
    def test_real_elf_deps_build_id_and_debug_link(self):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            code = work / "test.c"
            code.write_text("int main(void) {return 0;}\n")
            binary, stripped, debug = (work / name for name in ("demo", "demo.stripped", "demo.debug"))
            subprocess.run([GCC, "-g", "-Wl,--build-id=sha1", str(code), "-o", str(binary)],
                           check=True, capture_output=True, timeout=15)
            before = inspect(binary)
            self.assertEqual(before["format"], "elf")
            self.assertIn("libc.so.6", before["dependencies"])
            self.assertEqual(len(before["build_id"]), 40)
            self.assertIn(".debug_info", before["debug_sections"])
            result = split_debug(binary, stripped, debug)
            self.assertTrue(result["supported"])
            self.assertEqual(result["binary"], inspect(stripped))
            self.assertEqual(result["debug"], inspect(debug))
            self.assertEqual(result["binary"]["build_id"], before["build_id"])
            self.assertEqual(result["binary"]["dependencies"], before["dependencies"])
            self.assertEqual(result["binary"]["debug_sections"], [])
            self.assertIn(".debug_info", result["debug"]["debug_sections"])
            self.assertEqual(result["binary"]["debuglink"]["file"], "demo.debug")
            self.assertEqual(hashlib.sha256(binary.read_bytes()).hexdigest(), before["sha256"])
            with self.assertRaises(Fault):
                split_debug(binary, stripped, debug)
            self.assertEqual(inspect(stripped), result["binary"])

    @unittest.skipUnless(GCC, "requires local GCC fixture builder")
    def test_cross_class_elf32_object_not_executed(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            source, artifact = path / "x.c", path / "x32.o"
            source.write_text("int add_one(int x){return x+1;}\n")
            built = subprocess.run([GCC,"-m32","-c",str(source),"-o",str(artifact)],
                                   capture_output=True, timeout=15)
            if built.returncode:
                self.skipTest("local GCC cannot produce x86 ELF32 objects")
            result = inspect(artifact)
            self.assertEqual((result["bits"], result["machine"], result["elf_type"]), (32, "x86", 1))
            self.assertEqual(result["dependencies"], [])

    def test_wasm_import_names_memory_and_bounds(self):
        # Valid minimal module: import typed function and define one memory.
        header = b"\x00asm\x01\0\0\0"
        types = section(1, b"\x01\x60\x00\x00")
        imports = section(2, b"\x01"+field("sample")+field("pulse")+b"\x00\x00")
        memory = section(5, b"\x01\x00\x01")
        raw = header+types+imports+memory
        report = inspect_bytes(raw)
        self.assertEqual(report["format"], "wasm")
        self.assertEqual(report["machine"], "wasm32")
        self.assertEqual(report["dependencies"], ["sample"])
        self.assertEqual(report["imports"], [{"module": "sample", "name": "pulse", "kind": "function"}])
        self.assertIsNone(report["build_id"])
        for broken in (raw[:-1], header+b"\x02\xff\xff\xff\xff\xff", header+imports+imports):
            with self.assertRaises(Fault):
                inspect_bytes(broken)


if __name__ == "__main__":
    unittest.main()
