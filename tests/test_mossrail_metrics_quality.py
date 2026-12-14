#!/usr/bin/env python3
"""Verify deduplication and integer rounding of observed quality metrics."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_metrics_quality import summarize


def event(kind, task="scene", at_ms=0, **details):
    return {"kind":kind, "task":task, "at_ms":at_ms, **details}


class QualityMetrics(unittest.TestCase):
    def test_empty_or_unrelated_has_zero_counts_and_no_visual_observation(self):
        expected = {"regressions":0, "requirements_met":0, "visual_consistency_ppm":None,
                    "bugs_found":0}
        self.assertEqual(summarize([]), expected)
        self.assertEqual(summarize([event("build", duration_ms=15)]), expected)

    def test_keys_deduplicate_per_task_and_per_kind(self):
        rows = [event(kind, task, time, key=key) for kind, task, time, key in [
            ("regression", "scene", 0, "pose"),
            ("regression", "scene", 5, "pose"),
            ("regression", "sprite", 6, "pose"),
            ("requirement_met", "scene", 7, "pose"),
            ("requirement_met", "scene", 9, "pose"),
            ("bug", "scene", 11, "pose"),
            ("bug", "scene", 12, "pivot"),
            ("bug", "scene", 14, "pivot"),
            ("bug", "sprite", 15, "pivot"),
        ]]
        before = deepcopy(rows)
        expected = {"regressions":2, "requirements_met":1, "visual_consistency_ppm":None,
                    "bugs_found":3}
        self.assertEqual(summarize(rows), expected)
        self.assertEqual(summarize(reversed(rows)), expected)
        self.assertEqual(rows, before)

    def test_visual_mean_counts_zero_repeated_scores_and_rounds_down(self):
        rows = [event("visual", score_ppm=0), event("visual", at_ms=2, score_ppm=1000000),
                event("visual", task="sprite", at_ms=3, score_ppm=1000000)]
        self.assertEqual(summarize(rows[:1])["visual_consistency_ppm"], 0)
        self.assertEqual(summarize(rows)["visual_consistency_ppm"], 666666)


if __name__ == "__main__":
    unittest.main()
