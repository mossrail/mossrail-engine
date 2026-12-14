#!/usr/bin/env python3
"""Deterministic in-memory shader CAS and failed-driver retention tests."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
from mossrail_shader_session import Session


class ShaderSessionTest(unittest.TestCase):
    def test_bad_candidate_keeps_exact_previously_validated_report(self):
        calls = []
        issued = []

        def compile_targets(recipe):
            calls.append(recipe)
            if recipe["kind"] == "broken":
                raise Fault("SHADER_LINK", "Link did not pass for the current target.", target="es300")
            result = {"targets": [{"name": "es300", "linked": True}], "recipe": recipe["kind"]}
            issued.append(result)
            return result

        session = Session(compile_targets)
        first_rejection = session.apply({"kind": "broken"}, None)
        self.assertEqual((first_rejection["accepted"], first_rejection["revision"], first_rejection["active"]),
                         (False, None, None))
        self.assertEqual(first_rejection["diagnostic"]["code"], "SHADER_LINK")
        first = session.apply({"kind": "stable", "metadata": {"b": 2, "a": 1}}, None)
        self.assertTrue(first["accepted"])
        revision = first["revision"]
        first["active"]["targets"][0]["linked"] = False
        issued[0]["targets"][0]["linked"] = False
        same = session.apply({"metadata": {"a": 1, "b": 2}, "kind": "stable"}, revision)
        self.assertEqual(len(calls), 2)
        self.assertTrue(same["active"]["targets"][0]["linked"])
        bad = session.apply({"kind": "broken"}, revision)
        self.assertEqual(bad["active"], same["active"])
        self.assertEqual(bad["revision"], revision)
        self.assertEqual(bad["diagnostic"]["target"], "es300")
        stale = session.apply({"kind": "other"}, "a" * 64)
        self.assertEqual(stale["diagnostic"]["code"], "MR_SHADER_REVISION")
        self.assertEqual(stale["active"], same["active"])
        self.assertEqual(len(calls), 3)

    def test_two_concurrent_updates_see_one_cas_winner(self):
        attempts = []
        barrier = threading.Barrier(2)

        def builder(recipe):
            attempts.append(recipe["kind"])
            return {"validated": recipe["kind"]}

        session = Session(builder)
        initial = session.apply({"kind": "initial"}, None)
        self.assertTrue(initial["accepted"])

        def attempt(name):
            barrier.wait(timeout=3)
            return session.apply({"kind": name}, initial["revision"])

        with ThreadPoolExecutor(max_workers=2) as pool:
            receipts = list(pool.map(attempt, ("candidate-a", "candidate-b")))
        winner, = [report for report in receipts if report["accepted"]]
        denied, = [report for report in receipts if not report["accepted"]]
        self.assertEqual(attempts, ["initial", winner["active"]["validated"]])
        self.assertEqual(denied["active"], winner["active"])
        self.assertEqual(denied["revision"], winner["revision"])
        self.assertEqual(denied["diagnostic"]["code"], "MR_SHADER_REVISION")

    def test_builder_cannot_change_recipe_and_bad_types_rejected(self):
        def mutate(recipe):
            recipe["layers"].append("new")
            return {"linked": True}

        session = Session(mutate)
        authored = {"layers": ["old"]}
        report = session.apply(authored, None)
        self.assertFalse(report["accepted"])
        self.assertEqual(report["diagnostic"]["code"], "MR_SHADER_BUILD")
        self.assertEqual(authored, {"layers": ["old"]})
        for bad in ({"value": float("nan")}, {"value": object()}, {1: "not a string"}):
            report = session.apply(bad, None)
            self.assertEqual(report["diagnostic"]["code"], "MR_SHADER_SESSION")
            self.assertIsNone(report["active"])


if __name__ == "__main__":
    unittest.main()
