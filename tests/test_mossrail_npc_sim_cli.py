"""Run the real NPC simulation CLI against an authored watchpost scenario."""

import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCENARIO = ROOT / "fixtures/npc-simulation/watchpost.json"
MODES = {"hfsm", "behavior-tree", "utility", "decision-tree"}


class WatchpostSimulation(unittest.TestCase):
    def setUp(self):
        self.source = SCENARIO.read_bytes()
        self.scenario = json.loads(self.source)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.fixture = self.root / "watchpost.json"

    def run_scenario(self, scenario=None, *, goal=True, code=0):
        raw = self.source if scenario is None else json.dumps(scenario).encode()
        self.fixture.write_bytes(raw)
        proc = subprocess.run(
            [ROOT / "mossrail", "--workspace", self.root,
             "npc", "simulate", "--scenario", self.fixture.name, *(["--require-goal"] if goal else [])],
            cwd=self.root, stdin=subprocess.DEVNULL, capture_output=True, timeout=25,
        )
        self.assertEqual(code, proc.returncode, (proc.stdout, proc.stderr))
        self.assertEqual(raw, self.fixture.read_bytes())
        self.assertEqual(self.source, SCENARIO.read_bytes())
        self.assertEqual({self.fixture.name}, {file.name for file in self.root.iterdir()})
        return json.loads(proc.stdout or proc.stderr)

    @staticmethod
    def actors(report, tick):
        return {row["id"]: row for row in report["frames"][tick]["actors"]}

    def test_progress_formation_schedule_and_trace_are_deterministic(self):
        report = self.run_scenario()
        self.assertEqual(report, self.run_scenario())
        self.assertEqual("mossrail.npc-simulation-report/v1", report["schema"])
        self.assertTrue(report["passed"])
        self.assertEqual(self.scenario["goal"]["at"], report["goal"]["at"])
        self.assertTrue(report["goal"]["reached"])
        self.assertGreaterEqual(report["goal"]["first_tick"], 0)
        self.assertEqual(list(range(self.scenario["ticks"])), [row["tick"] for row in report["frames"]])
        first = self.actors(report, 0)
        modes = {row["decision"]["mode"] for row in first.values()}
        self.assertEqual(MODES, modes)
        guide = [self.actors(report, tick)["guide"] for tick in range(len(report["frames"]))]
        escort = [self.actors(report, tick)["escort"] for tick in range(len(report["frames"]))]
        self.assertGreaterEqual(sum(row["after"] != row["before"] for row in guide), 7)
        self.assertEqual(6, report["goal"]["first_tick"])
        self.assertTrue(any(row["decision"]["selected_intent"] == "form"
                            and row["after"] != row["before"] for row in escort))
        self.assertEqual([[row["after"][0] - 1, row["after"][1] + 1] for row in guide],
                         [row["after"] for row in escort])
        self.assertEqual("rest", self.actors(report, 5)["sentry"]["decision"]["intent"])
        for tick in range(len(report["frames"])):
            positions = [row["after"] for row in self.actors(report, tick).values()]
            self.assertEqual(len(positions), len({tuple(p) for p in positions}))
            for x, y in positions:
                self.assertEqual(".", self.scenario["rows"][y][x])

    def test_wall_blocks_vision_but_sound_then_expires_from_memory(self):
        report = self.run_scenario()
        listener = lambda tick: self.actors(report, tick)["listener"]
        first = listener(0)
        self.assertNotIn("bell", first["senses"]["visible"])
        self.assertIn("bell", first["senses"]["heard"])
        self.assertEqual([6, 4], first["senses"]["memory"]["bell"]["at"])
        second = listener(1)
        self.assertNotIn("bell", second["senses"]["heard"])
        self.assertEqual(first["senses"]["memory"]["bell"], second["senses"]["memory"]["bell"])
        self.assertIn("bell", listener(2)["senses"]["memory"])
        self.assertNotIn("bell", listener(3)["senses"]["memory"])

    def test_disconnected_walkable_goal_fails_the_explicit_gate(self):
        scenario = copy.deepcopy(self.scenario)
        for y in (1, 2):
            row = scenario["rows"][y]
            scenario["rows"][y] = row[:4] + "#" + row[5:]
        result = self.run_scenario(scenario, code=3)
        self.assertFalse(result["goal"]["reached"])
        self.assertIsNone(result["goal"]["first_tick"])
        self.assertEqual(result, self.run_scenario(scenario, goal=False))


if __name__ == "__main__":
    unittest.main()
