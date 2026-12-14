#!/usr/bin/env python3
"""Metrics usage tests with synthetic normalized local event streams."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_metrics_usage import summarize


class UsageTest(unittest.TestCase):
    def test_missing_measurements_and_zero_observations_are_distinct(self):
        missing = summarize(iter(()))
        self.assertEqual(missing, {
            "tokens_input": None, "tokens_output": None, "tokens_total": None, "api_calls": 0,
            "api_errors": 0, "correction_attempts": 0, "human_interventions": 0,
            "tasks_succeeded": 0, "tasks_failed": 0, "costs_micros_by_currency": {},
        })
        zero = summarize([
            {"kind": "tokens", "input": 0, "output": 0},
            {"kind": "cost", "currency": "BRL", "amount_micros": 0},
        ])
        self.assertEqual((zero["tokens_input"], zero["tokens_output"], zero["tokens_total"]), (0, 0, 0))
        self.assertEqual(zero["costs_micros_by_currency"], {"BRL": 0})

    def test_task_and_instrumentation_counts(self):
        stream = [
            {"kind": "task_started", "task": "A"},
            {"kind": "task_started", "task": "B"},
            {"kind": "api_call", "task": "A", "ok": False},
            {"kind": "api_call", "task": "B", "ok": True},
            {"kind": "api_call", "task": "A", "ok": True},
            {"kind": "tokens", "task": "B", "input": 10, "output": 100},
            {"kind": "tokens", "task": "A", "input": 20, "output": 40},
            {"kind": "correction", "task": "A"},
            {"kind": "human_intervention", "task": "B"},
            {"kind": "correction", "task": "B"},
            {"kind": "task_finished", "task": "A", "success": True},
            {"kind": "task_finished", "task": "B", "success": False},
            {"kind": "task_started", "task": "C"},
        ]
        result = summarize(iter(stream))
        self.assertEqual((result["tokens_input"], result["tokens_output"], result["tokens_total"]), (30, 140, 170))
        self.assertEqual((result["api_calls"], result["api_errors"]), (3, 1))
        self.assertEqual((result["correction_attempts"], result["human_interventions"]), (2, 1))
        self.assertEqual((result["tasks_succeeded"], result["tasks_failed"]), (1, 1))

    def test_currency_order_and_large_integer_precision_without_fx(self):
        value = (1 << 53) + 1
        events = [{"kind": "cost", "currency": currency, "amount_micros": units}
                  for currency, units in (("USD", value), ("JPY", 40), ("BRL", 12), ("USD", 11))]
        amounts = summarize(events)["costs_micros_by_currency"]
        self.assertEqual(list(amounts), ["BRL", "JPY", "USD"])
        self.assertEqual(amounts, {"USD": value + 11, "JPY": 40, "BRL": 12})
        self.assertTrue(all(type(n) is int for n in amounts.values()))


if __name__ == "__main__":
    unittest.main()
