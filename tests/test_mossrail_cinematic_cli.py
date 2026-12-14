"""Verify native branching cutscene frames and the associated local audio/caption timeline."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else ROOT / "build/engine"
SEQUENCE = "fixtures/cinematic/clareira-branches.json"
SCENE = "demos/scene-visual/clareira.json"
AUDIO = "fixtures/workshop/bank-loop.wav"


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


class CinematicCLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for seed in (SEQUENCE, SCENE, AUDIO):
            staged = self.root / seed
            staged.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / seed, staged)
        self.hashes = self.pins()

    def pins(self):
        return {p: digest(self.root / p) for p in (SEQUENCE, SCENE, AUDIO)}

    def choices(self, name, value):
        (self.root / name).write_text(json.dumps(value))
        return name

    def run_cinematic(self, out, choices=None, *, skip=False, code=0):
        args = [ROOT / "mossrail", "--workspace", self.root, "--engine", ENGINE,
                "cinematic", "render", "--sequence", SEQUENCE, "--out", out]
        if choices is not None:
            args += ["--choices", choices]
            choice_pin = digest(self.root / choices)
        if skip:
            args += ["--skip"]
        proc = subprocess.run(args, cwd=self.root, stdin=subprocess.DEVNULL, capture_output=True, timeout=45)
        self.assertEqual(code, proc.returncode, (proc.stdout, proc.stderr))
        self.assertEqual(self.hashes, self.pins())
        if choices is not None:
            self.assertEqual(choice_pin, digest(self.root / choices))
        return json.loads(proc.stdout or proc.stderr)

    def test_two_branches_native_audio_captions_and_deterministic_render(self):
        left = self.choices("clareira.json", {"abertura": "clareira"})
        right = self.choices("trilha.json", {"abertura": "trilha"})
        a = self.run_cinematic("left", left)
        b = self.run_cinematic("right", right)
        self.assertEqual(a, self.run_cinematic("repeat", left))
        self.assertEqual("mossrail.cinematic-report/v1", a["schema"])
        self.assertEqual(self.hashes[SEQUENCE], a["sequence_sha256"])
        self.assertEqual(self.hashes[SCENE], a["scene_sha256"])
        self.assertFalse(a["skipped"])
        for result, branch in ((a, "clareira"), (b, "trilha")):
            self.assertEqual({"abertura": branch}, result["timeline"]["choices"])
            self.assertEqual(1250, result["timeline"]["duration_ms"])
            self.assertEqual([0, 250, 500, 750, 1000], [f["time_ms"] for f in result["frames"]])
            self.assertEqual(["abertura", "abertura", branch, branch, branch],
                             [f["shot"] for f in result["frames"]])
            self.assertEqual([{"shot": "abertura", "time_ms": 0, "name": "abertura"},
                              {"shot": branch, "time_ms": 800, "name": "chegada-" + branch}],
                             result["events"])
        left_out, right_out, repeat_out = (self.root / name for name in ("left", "right", "repeat"))
        self.assertEqual(a, json.loads((left_out / "cinematic.json").read_bytes()))
        files = {p.name: digest(p) for p in left_out.iterdir()}
        self.assertEqual(files, {p.name: digest(p) for p in repeat_out.iterdir()})
        self.assertEqual(files["frame-000.png"], digest(right_out / "frame-000.png"))
        self.assertNotEqual(files["frame-003.png"], digest(right_out / "frame-003.png"))
        self.assertGreaterEqual(len({files[row["file"]] for row in a["frames"]}), 4)
        for result, folder in ((a, left_out), (b, right_out)):
            self.assertEqual(["frame-%03d.png" % i for i in range(5)],
                             [row["file"] for row in result["frames"]])
            for row in result["frames"]:
                with Image.open(folder / row["file"]) as frame:
                    self.assertEqual((480, 270), frame.size)
                    self.assertEqual((0, 0, 0), frame.convert("RGB").getpixel((100, 0)))
            self.assertEqual(result["audio"]["sha256"], digest(folder / "audio.wav"))
            with wave.open(str(folder / "audio.wav")) as sound:
                rate = sound.getframerate()
                self.assertEqual(1, sound.getnchannels())
                self.assertEqual(2, sound.getsampwidth())
                self.assertEqual(rate * 5 // 4, sound.getnframes())
                lead = sound.readframes(rate // 20)
                self.assertEqual({0}, set(lead))
                rest = sound.readframes(rate)
                self.assertGreater(len(set(rest)), 1)
            subs = (folder / "subtitles.srt").read_text()
            self.assertIn("00:00:00,050 --> 00:00:00,450", subs)
            self.assertIn("00:00:00,500 --> 00:00:01,200", subs)
        self.assertNotEqual(a["audio"]["sha256"], b["audio"]["sha256"])
        self.assertIn("Pela clareira", (left_out / "subtitles.srt").read_text())
        self.assertIn("Pela trilha", (right_out / "subtitles.srt").read_text())

    def test_skip_walks_selected_branch_but_creates_no_media(self):
        left = self.choices("left.json", {"abertura": "clareira"})
        result = self.run_cinematic("skipped", left, skip=True)
        self.assertTrue(result["skipped"])
        self.assertEqual(["abertura", "clareira"], [item["id"] for item in result["timeline"]["shots"]])
        self.assertEqual([], result["frames"])
        self.assertIsNone(result["audio"])
        self.assertIsNone(result["subtitles"])
        self.assertFalse((self.root / "skipped").exists())

    def test_missing_unused_or_invalid_branch_creates_no_output(self):
        wrong = self.choices("wrong.json", {"abertura": "unknown"})
        unused = self.choices("unused.json", {"abertura": "clareira", "trilha": "clareira"})
        for choice in (None, wrong, unused):
            with self.subTest(choice=choice):
                error = self.run_cinematic("invalid", choice, code=2)
                self.assertIn("MR_CINEMATIC_TIMELINE", json.dumps(error))
                self.assertFalse((self.root / "invalid").exists())


if __name__ == "__main__":
    unittest.main()
