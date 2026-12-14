"""Black-box contract for the measured agent response budget."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "demos/scene-visual/clareira.json"
ENGINE = ROOT / "build/engine"
CLI = ROOT / "tools/mossrail_efficiency_bench.py"


class EfficiencyTest(unittest.TestCase):
    def run_cli(self, engine):
        return subprocess.run([sys.executable, CLI, "--engine", engine], cwd=ROOT,
                              check=False, capture_output=True, timeout=30)

    def test_repeatable_equivalent_tasks(self):
        src = FIXTURE.read_bytes()
        r = self.run_cli(ENGINE)
        self.assertEqual(r.returncode, 0, r.stdout or r.stderr)
        self.assertFalse(r.stderr)
        self.assertEqual(r.stdout, self.run_cli(ENGINE).stdout)
        self.assertEqual(src, FIXTURE.read_bytes())
        result = json.loads(r.stdout)
        self.assertEqual(result["schema"], "mossrail.agent-efficiency/v1")
        self.assertIsNone(result["provider_tokens"])
        self.assertIsNone(result["tokenizer"])
        stats = {}
        for task in result["tasks"]:
            self.assertTrue(task["equivalent_answer"])
            self.assertRegex(task["answer_sha256"], r"^[0-9a-f]{64}$")
            for mode in ("verbose", "selective"):
                plan = task[mode]
                self.assertEqual(plan["calls"], sum(m["source"] == "cli_stdout" for m in plan["messages"]))
                self.assertEqual(plan["file_reads"], sum(m["source"] == "file_utf8" for m in plan["messages"]))
                self.assertEqual(plan["utf8_bytes"], sum(m["utf8_bytes"] for m in plan["messages"]))
                self.assertEqual(plan["estimate_ceil_utf8_bytes_per_4"],
                                 sum((m["utf8_bytes"] + 3) // 4 for m in plan["messages"]))
            v, s = task["verbose"], task["selective"]
            self.assertEqual(task["saved_utf8_bytes"], v["utf8_bytes"] - s["utf8_bytes"])
            self.assertEqual(task["saved_utf8_ppm"], task["saved_utf8_bytes"] * 1_000_000 // v["utf8_bytes"])
            self.assertEqual(task["additional_cli_calls"], s["calls"] - v["calls"])
            stats[task["id"]] = (task["answer_items"], s["calls"], s["utf8_bytes"] / v["utf8_bytes"])
        self.assertEqual(stats.keys(), {"scene.sprite_world_positions", "scene.changed_local_transforms",
                                       "ecs.query_without_world"})
        for task, items, calls, max_ratio in (
            ("scene.sprite_world_positions", 3, 2, .75), ("scene.changed_local_transforms", 2, 2, .05),
            ("ecs.query_without_world", 1, 1, .15),
        ):
            got_items, got_calls, ratio = stats[task]
            self.assertEqual((got_items, got_calls), (items, calls))
            self.assertLess(ratio, max_ratio)
        delta = next(x for x in result["tasks"] if x["id"] == "scene.changed_local_transforms")
        snapshot = delta["verbose"]["messages"][0]
        self.assertEqual(snapshot["utf8_bytes"], len(src))
        self.assertEqual(snapshot["sha256"], hashlib.sha256(src).hexdigest())

    def test_missing_engine_is_structured(self):
        r = self.run_cli(ROOT / "does-not-exist")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(json.loads(r.stdout)["ok"])


if __name__ == "__main__":
    unittest.main()
