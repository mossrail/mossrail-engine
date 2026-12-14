#!/usr/bin/env python3
"""Sample-addressed audio scheduling over actual local native game events."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else ROOT / "build/engine"
PROJECT = ROOT / "demos/portable/ronda-neon"
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_audio_automation import schedule
from mossrail_document import Fault


def source(name, **values):
    return {"id": name, "duration_ms": 1000, **values}


class AutomationTest(unittest.TestCase):
    def test_actual_native_events_address_and_bound_fades(self):
        with tempfile.TemporaryDirectory(prefix="mossrail-audio-events-") as directory:
            output = Path(directory) / "run"
            run = subprocess.run([ENGINE, "--project", PROJECT, "--input", PROJECT / "input.json", "--headless",
                                  "1", "--frames", "200", "--out", output], capture_output=True, timeout=15)
            self.assertEqual(run.returncode, 0, run.stderr)
            telemetry = json.loads((output / "telemetry.json").read_bytes())
        self.assertIn({"type": "interact", "actor": "keeper"}, telemetry["frames"][19]["events"])
        self.assertIn({"type": "goal"}, telemetry["frames"][178]["events"])
        sources = [source("intro", start_ms=125, duration_ms=250, fade_in_ms=20),
                   source("speaker", event="interact", start_ms=100),
                   source("closing", event="goal", fade_in_ms=500, fade_out_ms=500),
                   source("missing", event="not-observed")]
        before = deepcopy(sources)
        result = schedule(sources, telemetry, 48000, 160000)
        self.assertEqual(result, [
            {"source": "intro", "start": 6000, "samples": 12000, "fade_in": 960, "fade_out": 0,
             "event_frame": None, "jitter": 0},
            {"source": "speaker", "start": 20000, "samples": 48000, "fade_in": 0, "fade_out": 0,
             "event_frame": 19, "jitter": 0},
            {"source": "closing", "start": 142400, "samples": 17600, "fade_in": 17600, "fade_out": 17600,
             "event_frame": 178, "jitter": 0},
        ])
        self.assertEqual(sources, before)

    def test_first_event_only_missing_no_fallback_and_exact_fractional_frame(self):
        telemetry = {"version": 1, "frame_count": 4, "fps": 59, "frames": [
            {"frame": 0, "events": []}, {"frame": 1, "events": [{"type": "target"}]},
            {"frame": 2, "events": [{"type": "target"}]}, {"frame": 3, "events": []},
        ]}
        result = schedule([source("event", event="target"), source("missing", event="missing"),
                           source("outside", start_ms=1000)], telemetry, 48000, 12000)
        self.assertEqual(len(result), 1)
        self.assertEqual((result[0]["event_frame"], result[0]["start"]), (1, 48000 // 59))
        self.assertEqual(schedule([source("event", event="target")], None, 48000, 12000), [])

    def test_seeded_jitter_is_signed_clamped_and_order_independent(self):
        voices = [source("a", start_ms=100, seed=13, jitter_ms=90),
                  source("b", start_ms=100, seed=13, jitter_ms=90)]
        original = schedule(voices, None, 48000, 68000)
        self.assertEqual(original, schedule(voices, None, 48000, 68000))
        self.assertEqual(original[::-1], schedule(voices[::-1], None, 48000, 68000))
        for event in original:
            self.assertEqual(event["start"] - 4800, event["jitter"])
            self.assertEqual(event["jitter"] % 48, 0)
            self.assertLessEqual(abs(event["jitter"]), 4320)
        seeds = [source("pulse", start_ms=5, jitter_ms=90, seed=seed) for seed in range(15)]
        choices = [schedule([entry], None, 48000, 68000)[0] for entry in seeds]
        self.assertTrue(any(entry["start"] == 0 and entry["jitter"] == -240 for entry in choices))
        self.assertTrue(any(entry["jitter"] > 0 for entry in choices))

    def test_reject_invalid_or_incomplete_reports_and_source_times(self):
        good = source("a")
        for sources, telemetry, frames in (
            ([good, good], None, 400),
            ([source("a", fade_out_ms=-1)], None, 400),
            ([source("a", seed=True)], None, 400),
            ([source("a", event=None)], None, 400),
            ([good], None, 576001),
            ([good], {"version": 1, "fps": 60, "frame_count": 2, "frames": [
                {"frame": 0, "events": []}, {"frame": 2, "events": []}]}, 400),
        ):
            with self.assertRaises(Fault) as err:
                schedule(sources, telemetry, 48000, frames)
            self.assertEqual(err.exception.data["code"], "MR_AUDIO_AUTOMATION")


if __name__ == "__main__":
    unittest.main()
