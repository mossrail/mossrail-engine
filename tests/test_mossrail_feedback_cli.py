"""Real feedback CLI against recorded Ronda Neon and a native gray-box scene."""

import base64
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else ROOT / "build/engine"
DEMO = ROOT / "demos/portable/ronda-neon"
FRAMES = (10, 60)
REGION = (5, 5, 96, 64)
WORLD = {
    "version": 1, "ticks": 160, "sky": 0,
    "palette": ["#8cb4b2", "#85635e", "#aa8666", "#d9ba89", "#517b74",
                "#6c9c78", "#9eac80", "#b26663", "#d88c72", "#f0aa87"],
    "materials": {"wood": [1, 2, 3], "floor": [4, 5, 6], "player": [7, 8, 9]},
    "camera": {"projection": "perspective", "distance": 6},
    "player": {"at": [0, 0, 0], "material": "player"},
    "boxes": [
        {"id": "floor", "min": [-8, -.5, -8], "max": [8, 0, 8], "material": "floor"},
        {"id": "ledge", "min": [-4, 0, 2], "max": [4, .55, 2.65], "material": "wood"},
        {"id": "column", "min": [2, 0, 4], "max": [3, 2, 5], "material": "wood"},
    ],
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rgba(path):
    with Image.open(path) as image:
        return image.convert("RGBA")


class FeedbackCLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def cli(self, *args, ok=True):
        command = [ROOT / "mossrail", "--workspace", self.root, "--engine", ENGINE,
                   "feedback", *map(str, args)]
        proc = subprocess.run(command, cwd=self.root, capture_output=True, timeout=35)
        self.assertEqual(proc.returncode == 0, ok, (proc.stdout, proc.stderr))
        return json.loads(proc.stdout) if ok else proc

    def sources(self):
        return {p.relative_to(self.root).as_posix(): digest(p)
                for p in (self.root / "ronda").rglob("*") if p.is_file()}

    def stage_demo(self):
        shutil.copytree(DEMO, self.root / "ronda")

    def capture(self, output, *args, ok=True):
        return self.cli("capture", "--project", "ronda/project.json", "--input", "ronda/input.json",
                        "--frames", "10,60", "--out", output, *args, ok=ok)

    def native_frames(self):
        out = self.root / "native"
        run = subprocess.run([ENGINE, "--project", self.root / "ronda/project.json",
                              "--input", self.root / "ronda/input.json", "--frames", "61",
                              "--capture", "1", "--scale", "1", "--screenshots", "10", "--out", out],
                             cwd=self.root, capture_output=True, timeout=25)
        self.assertEqual(run.returncode, 0, run.stderr)
        return {f: rgba(out / f"frame_{f:05d}.png") for f in FRAMES}

    def test_crop_is_native_pixels_and_capture_is_repeatable(self):
        self.stage_demo()
        pinned = self.sources()
        native = self.native_frames()
        points = [[131, 120], [160, 120], [180, 100]]
        (self.root / "route.json").write_text(json.dumps({"points": points}))
        native[60].save(self.root / "reference.png")
        opts = ("--region", *REGION, "--route", "route.json", "--reference", "reference.png")
        first = self.capture("first", *opts)
        second = self.capture("second", *opts)
        self.assertEqual("mossrail.feedback-capture/v1", first["schema"])
        self.assertEqual(list(FRAMES), [sample["frame"] for sample in first["samples"]])
        self.assertEqual(first, second)
        self.assertEqual(pinned, self.sources())
        a, b = (self.root / name for name in ("first", "second"))
        self.assertEqual({p.name: digest(p) for p in a.iterdir() if p.is_file()},
                         {p.name: digest(p) for p in b.iterdir() if p.is_file()})
        x, y, w, h = REGION
        for sample in first["samples"]:
            frame = sample["frame"]
            expected = native[frame]
            self.assertEqual(expected.tobytes(), rgba(a / f"frame-{frame}/full.png").tobytes())
            region = rgba(a / f"frame-{frame}/region.png")
            self.assertEqual((w, h), region.size)
            self.assertEqual(expected.crop((x, y, x + w, y + h)).tobytes(), region.tobytes())
            navigation = sample["geometry"]["navigation"]
            self.assertEqual(points, navigation["world_points"])
            overlay = rgba(a / f"frame-{frame}/navigation.png")
            self.assertEqual(expected.size, overlay.size)
            self.assertNotEqual(expected.tobytes(), overlay.tobytes())
            self.assertTrue(sample["geometry"]["coverage"])
        comparison = first["samples"][-1]["comparison"]
        self.assertTrue(comparison["passed"])
        self.assertEqual(0, comparison["changed_pixels"])
        self.assertIsNone(first["samples"][0]["comparison"])
        with Image.open(a / "animation.gif") as gif:
            self.assertEqual(expected.size, gif.size)
            self.assertGreater(gif.n_frames, 1)
        for path in a.rglob("*"):
            if path.is_file():
                self.assertEqual(digest(path), digest(b / path.relative_to(a)))

    def test_lighting_is_an_observed_native_difference(self):
        self.stage_demo()
        result = self.capture("lighting", "--lighting")
        out = self.root / "lighting"
        for frame in result["samples"]:
            meta = frame["lighting"]
            self.assertIsNotNone(meta)
            self.assertEqual([320, 180], meta["resolution"])
            self.assertGreater(meta["changed_pixels"], 0)
            self.assertTrue((out / frame["files"]["lighting"]).is_file())

    def test_rejects_existing_output_and_out_of_canvas_region(self):
        self.stage_demo()
        pinned = self.sources()
        dst = self.root / "occupied"
        dst.mkdir()
        note = dst / "sentinel.txt"
        note.write_text("not feedback output")
        self.capture("occupied", ok=False)
        self.assertEqual(["sentinel.txt"], [p.name for p in dst.iterdir()])
        self.assertEqual("not feedback output", note.read_text())
        self.capture("invalid", "--region", "319", "179", "2", "2", ok=False)
        self.assertFalse((self.root / "invalid").exists())
        self.assertEqual(pinned, self.sources())

    def test_native_spatial_debug_buffers_are_distinct_and_reproducible(self):
        source = self.root / "world.json"
        source.write_text(json.dumps(WORLD))
        pinned = digest(source)
        first = self.cli("spatial", "--scene", source.name, "--out", "one")
        second = self.cli("spatial", "--scene", source.name, "--out", "two")
        self.assertEqual(first, second)
        self.assertEqual("mossrail.feedback-spatial/v1", first["schema"])
        self.assertEqual(pinned, digest(source))
        a, b = (self.root / name for name in ("one", "two"))
        for name in ("depth.png", "normals.png", "overdraw.png"):
            self.assertEqual(digest(a / name), digest(b / name))
        images = [rgba(a / f"{layer}.png") for layer in ("depth", "normals", "overdraw")]
        self.assertEqual({(320, 180)}, {im.size for im in images})
        self.assertEqual(3, len({im.tobytes() for im in images}))
        self.assertTrue(all(any(low != high for low, high in im.getextrema()) for im in images))
        raw = subprocess.run(
            [ENGINE, "workshop", "session3d", "--in", source],
            cwd=self.root, input=b'{"action":"idle","ticks":1,"frame":true,"debug":true}\n',
            capture_output=True, timeout=25)
        self.assertEqual(0, raw.returncode, raw.stderr)
        buffers = json.loads(raw.stdout.splitlines()[1])["debug_buffers"]
        for key, image, mode in zip(("depth_u8", "normal_rgb8", "overdraw_u8"), images, ("L", "RGB", "L")):
            self.assertEqual(base64.b64decode(buffers[key], validate=True), image.convert(mode).tobytes(), key)


if __name__ == "__main__":
    unittest.main()
