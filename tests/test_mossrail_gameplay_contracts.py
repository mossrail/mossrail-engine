#!/usr/bin/env python3
"""Check explicit reference binding using a native game trace and small edge cases."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"tools"))
from mossrail_document import Fault
from mossrail_gameplay_contracts import evaluate

ENGINE = ROOT/"build/engine"
DEMO = ROOT/"demos/portable/ronda-neon"


def check(required=(), story=(), objects=()):
    return {"kind": "references", "id": "fixture", "required_entities": list(required),
            "narrative": [{"entity": entity, "event": event} for entity, event in story],
            "objects": [{"entity": entity, "reachable_via_event": event} for entity, event in objects]}


class References(unittest.TestCase):
    def test_native_ronda_keeper_explicit_event(self):
        with tempfile.TemporaryDirectory(prefix="mossrail-gameplay-refs-") as temp:
            p = subprocess.run([str(ENGINE), "--project", str(DEMO/"project.json"), "--input", str(DEMO/"input.json"),
                                "--frames", "200", "--headless", "1", "--out", temp], cwd=ROOT, timeout=20,
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            frames = json.loads((Path(temp)/"telemetry.json").read_bytes())["frames"]
        outcome = evaluate(frames, check(
            required=["keeper", "player"], story=[("keeper", "interact")],
            objects=[("keeper", "interact"), ("player", None)])
        )
        self.assertTrue(outcome["passed"])
        self.assertEqual(outcome["evidence"]["narrative"], [
            {"entity": "keeper", "event": "interact", "passed": True, "status": "observed", "frame": 19}
        ])
        self.assertEqual([x["status"] for x in outcome["evidence"]["objects"]],
                         ["observed_link", "observed_entity_only"])
        self.assertEqual(outcome["evidence"]["objects"][0]["event_frame"], 19)
        missing = evaluate(frames, check(story=[("player", "goal"), ("player", "interact")]))
        self.assertFalse(missing["passed"])
        self.assertEqual([x["status"] for x in missing["evidence"]["narrative"]], ["unobserved_link"] * 2)

    def test_presence_event_and_binding_misses_are_distinct(self):
        frames = [
            {"frame": 0, "entities": [{"id": "artifact"}], "events": []},
            {"frame": 1, "entities": [{"id": "player"}], "events": [
                {"type": "collection", "item": "artifact"},
                {"type": "interact", "text": "artifact", "target": ["artifact"]}]},
        ]
        expected = check(required=["missing"], story=[("artifact", "collection"), ("artifact", "interact"),
                                                        ("artifact", "unknown")],
                         objects=[("artifact", "collection"), ("never", None)])
        outcome = evaluate(frames, expected)
        self.assertFalse(outcome["passed"])
        e = outcome["evidence"]
        self.assertEqual(e["required_entities"][0]["status"], "unobserved_entity")
        self.assertEqual([x["status"] for x in e["narrative"]],
                         ["unobserved_same_frame", "unobserved_link", "unobserved_event"])
        self.assertEqual([x["status"] for x in e["objects"]], ["observed_link", "unobserved_entity"])
        self.assertEqual((e["objects"][0]["entity_frame"], e["objects"][0]["event_frame"]), (0, 1))

    def test_invalid_schema_rejected(self):
        frames = [{"frame": 0, "entities": [{"id": "actor"}], "events": []}]
        for trace, choices in (
            (frames, check()), (frames, check(required=["actor", "actor"])),
            (frames, check(objects=[("actor", True)])), (frames + frames, check(required=["actor"])),
            (frames, {**check(required=["actor"]), "extra": False}),
        ):
            with self.subTest(choices=choices), self.assertRaises(Fault) as result:
                evaluate(trace, choices)
            self.assertEqual(result.exception.data["code"], "MR_GAMEPLAY_SCHEMA")


if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-") and Path(sys.argv[1]).is_file():
        ENGINE = Path(sys.argv.pop(1)).resolve()
    unittest.main()
