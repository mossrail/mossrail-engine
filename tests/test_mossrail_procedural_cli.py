#!/usr/bin/env python3
"""Real procedural CLI, native technical preview and selective-region proof."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image, ImageColor

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "build/engine"
PLAN = Path("fixtures/procedural/lab.json")
REGION = (20, 7, 6, 6)
VARIANT = 4190


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class ProceduralLab(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="mossrail-procedural-lab-")
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.source = (ROOT / PLAN).read_bytes()

    def tearDown(self):
        self.assertEqual((ROOT / PLAN).read_bytes(), self.source)

    def option(self, name, **values):
        root = self.tmp / name
        (root / PLAN).parent.mkdir(parents=True, exist_ok=True)
        plan = {**json.loads(self.source), **values}
        (root / PLAN).write_text(json.dumps(plan), encoding="utf8")
        return root

    def generate(self, workspace=ROOT, *options, expected=0):
        command = [str(ROOT / "mossrail"), "--workspace", str(workspace), "procedural", "generate",
                   "--plan", PLAN.as_posix(), "--require-pass", *map(str, options)]
        proc = subprocess.run(command, cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
        self.assertEqual(proc.returncode, expected, (proc.stdout, proc.stderr))
        if expected == 2:
            self.assertFalse(proc.stdout)
            return json.loads(proc.stderr)["diagnostics"][0]
        self.assertFalse(proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["schema"], "mossrail.procedural-preview/v1")
        self.assertEqual(report["plan_sha256"], sha((workspace / PLAN).read_bytes()))
        return report

    def inspect_route(self, report):
        route = report["route"]
        self.assertEqual(route["route"][0], route["spawn"])
        self.assertEqual(route["route"][-1], route["goal"])
        self.assertEqual(len(route["route"]) - 1, route["steps"])
        self.assertNotEqual(route["spawn"], route["goal"])
        rows = report["grid"]["rows"]
        for (x, y), (u, v) in zip(route["route"], route["route"][1:]):
            self.assertEqual(abs(x-u) + abs(y-v), 1)
            self.assertEqual(rows[y][x], ".")
        x, y = route["goal"]
        self.assertEqual(rows[y][x], ".")

    def test_seeded_bsp_ecology_route_and_actual_native_preview(self):
        base = self.generate()
        self.assertEqual(base, self.generate())
        self.assertTrue(base["passed"])
        self.assertEqual(base["algorithm"], "bsp")
        self.assertEqual(base["seed"], 4189)
        self.assertIsNone(base["selective"])
        self.assertEqual(base["validation"], {"walkable_cells":166,"largest_component":166,"issues":[]})
        self.assertEqual((base["grid"]["width"], base["grid"]["height"], base["grid"]["tile_px"]),
                         (32, 24, 8))
        self.inspect_route(base)
        self.assertEqual(base["route"]["steps"], 45)
        self.assertEqual(base["route"]["reachable_cells"], 166)
        self.assertEqual(sum(base["distribution"].values()), 32 * 24)

        eco = base["ecology"]
        markers = eco["sites"] + eco["vegetation"]["placements"]
        self.assertEqual(len({tuple(site["at"]) for site in markers}), 9)
        self.assertEqual(sum(site["kind"] == "encounter" for site in eco["sites"]), 2)
        self.assertEqual(sum(site["kind"] == "loot" for site in eco["sites"]), 4)
        for item in markers:
            x, y = item["at"]
            self.assertEqual(base["grid"]["rows"][y][x], ".")
        self.assertEqual(len(eco["vegetation"]["placements"]), 3)
        grammar = eco["vegetation"]["grammar"]
        self.assertEqual(grammar["iterations"], 2)
        self.assertEqual(grammar["result"].count("F"), 25)
        self.assertEqual(grammar["sha256"], sha(grammar["result"].encode("ascii")))
        self.assertEqual(len(eco["quests"]), 2)
        site_kinds = {site["id"]:site["kind"] for site in eco["sites"]}
        self.assertTrue(eco["graph"]["acyclic"])
        for quest in eco["quests"]:
            self.assertEqual((site_kinds[quest["from"]], site_kinds[quest["to"]]), ("encounter", "loot"))

        another = self.generate(self.option("another-seed", seed=VARIANT))
        self.assertTrue(another["passed"])
        self.assertNotEqual(base["grid"]["rows"], another["grid"]["rows"])

        scene = self.tmp / "scene.json"
        scene.write_text(json.dumps(base["scene"], ensure_ascii=False), encoding="utf8")
        out = self.tmp / "native"
        proc = subprocess.run([str(ENGINE), "scene-visual", "render", str(scene),
                               "--out", str(out), "--time-ms", "0"], cwd=ROOT,
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
        self.assertEqual(proc.returncode, 0, (proc.stdout, proc.stderr))
        self.assertFalse(proc.stderr)
        actual = json.loads(proc.stdout)
        self.assertEqual((actual["width"], actual["height"]), (256, 192))
        self.assertEqual(actual["rendering"], "native_cpu_rgba_nearest")
        visual = base["scene"]["visual"]["map"]
        with Image.open(out / "frame.png") as image:
            rgba = image.convert("RGBA")
            self.assertEqual(rgba.size, (256, 192))
            colors = {}
            for glyph in (".", "#"):
                x, y = next((x, y) for y, row in enumerate(visual["rows"])
                            for x, cell in enumerate(row) if cell == glyph)
                colors[glyph] = rgba.getpixel((x*8+4, y*8+4))
                self.assertEqual(colors[glyph], ImageColor.getcolor(visual["palette"][glyph], "RGBA"))
            self.assertNotEqual(colors["."], colors["#"])

    def test_selective_change_preserves_outside_terrain_and_all_authored_placements(self):
        baseline = self.generate()
        changed = self.generate(ROOT, "--region", *REGION, "--variant", VARIANT)
        self.assertTrue(changed["passed"])
        self.assertEqual(changed, self.generate(ROOT, "--region", *REGION, "--variant", VARIANT))
        self.assertEqual(changed["ecology"], baseline["ecology"])
        self.assertEqual(changed["route"]["spawn"], baseline["route"]["spawn"])
        self.assertEqual(changed["route"]["goal"], baseline["route"]["goal"])
        self.inspect_route(changed)
        x0, y0, w, h = REGION
        outside, modified = [], 0
        for y, (prior, after) in enumerate(zip(baseline["grid"]["tokens"], changed["grid"]["tokens"])):
            for x, (a, b) in enumerate(zip(prior, after)):
                if x0 <= x < x0 + w and y0 <= y < y0 + h:
                    modified += a != b
                else:
                    self.assertEqual(a, b, (x,y))
                    outside.append([a, None])
        self.assertEqual(modified, 24)
        digest = sha((json.dumps(outside, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
        self.assertEqual(changed["selective"], {
            "region":list(REGION), "variant_seed":VARIANT, "changed_cells":24,
            "outside_cells":732, "outside_sha256":digest,
        })

        cut_route = self.generate(ROOT, "--region", 0, 14, 5, 5, "--variant", VARIANT, expected=3)
        self.assertFalse(cut_route["passed"])
        self.assertEqual(cut_route["validation"]["issues"], ["MR_PROC_NO_ROUTE"])
        self.assertEqual(cut_route["route"]["spawn"], baseline["route"]["spawn"])
        self.assertEqual(cut_route["route"]["goal"], baseline["route"]["goal"])
        self.assertEqual(cut_route["route"]["route"], [])
        self.assertEqual(cut_route["ecology"], baseline["ecology"])

    def test_wfc_preserves_fixed_tile_and_satisfies_adjacency(self):
        options = {"tiles":["A","B"], "adjacency":[{"from":"A","to":"B"}],
                   "fixed":[{"at":[0,0],"tile":"A"}]}
        workspace = self.option("wfc", algorithm="wfc", options=options, width=8, height=8,
                                walkable=["A","B"], minimum_walkable=64, maximum_walkable=64)
        result = self.generate(workspace)
        self.assertTrue(result["passed"])
        self.inspect_route(result)
        tokens = result["grid"]["tokens"]
        self.assertEqual(tokens, ["ABABABAB", "BABABABA"] * 4)
        self.assertEqual(result["distribution"], {"A":32, "B":32})
        options["fixed"].append({"at":[1,0],"tile":"A"})
        self.option("wfc", algorithm="wfc", options=options, width=8, height=8,
                    walkable=["A","B"], minimum_walkable=64, maximum_walkable=64)
        self.assertEqual(self.generate(workspace, expected=2)["code"], "MR_PROC_UNSAT")

    def test_bad_seeds_and_region_bounds_fail_and_walkable_budget_can_gate(self):
        bad = self.option("invalid-seed", seed=-1)
        self.assertEqual(self.generate(bad, expected=2)["code"], "MR_PROC_SCHEMA")
        for flags in (("--region", 31, 7, 2, 6, "--variant", VARIANT),
                      ("--region", *REGION, "--variant", 2**32),
                      ("--region", *REGION)):
            self.assertEqual(self.generate(ROOT, *flags, expected=2)["code"], "MR_PROC_SCHEMA")
        gate = self.option("insufficient-cells", minimum_walkable=200)
        report = self.generate(gate, expected=3)
        self.assertFalse(report["passed"])
        self.assertEqual(report["validation"]["issues"], ["MR_PROC_WALKABLE_RANGE"])


if __name__ == "__main__":
    options = argparse.ArgumentParser(add_help=False)
    options.add_argument("engine", nargs="?")
    args, remaining = options.parse_known_args()
    if args.engine is not None:
        ENGINE = Path(args.engine).resolve()
    unittest.main(argv=[sys.argv[0], *remaining])
