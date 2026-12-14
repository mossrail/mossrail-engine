"""Offline input delay/loss proofs including stale full-state suppression."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
from mossrail_sim_network import deliver

EVENTS = [{"frame": i, "keys": [key]} for i, key in
          enumerate(("left", "right", "up", "down", "jump", "interact"))]


def net(**values):
    return {"latency": 0, "jitter": 0, "loss_ppm": 0, **values}


class Network(unittest.TestCase):
    def test_no_delay_and_input_sequences_unchanged(self):
        controls, report = deliver(EVENTS, 12, 0, "one", net())
        self.assertEqual(controls["events"], EVENTS)
        self.assertEqual((report["delivered"], report["mean_latency"]), (6, 0.0))
        controls["events"][0]["keys"].clear()
        self.assertEqual(EVENTS[0]["keys"], ["left"])

    def test_same_frame_coalescing_and_late_old_snapshot_never_reasserted(self):
        config = net(latency=4, jitter=4)
        controls, report = deliver(EVENTS, 32, 1, "one", config)
        self.assertEqual(controls["events"], [{"frame": 0, "keys": []},
                                             {"frame": 2, "keys": ["left"]},
                                             {"frame": 5, "keys": ["down"]},
                                             {"frame": 7, "keys": ["interact"]}])
        self.assertEqual((report["delivered"], report["stale"], report["mean_latency"]), (3, 3, 2.0))
        self.assertEqual(report["packets"][1]["arrival_frame"], report["packets"][5]["arrival_frame"])
        self.assertEqual(report["packets"][1]["status"], "stale")
        self.assertEqual(report["packets"][2]["status"], "stale")
        self.assertEqual(deliver(EVENTS, 32, 1, "one", config), (controls, report))
        self.assertNotEqual(deliver(EVENTS, 32, 1, "two", config)[1]["packets"], report["packets"])

    def test_distinct_loss_and_outside_horizon_and_clamped_negative_jitter(self):
        for config, reason in ((net(loss_ppm=1_000_000), "lost"), (net(latency=60), "late")):
            controls, report = deliver(EVENTS, 12, 2, "one", config)
            self.assertEqual(controls["events"], [{"frame": 0, "keys": []}])
            self.assertEqual(report[reason], 6)
            self.assertIsNone(report["mean_latency"])
            self.assertEqual(sum(report[k] for k in ("delivered", "lost", "late", "stale")), report["sent"])
        _, report = deliver(EVENTS, 60, 2, "one", net(jitter=30))
        self.assertTrue(all(p["arrival_frame"] >= p["sent_frame"] for p in report["packets"]))

    def test_bad_order_keys_and_bounds_rejected(self):
        for events, config in ((list(reversed(EVENTS)), net()),
                               ([{"frame": 0, "keys": ["left", "left"]}], net()),
                               (EVENTS, net(latency=61)), (EVENTS, net(jitter=True))):
            with self.assertRaises(Fault) as error:
                deliver(events, 12, 0, "one", config)
            self.assertEqual(error.exception.data["code"], "MR_SIM_NETWORK")


if __name__ == "__main__":
    unittest.main()
