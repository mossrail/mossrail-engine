"""Exact branch replay, global frame ticks and rejection of invalid graphs."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_cinematic_timeline import schedule
from mossrail_document import Fault


def shot(duration, nxt=None, **choices):
    return {"duration_ms": duration, "next": nxt, "choices": choices}


class Timeline(unittest.TestCase):
    def denied(self, *args):
        with self.assertRaises(Fault) as exc:
            schedule(*args)
        self.assertEqual(exc.exception.data["code"], "MR_CINEMATIC_TIMELINE")

    def test_exact_branch_and_global_samples_across_boundaries(self):
        graph = {"intro": shot(401, None, choose_left="left", choose_right="right"),
                 "left": shot(100, "ending"), "right": shot(90, "ending"),
                 "ending": shot(501)}
        choices = {"intro": "choose_right"}
        result = schedule(graph, "intro", choices, 4)
        self.assertEqual(result["shots"], [{"id": "intro", "start_ms": 0, "frames": [0, 1]},
                                           {"id": "right", "start_ms": 401, "frames": []},
                                           {"id": "ending", "start_ms": 491, "frames": [2, 3]}])
        self.assertEqual(result["frames"][2], {"index": 2, "shot": "ending", "time_ms": 500, "local_ms": 9})
        self.assertEqual(result["duration_ms"], 992)
        self.assertEqual(result["choices"], choices)

    def test_exact_boundary_and_budget(self):
        graph = {"a": shot(500, "b"), "b": shot(500)}
        self.assertEqual([f["shot"] for f in schedule(graph, "a", {}, 2)["frames"]], ["a", "b"])
        self.assertEqual(len(schedule({"a": shot(2000)}, "a", {}, 24)["frames"]), 48)
        self.denied({"a": shot(2001)}, "a", {}, 24)

    def test_false_start_invalid_refs_and_unused_or_missing_choice(self):
        graph = {"a": shot(500, right="b"), "b": shot(500), "unused": shot(1, "unused")}
        self.denied(graph, "missing", {}, 4)
        self.denied(graph, "a", {"a": "right"}, 4)
        self.denied({**graph, "unused": shot(1, "nonexistent")}, "a", {"a": "right"}, 4)
        graph.pop("unused")
        self.denied(graph, "a", {}, 4)
        self.denied(graph, "a", {"a": "not-known"}, 4)
        self.denied(graph, "a", {"a": "right", "b": "unused"}, 4)


if __name__ == "__main__":
    unittest.main()
