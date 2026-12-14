#!/usr/bin/env python3
"""Clock-free synchronization tests for bounded async save admission."""
from pathlib import Path
import sys
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_save_async import SaveQueue
from mossrail_save_model import SaveFault


def payload(value=1):
    return {"version": 2, "profile": {"id": "owner", "settings": {},
                                     "preferences": {"tracks": [value]}}, "worlds": {}}


class StoreFixture:
    """A deterministic worker gate and minimal store contract, no fake Future."""

    def __init__(self, block=True):
        self.gate = threading.Event()
        self.arrived = threading.Event()
        if not block:
            self.gate.set()
        self.calls = []
        self.rev = 0

    def commit(self, scope, owner, slot, raw, expected=None):
        self.calls.append((threading.get_ident(), scope, owner, slot, raw, expected))
        self.arrived.set()
        if not self.gate.wait(5):
            raise RuntimeError("fixture did not release worker")
        if expected != self.rev:
            raise SaveFault("MR_TEST_CAS", "Revision mismatch.")
        self.rev += 1
        return {"rev": self.rev, "state": raw}


class QueueTest(unittest.TestCase):
    def submit(self, queue, source, number, **options):
        return queue.submit("local", "owner", "slot", source, number, **options)

    def test_worker_snapshot_order_capacity_and_autosave_observable(self):
        store = StoreFixture()
        current = threading.get_ident()
        with SaveQueue(store, max_pending=2) as queue:
            try:
                source = payload()
                first = self.submit(queue, source, 0, autosave=True)
                self.assertTrue(store.arrived.wait(3))
                self.assertNotEqual(store.calls[0][0], current)
                self.assertFalse(first.done())
                second = self.submit(queue, source, 1)
                source["profile"]["preferences"]["tracks"][0] = 999
                with self.assertRaises(SaveFault) as busy:
                    self.submit(queue, source, 2)
                self.assertEqual(busy.exception.code, "MR_SAVE_QUEUE_FULL")
            finally:
                store.gate.set()
        self.assertEqual([first.sequence, second.sequence], [1, 2])
        self.assertTrue(first.autosave)
        self.assertFalse(second.autosave)
        self.assertEqual(first.result()["state"], payload())
        self.assertEqual(second.result()["state"], payload())
        self.assertEqual([row[5] for row in store.calls], [0, 1])
        self.assertEqual(len({row[0] for row in store.calls}), 1)
        with self.assertRaises(SaveFault) as closed:
            self.submit(queue, payload(), 2)
        self.assertEqual(closed.exception.code, "MR_SAVE_QUEUE_CLOSED")

    def test_cancelled_pending_work_reserves_slot_until_drained_and_never_commits(self):
        store = StoreFixture()
        with SaveQueue(store, max_pending=2) as queue:
            try:
                first = self.submit(queue, payload(), 0)
                self.assertTrue(store.arrived.wait(3))
                cancelled = self.submit(queue, payload(2), 1)
                self.assertTrue(cancelled.cancel())
                with self.assertRaises(SaveFault) as busy:
                    self.submit(queue, payload(3), 1)
                self.assertEqual(busy.exception.code, "MR_SAVE_QUEUE_FULL")
            finally:
                store.gate.set()
        self.assertEqual(first.result()["rev"], 1)
        self.assertTrue(cancelled.cancelled())
        self.assertEqual(len(store.calls), 1)

    def test_commit_failure_on_future_does_not_lose_next_write_or_accept_invalid_model(self):
        store = StoreFixture(block=False)
        with SaveQueue(store, max_pending=3) as queue:
            with self.assertRaises(SaveFault) as model:
                self.submit(queue, {"unexpected": True}, 0)
            self.assertEqual(model.exception.code, "MR_SAVE_SCHEMA")
            accepted = self.submit(queue, payload(1), 0)
            stale = self.submit(queue, payload(90), 0)
            later = self.submit(queue, payload(2), 1, autosave=True)
        self.assertEqual(accepted.result()["rev"], 1)
        with self.assertRaises(SaveFault) as failed:
            stale.result()
        self.assertEqual(failed.exception.code, "MR_TEST_CAS")
        self.assertEqual(later.result()["state"], payload(2))
        self.assertEqual(later.sequence, 3)

    def test_callback_can_request_close_without_worker_join_deadlock(self):
        store = StoreFixture()
        with SaveQueue(store) as queue:
            def stop_and_notify(_):
                queue.close()
                notified.set()

            notified = threading.Event()
            try:
                first = self.submit(queue, payload(), 0)
                self.assertTrue(store.arrived.wait(3))
                first.add_done_callback(stop_and_notify)
            finally:
                store.gate.set()
            self.assertTrue(notified.wait(3))
            with self.assertRaises(SaveFault):
                self.submit(queue, payload(), 1)
        self.assertEqual(first.result()["rev"], 1)


if __name__ == "__main__":
    unittest.main()
