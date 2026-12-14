"""Run the documented entry point on original assets and strict negative controls."""
import base64
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = Path("fixtures/art-consistency/clareira.json")
SCENE = Path("demos/scene-visual/clareira.json")
CLI = ROOT / "tools/mossrail_art_check.py"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ArtAudit(unittest.TestCase):
    def cli(self, base, manifest, code):
        r = subprocess.run([sys.executable, str(CLI), "--root", str(base),
                            "--manifest", str(manifest)], capture_output=True, check=False)
        self.assertEqual(r.returncode, code, r.stderr + r.stdout)
        self.assertFalse(r.stderr, r.stderr)
        return r.stdout, json.loads(r.stdout)

    def sandbox(self):
        work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (work / SCENE.parent).mkdir(parents=True)
        (work / SCENE).write_bytes((ROOT / SCENE).read_bytes())
        return work, json.loads((ROOT / FIXTURE).read_text())

    def test_existing_art_and_deterministic_read_only_report(self):
        before = (digest(ROOT / SCENE), digest(ROOT / FIXTURE))
        out, report = self.cli(ROOT, FIXTURE, 0)
        self.assertEqual(self.cli(ROOT, FIXTURE, 0)[0], out)
        self.assertFalse(report["diagnostics"])
        by_name = {a["sprite"]: (a["metrics"]["size"], a["metrics"]["visible_colors"])
                   for a in report["assets"]}
        self.assertEqual(by_name, {"Fundo original": ([480, 270], 122),
                                   "Onça": ([672, 128], 3833), "Batedora": ([672, 128], 5766)})
        self.assertEqual((digest(ROOT / SCENE), digest(ROOT / FIXTURE)), before)

    def test_policy_regressions_and_witness(self):
        work, policy = self.sandbox()
        policy["profiles"]["clareira-backdrop"].update({
            "scales": [2], "max_colors": 100, "alpha": "cutout", "palette": ["#000000"],
            "origins": ["generated"],
        })
        first = policy["assets"][0]
        first["provenance"]["sha256"] = "0" * 64
        (work / "rules.json").write_text(json.dumps(policy))
        _, report = self.cli(work, "rules.json", 2)
        errors = {e["code"]: e for e in report["diagnostics"]}
        self.assertEqual(set(errors), {"MR_ART_SCALE", "MR_ART_ALPHA", "MR_ART_COLOR_COUNT",
                                       "MR_ART_PALETTE", "MR_ART_HASH", "MR_ART_ORIGIN"})
        w = errors["MR_ART_PALETTE"]["witness"]
        scene = json.loads((work / SCENE).read_text())
        png = base64.b64decode(scene["visual"]["sprites"]["Fundo original"]["data"].split(",", 1)[1])
        with Image.open(io.BytesIO(png)) as im:
            r, g, b = im.getpixel((w["x"], w["y"]))
            self.assertEqual(w["rgb"], f"#{r:02x}{g:02x}{b:02x}")
        self.assertEqual(errors["MR_ART_SCALE"]["expected"], [[960, 540]])

    def test_scene_metadata_and_source_hash_are_verified_separately(self):
        work, policy = self.sandbox()
        scene = json.loads((work / SCENE).read_text())
        scene["visual"]["sprites"]["Onça"]["frame_width"] = 167
        (work / SCENE).write_text(json.dumps(scene))
        (work / "rules.json").write_text(json.dumps(policy))
        _, report = self.cli(work, "rules.json", 2)
        self.assertEqual([(e["code"], e["sprite"]) for e in report["diagnostics"]],
                         [("MR_ART_DECLARED_FRAME", "Onça")])

    def test_pose_frames_and_anchor_regression(self):
        work, policy = self.sandbox()
        scene = json.loads((work / SCENE).read_text())
        n = "Onça"
        original = scene["visual"]["sprites"][n]["data"]
        scene["visual"]["sprites"][n]["pivot"][1] += 4
        (work / SCENE).write_text(json.dumps(scene))
        (work / "rules.json").write_text(json.dumps(policy))
        _, report = self.cli(work, "rules.json", 2)
        self.assertEqual([(e["code"], e["sprite"], e["frame"], e["pivot_y"])
                          for e in report["diagnostics"]],
                         [("MR_ART_POSE_BASELINE", n, i, 110) for i in range(4)])
        body = next(a for a in report["assets"] if a["sprite"] == n)
        self.assertEqual(body["sha256"],
                         hashlib.sha256(base64.b64decode(original.split(",", 1)[1])).hexdigest())
        np = body["metrics"]["pose_frames"]
        self.assertEqual([f["support_pixels"] for f in np], [1505, 1385, 1641, 1486])
        self.assertEqual([f["bounds"] for f in np],
                         [[57, 67, 116, 106], [54, 71, 114, 106],
                          [51, 65, 117, 106], [53, 69, 114, 106]])

    def test_pose_safe_margin_and_minimum_support(self):
        work, policy = self.sandbox()
        p = policy["profiles"]["clareira-character-sheet"]
        p["pose"].update(min_support_pixels=1600, safe_margin=23)
        (work / "rules.json").write_text(json.dumps(policy))
        _, report = self.cli(work, "rules.json", 2)
        failures = {(e["code"], e["sprite"], e["frame"]) for e in report["diagnostics"]}
        sheets = ["Onça", "Batedora"]
        self.assertEqual(failures, {("MR_ART_POSE_MARGIN", name, i)
                                    for name in sheets for i in range(4)} |
                         {("MR_ART_POSE_SUPPORT", "Onça", i) for i in (0, 1, 3)})
        p["pose"]["min_alpha"] = 256
        (work / "rules.json").write_text(json.dumps(policy))
        _, report = self.cli(work, "rules.json", 2)
        self.assertEqual(report["diagnostics"][0]["code"], "MR_ART_MANIFEST")

    def test_plain_png_mode_and_bad_image(self):
        work, policy = self.sandbox()
        original = json.loads((work / SCENE).read_text())["visual"]["sprites"]["Fundo original"]["data"]
        png_file = work / "existing.png"
        png_file.write_bytes(base64.b64decode(original.split(",", 1)[1]))
        a = policy["assets"][0]
        a.pop("sprite")
        a["path"] = png_file.name
        policy["assets"] = [a]
        (work / "rules.json").write_text(json.dumps(policy))
        self.cli(work, "rules.json", 0)
        png_file.write_bytes(b"not a PNG")
        _, report = self.cli(work, "rules.json", 2)
        self.assertEqual({e["code"] for e in report["diagnostics"]}, {"MR_ART_HASH", "MR_ART_FORMAT"})

    def test_duplicate_json_symlink_and_traversal(self):
        work, policy = self.sandbox()
        rules = work / "rules.json"
        rules.write_text('{"version":1,"version":1}')
        self.assertEqual(self.cli(work, rules.name, 2)[1]["diagnostics"][0]["code"], "MR_ART_JSON")
        (work / "link.json").symlink_to(ROOT / FIXTURE)
        self.assertEqual(self.cli(work, "link.json", 2)[1]["diagnostics"][0]["code"],
                         "MR_ASSET_NOT_PLAIN_FILE")
        policy["assets"][0]["path"] = "../outside.json"
        rules.write_text(json.dumps(policy))
        self.assertEqual(self.cli(work, rules.name, 2)[1]["diagnostics"][0]["code"], "MR_ASSET_PATH")


if __name__ == "__main__":
    unittest.main()
