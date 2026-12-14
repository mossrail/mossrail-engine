#!/usr/bin/env python3
"""Small, deterministic checks for cumulative managed session limits."""
from contextlib import contextmanager
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
from mossrail_managed_budget import ManagedBudget


class Slots:
    enters = 0
    exits = 0

    @contextmanager
    def acquire(self):
        self.enters += 1
        if self.enters == 1:
            raise Fault("MR_TEST_BUSY", "Controlled slot denial.")
        try:
            yield
        finally:
            self.exits += 1


class Budget(unittest.TestCase):
    def setUp(self):
        self.slots = Slots()
        self.budget = ManagedBudget(self.slots)

    def denied(self, code, action, *args):
        with self.assertRaises(Fault) as result:
            action(*args)
        self.assertEqual(result.exception.data["code"], code)

    def native(self):
        with self.budget.native():
            pass

    def test_all_frames_count_and_first_terminal_fault_is_latched(self):
        for _ in range(128):
            self.budget.frame(1)
        self.denied("MR_BUDGET_FRAMES", self.budget.frame, 1)
        self.denied("MR_BUDGET_FRAMES", self.budget.response, 1)
        self.denied("MR_BUDGET_FRAMES", self.native)
        self.assertEqual(self.slots.enters, 0)

    def test_cumulative_input_ceiling(self):
        for _ in range(16):
            self.budget.frame(1024 * 1024)
        self.denied("MR_BUDGET_INPUT", self.budget.frame, 1)
        self.denied("MR_BUDGET_INPUT", self.budget.response, 1)

    def test_cumulative_output_ceiling(self):
        self.budget.response(16 * 1024 * 1024 - 1)
        self.budget.response(1)
        self.denied("MR_BUDGET_OUTPUT", self.budget.response, 1)
        self.denied("MR_BUDGET_OUTPUT", self.budget.frame, 1)

    def test_busy_attempts_count_but_native_limit_does_not_close_transport(self):
        self.denied("MR_TEST_BUSY", self.native)
        for _ in range(31):
            self.native()
        self.denied("MR_BUDGET_NATIVE_CALLS", self.native)
        self.assertEqual((self.slots.enters, self.slots.exits), (32, 31))
        self.budget.frame(1)
        self.budget.response(1)


if __name__ == "__main__":
    unittest.main()
