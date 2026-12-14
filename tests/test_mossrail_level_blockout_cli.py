#!/usr/bin/env python3
"""Blockout integration through the real planning CLI and native scene renderer."""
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
SPEC = Path("fixtures/level-blockout/courtyard.json")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CourtyardBlockout(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="mossrail-blockout-cli-")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.before = sha(ROOT / SPEC)

    def tearDown(self):
        self.assertEqual(sha(ROOT / SPEC), self.before)

    def command(self, workspace=ROOT, *, expected=0):
        proc = subprocess.run([
            str(ROOT / "mossrail"), "--workspace", str(workspace), "level", "blockout",
            "--spec", SPEC.as_posix(), "--require-pass",
        ], cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
        self.assertEqual(proc.returncode, expected, (proc.stdout, proc.stderr))
        if expected == 2:
            self.assertEqual(proc.stdout, b"")
            return json.loads(proc.stderr)["diagnostics"][0]
        self.assertEqual(proc.stderr, b"")
        report = json.loads(proc.stdout)
        self.assertEqual(report["schema"], "mossrail.level-blockout-report/v1")
        self.assertEqual(report["source_sha256"], sha(workspace / SPEC))
        return report

    def variant(self, name):
        root = self.home / name
        (root / SPEC).parent.mkdir(parents=True)
        return root, json.loads((ROOT / SPEC).read_bytes())

    @staticmethod
    def write(root, doc):
        (root / SPEC).write_text(json.dumps(doc, ensure_ascii=False), encoding="utf8")

    def test_real_cli_routes_contacts_and_technical_map_render(self):
        report = self.command()
        self.assertIs(report["passed"], True)
        self.assertEqual(self.command(), report)
        grid = report["grid"]
        self.assertEqual((grid["width"], grid["height"], grid["tile_px"]), (17, 9, 16))
        self.assertEqual(grid["uncovered_cells"], 9)
        self.assertEqual(grid["walkable_cells"], 74)
        self.assertEqual([row["module"] for row in grid["placements"]], ["courtyard-room"] * 2)
        self.assertTrue(all(row[8] == "#" for row in grid["rows"]))
        route = report["routes"]["goals"][0]
        self.assertIs(route["reachable"], True)
        self.assertEqual((route["id"], route["steps"], route["distance_px"]), ("exit", 11, 160))
        self.assertEqual(route["route"][0], [1, 3])
        self.assertEqual(route["route"][-1], [15, 3])
        self.assertEqual(route["portal_transitions"], [{"id":"east-rune","from":[6,3],"to":[10,3],"step":6}])
        heatmap = report["routes"]["heatmap"]
        self.assertEqual(heatmap[3][1], 0)
        self.assertIsNone(heatmap[3][8])
        self.assertEqual(heatmap[3][10], 6)
        sight = {row["id"]: row for row in report["sight"]}
        self.assertIs(sight["same-courtyard"]["visible"], True)
        self.assertIs(sight["across-wall"]["visible"], False)
        self.assertEqual(sight["across-wall"]["blocker"], {"kind":"solid", "cells":[[7, 3]]})
        distribution = report["distribution"]
        self.assertEqual((distribution["enemies"], distribution["resources"]), (1, 1))
        volumes = {row["id"]: row for row in distribution["volumes"]}
        self.assertEqual((volumes["east-encounter"]["enemies"], volumes["arrival-safe"]["enemies"]), (1, 0))
        self.assertIs(report["replay_goal_gate"], True)

        replay = report["replay"]
        self.assertEqual(replay["goals_reached"], ["exit"])
        self.assertEqual(replay["resources_collected"], ["supply"])
        self.assertEqual(replay["respawn_position"], [4, 3])
        self.assertEqual(replay["final_position"], [15, 3])
        self.assertEqual(replay["blocked_attempts"], 0)
        contacts = [(row["step"], row["kind"], row["id"]) for row in replay["events"]]
        expected = [(0,"safe","arrival-safe"), (2,"trigger","walkthrough-trigger"),
                    (3,"checkpoint","return-pad"), (4,"resource","supply"),
                    (5,"respawn","return-pad"), (8,"portal","east-rune"),
                    (9,"secret","east-alcove"), (10,"encounter","east-encounter"),
                    (10,"enemy","lookout"), (13,"goal","exit")]
        ordering = [contacts.index(event) for event in expected]
        self.assertEqual(ordering, sorted(ordering))
        self.assertEqual(sum(kind == "resource" for _, kind, _ in contacts), 1)

        scene = self.home / "generated.json"
        scene.write_text(json.dumps(report["scene"], ensure_ascii=False), encoding="utf8")
        out = self.home / "frame"
        proc = subprocess.run([
            str(ENGINE), "scene-visual", "render", str(scene), "--out", str(out), "--time-ms", "0",
        ], cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
        self.assertEqual(proc.returncode, 0, (proc.stdout, proc.stderr))
        self.assertEqual(proc.stderr, b"")
        native = json.loads(proc.stdout)
        self.assertEqual((native["width"], native["height"]), (272, 144))
        self.assertEqual(native["rendering"], "native_cpu_rgba_nearest")
        technical = report["scene"]["visual"]["map"]
        with Image.open(out / "frame.png") as image:
            rgba = image.convert("RGBA")
            self.assertEqual(rgba.size, (272, 144))
            for x, y in ((2, 1), (8, 1)):
                color = technical["palette"][technical["rows"][y][x]]
                self.assertEqual(rgba.getpixel((x * 16 + 8, y * 16 + 8)), ImageColor.getcolor(color, "RGBA"))
            self.assertNotEqual(rgba.getpixel((40, 24)), rgba.getpixel((136, 24)))

    def test_source_wall_blocks_spawn_and_wrong_sight_expectation_fails_gate(self):
        root, spec = self.variant("wall")
        spec["features"]["spawn"] = [8, 3]
        self.write(root, spec)
        self.assertEqual(self.command(root, expected=2)["code"], "MR_BLOCKOUT_GEOMETRY")

        root, spec = self.variant("sight")
        spec["sight"][1]["visible"] = True
        self.write(root, spec)
        failed = self.command(root, expected=3)
        self.assertIs(failed["passed"], False)
        self.assertIs(failed["routes"]["goals"][0]["reachable"], True)
        self.assertIs(failed["sight"][1]["visible"], False)
        self.assertEqual(failed["replay"]["goals_reached"], ["exit"])

        root, spec = self.variant("disconnected")
        spec["features"]["portals"] = []
        spec["actions"] = []
        self.write(root, spec)
        failed = self.command(root, expected=3)
        self.assertIs(failed["passed"], False)
        self.assertIs(failed["routes"]["goals"][0]["reachable"], False)
        self.assertIsNone(failed["routes"]["heatmap"][3][15])

    def test_route_existence_does_not_hide_bad_replay_actions(self):
        root, spec = self.variant("route")
        spec["actions"] = ["left", "portal:east-rune"]
        self.write(root, spec)
        failed = self.command(root, expected=3)
        self.assertIs(failed["passed"], False)
        self.assertIs(failed["routes"]["goals"][0]["reachable"], True)
        self.assertIs(failed["replay_goal_gate"], False)
        replay = failed["replay"]
        self.assertEqual(replay["goals_reached"], [])
        self.assertEqual(replay["final_position"], [1, 3])
        self.assertEqual(replay["blocked_attempts"], 2)
        self.assertEqual([row["reason"] for row in replay["trace"]], ["collision", "portal_origin"])


if __name__ == "__main__":
    options = argparse.ArgumentParser(add_help=False)
    options.add_argument("engine", nargs="?")
    args, remaining = options.parse_known_args()
    if args.engine is not None:
        ENGINE = Path(args.engine).resolve()
    unittest.main(argv=[sys.argv[0], *remaining])
