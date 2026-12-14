"""Behavior of the real private on-disk monitor journal."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
import mossrail_monitor_store as store


class MonitorStore(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.journal = ".monitor"

    def create(self, session="one"):
        return store.create(self.root, self.journal, session, "agent-a")

    def append(self, kind, **kw):
        return store.append(self.root, self.journal, "one", {"kind": kind}, **kw)

    def read(self, session="one"):
        return store.read(self.root, self.journal, session)

    def test_state_transitions_and_sorted_index(self):
        self.assertEqual(store.state(self.create("two")), "ready")
        self.assertEqual(store.state(self.create()), "ready")
        self.assertEqual([row["session"] for row in self.read(None)], ["one", "two"])
        for kind, old, new in (("started", "ready", "running"),
                               ("cancel_requested", "running", "cancelling"),
                               ("cancelled", "cancelling", "cancelled")):
            self.assertEqual(store.state(self.append(kind, allowed_states={old})), new)
        with self.assertRaises(Fault) as caught:
            self.append("finished", allowed_states={"running"})
        self.assertEqual(caught.exception.data["code"], "MR_MONITOR_STATE")
        self.assertEqual(store.state(self.read()), "cancelled")

    def test_no_lost_appends_and_single_state_transition(self):
        self.create()
        def start(_):
            try:
                self.append("started", allowed_states={"ready"})
                return True
            except Fault as error:
                self.assertEqual(error.data["code"], "MR_MONITOR_STATE")
                return False

        def sample(number):
            store.append(self.root, self.journal, "one", {"kind": "sample", "n": number},
                         allowed_states={"running"})

        with ThreadPoolExecutor(8) as pool:
            self.assertEqual(sum(pool.map(start, range(12))), 1)
            list(pool.map(sample, range(48)))
        self.assertEqual(sorted(row["n"] for row in self.read()["events"] if row["kind"] == "sample"),
                         list(range(48)))

    def test_private_limits_and_no_indirect_reads(self):
        self.create()
        path = self.root / self.journal / "one.json"
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
        with patch.object(store, "MAX_EVENTS", 1), self.assertRaises(Fault) as caught:
            self.append("started")
        self.assertEqual(caught.exception.data["code"], "MR_MONITOR_LIMIT")
        with self.assertRaises(Fault) as caught:
            self.create()
        self.assertEqual(caught.exception.data["code"], "MR_MONITOR_EXISTS")
        original = path.read_bytes()
        other = self.root / "elsewhere.json"
        other.write_bytes(original)
        path.unlink()
        path.symlink_to(other)
        with self.assertRaises(Fault):
            self.read()
        self.assertEqual(other.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
