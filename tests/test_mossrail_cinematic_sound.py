#!/usr/bin/env python3
"""Actual local WAV byte-mix tests for the cinematic timeline."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_cinematic_sound import MAX_WAV, mix
from mossrail_cinematic_timeline import schedule
from mossrail_document import Fault, Workspace


def fixture_wav(path, src, rate=24_000, channels=1):
    with wave.open(str(path), "wb") as out:
        out.setparams((channels, 2, rate, 0, "NONE", "not compressed"))
        out.writeframes(struct.pack("<" + "h" * len(src), *src))


class SoundTest(unittest.TestCase):
    def setUp(self):
        scope = tempfile.TemporaryDirectory(prefix="mossrail-cinematic-audio-")
        self.addCleanup(scope.cleanup)
        self.root = Path(scope.name)
        self.project = self.root / "project"
        self.project.mkdir()
        self.stage = self.root / "out"
        self.stage.mkdir()
        self.shots = {
            "a": {"duration_ms": 200, "next": "b", "choices": {}, "audio": []},
            "b": {"duration_ms": 100, "next": None, "choices": {}, "audio": []},
        }

    def run_mix(self, stage=None):
        with Workspace(self.project, "/unused/native", read_only=True) as workspace:
            return mix(workspace, self.shots, schedule(self.shots, "a", {}, 10), stage or self.stage)

    def pcm(self):
        with wave.open(str(self.stage / "audio.wav"), "rb") as data:
            self.assertEqual((data.getnchannels(), data.getsampwidth(), data.getframerate()), (1, 2, 24_000))
            raw = data.readframes(data.getnframes())
            return struct.unpack("<" + "h" * data.getnframes(), raw)

    def test_explicit_silence_with_full_timeline_and_zero_cues(self):
        report = self.run_mix()
        self.assertEqual(report["duration_ms"], 300)
        self.assertEqual(report["pcm_samples"], 7200)
        self.assertEqual(report["clip_count"], 0)
        self.assertEqual(report["cues"], [{"index": index, "amplitude_ppm": 0} for index in range(3)])
        self.assertTrue(all(value == 0 for value in self.pcm()))

    def test_nearest_resample_gain_offset_determinism_and_shot_truncation(self):
        fixture_wav(self.project / "voice.wav", [1000] * 1600, rate=8_000)
        self.shots["a"]["audio"].append({"path": "voice.wav", "offset_ms": 199, "gain_pct": 50})
        report = self.run_mix()
        data = self.pcm()
        self.assertEqual(data[4775:4801], (0, *([500] * 24), 0))
        self.assertEqual(report["cues"], [{"index": 0, "amplitude_ppm": 0},
            {"index": 1, "amplitude_ppm": 500 * 1_000_000 // 32768}, {"index": 2, "amplitude_ppm": 0}])
        second = self.root / "again"
        second.mkdir()
        self.assertEqual(self.run_mix(second), report)
        self.assertEqual((self.stage / "audio.wav").read_bytes(), (second / "audio.wav").read_bytes())

    def test_nearest_picks_actual_source_indices(self):
        fixture_wav(self.project / "voice.wav", [100, 200, -300], rate=8_000)
        self.shots["a"]["audio"] = [{"path": "voice.wav", "offset_ms": 0, "gain_pct": 100}]
        self.run_mix()
        self.assertEqual(self.pcm()[:10], (100, 100, 200, 200, 200, -300, -300, -300, -300, 0))

    def test_stereo_downmix_and_signed_overlap_saturation(self):
        fixture_wav(self.project / "left.wav", [32767, 32765, -32768, -32766], channels=2)
        fixture_wav(self.project / "clip.wav", [1000, -1000])
        self.shots["a"]["audio"] = [{"path": name, "offset_ms": 0, "gain_pct": 100}
                                     for name in ("left.wav", "clip.wav")]
        report = self.run_mix()
        self.assertEqual(self.pcm()[:3], (32767, -32768, 0))
        self.assertEqual(report["clipped_samples"], 2)
        self.assertEqual(report["cues"][0]["amplitude_ppm"], 1_000_000)

    def test_untrusted_truncated_oversized_and_excess_clips_no_output(self):
        fixture_wav(self.project / "sound.wav", [1000] * 24)
        (self.project / "broken.wav").write_bytes((self.project / "sound.wav").read_bytes()[:-2])
        (self.project / "alias.wav").symlink_to(self.project / "sound.wav")
        with (self.project / "huge.wav").open("wb") as output:
            output.truncate(MAX_WAV + 1)
        for path, offset, gain, count in (
            ("../missing.wav", 0, 100, 1), ("sound.wav", 200, 100, 1), ("sound.wav", 0, True, 1),
            ("sound.wav", 0, 100, 17), ("broken.wav", 0, 100, 1), ("huge.wav", 0, 100, 1),
            ("alias.wav", 0, 100, 1),
        ):
            self.shots["a"]["audio"] = [{"path": path, "offset_ms": offset, "gain_pct": gain}] * count
            with self.assertRaises(Fault) as rejected:
                self.run_mix()
            self.assertEqual(rejected.exception.data["code"], "MR_CINEMA_AUDIO")
            self.assertFalse((self.stage / "audio.wav").exists())


if __name__ == "__main__":
    unittest.main()
