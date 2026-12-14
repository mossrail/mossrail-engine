"""Timing aggregation arithmetic, isolation, and missing-value cases."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_metrics_times import summarize


def mark(task, at, kind):
    return {"task": task, "at_ms": at, "kind": kind}


class TimesTest(unittest.TestCase):
    def test_incomplete_pairs_never_cross_task(self):
        value = summarize(iter([mark("alpha", 8, "task_started"),
                                mark("beta", 10, "first_playable"),
                                mark("beta", 12, "implementation_completed")]))
        self.assertEqual(len(value), 6)
        self.assertTrue(all(v is None for v in value.values()))

    def test_earliest_per_task_and_sum_not_wall_clock(self):
        events = [
            mark("one", 119, "first_playable"),
            mark("one", 110, "task_started"),
            mark("one", 100, "task_started"),
            mark("one", 121, "implementation_completed"),
            mark("one", 127, "implementation_completed"),
            mark("two", 362, "first_playable"),
            mark("two", 340, "task_started"),
            mark("two", 360, "first_playable"),
            mark("three", 1000, "task_started"),
        ]
        for order in (events, reversed(events)):
            value = summarize(order)
            self.assertEqual(value["time_to_first_game_ms"], 39)
            self.assertEqual(value["implementation_time_ms"], 21)

    def test_weighted_runtime_and_peak_across_builds_and_runs(self):
        value = summarize([
            {"kind": "build", "duration_ms": 8, "memory_bytes": 2048, "executable_bytes": 910},
            {"kind": "build", "duration_ms": 33, "memory_bytes": 128, "executable_bytes": 1024},
            {"kind": "runtime", "frames": 1, "duration_ms": 10, "memory_bytes": 4096},
            {"kind": "runtime", "frames": 3, "duration_ms": 1501, "memory_bytes": 64},
        ])
        self.assertEqual(value["build_time_ms"], 41)
        self.assertEqual(value["runtime_fps_milli"], 4_000_000 // 1511)
        self.assertEqual(value["peak_memory_bytes"], 4096)
        self.assertEqual(value["executable_size_bytes"], 1024)

    def test_measured_zero_not_missing(self):
        value = summarize([mark("same", 3, "task_started"), mark("same", 3, "first_playable"),
                           {"kind": "runtime", "frames": 0, "duration_ms": 5, "memory_bytes": 0}])
        self.assertEqual(value["time_to_first_game_ms"], 0)
        self.assertEqual(value["runtime_fps_milli"], 0)
        self.assertEqual(value["peak_memory_bytes"], 0)
        self.assertIsNone(value["executable_size_bytes"])
        self.assertIsNone(value["build_time_ms"])


if __name__ == "__main__":
    unittest.main()
