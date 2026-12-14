#!/usr/bin/env python3
"""Test typed VFX and behavior outputs and actual native recipe consumption."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave

from runtime_scene_effects import SOURCE, fixture, write

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else ROOT / "build/engine"
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_document import Fault
from mossrail_visual_profile_effects import BEHAVIOR_SCHEMA, INTENTS, behavior, vfx


OUTPUT = {"x": 86, "y": 120, "light": True, "radius": 60, "power": .9,
          "r": 255, "g": 230, "b": 154, "particles": True, "rate": 37.0,
          "audio": True, "midi": 57, "level": .3}


class ProfileEffectsTest(unittest.TestCase):
    def test_exact_native_recipe(self):
        self.assertEqual(vfx(OUTPUT), {
            "version": 1, "anchor": [86, 120], "light": True, "radius": 60, "power": .9,
            "color": "#ffe69a", "particles": True, "rate": 37, "audio": True, "midi": 57, "level": .3,
        })
        self.assertIs(type(vfx(OUTPUT)["rate"]), int)

    def test_strict_access_and_numeric_ranges(self):
        for patch in ({"x": 1_000_001}, {"y": float("nan")}, {"radius": 3},
                      {"power": 1.1}, {"r": 1.5}, {"g": True}, {"b": 256},
                      {"level": .51}, {"rate": 49}, {"rate": 2.5}, {"midi": 23},
                      {"light": 1}, {"particles": 0}, {"audio": None}, {"extra": False}):
            with self.assertRaises(Fault) as fault:
                vfx({**OUTPUT, **patch})
            self.assertEqual(fault.exception.data["code"], "MR_PROFILE_EFFECTS")
        with self.assertRaises(Fault):
            vfx({key: value for key, value in OUTPUT.items() if key != "audio"})

    def test_behavior_is_typed_and_disabled_forces_idle(self):
        for index, intent in enumerate(INTENTS):
            self.assertEqual(behavior({"enabled": True, "intent": float(index), "priority": 57.5}),
                             {"schema": BEHAVIOR_SCHEMA, "enabled": True, "intent": intent, "priority": 57.5})
        disabled = behavior({"enabled": False, "intent": 5, "priority": 0})
        self.assertEqual(disabled["intent"], "idle")
        for patch in ({"intent": 8}, {"intent": 2.5}, {"enabled": 1}, {"priority": -1},
                      {"priority": float("inf")}, {"operation": "extra"}):
            with self.assertRaises(Fault) as fault:
                behavior({"enabled": True, "intent": 2, "priority": 15, **patch})
            self.assertEqual(fault.exception.data["code"], "MR_PROFILE_EFFECTS")

    def test_native_consumes_recipe_pixels_and_pcm_only(self):
        with tempfile.TemporaryDirectory(prefix="mossrail-effect-profile-") as directory:
            root = Path(directory)
            project = root / "fixture"
            fixture(project)

            def render(name, scene):
                write(project / SOURCE, scene)
                output = root / name
                complete = subprocess.run([str(ENGINE), "--project", str(project), "--frames", "31",
                    "--capture", "1", "--scale", "1", "--out", str(output)], capture_output=True,
                    text=True, timeout=25)
                self.assertEqual(complete.returncode, 0, complete.stderr)
                with wave.open(str(output / "audio.wav"), "rb") as audio:
                    pcm = audio.readframes(audio.getnframes())
                return (output / "screenshot.png").read_bytes(), pcm, json.loads(
                    (output / "telemetry.json").read_text())["frames"]

            scene = {"version": 1, "nodes": []}
            baseline = render("base", scene)
            authored = render("effect", {**scene, "editor_effects": vfx(OUTPUT)})
            self.assertNotEqual(authored[0], baseline[0])
            self.assertNotEqual(authored[1], baseline[1])
            self.assertEqual(authored[2], baseline[2])


if __name__ == "__main__":
    unittest.main()
