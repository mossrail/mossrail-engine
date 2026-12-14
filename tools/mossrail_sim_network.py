"""Deterministic delayed full-state input delivery for offline simulations."""
import hashlib

from mossrail_access_policy import identifier
from mossrail_document import fail

MAX_TICKS = 3600
PPM = 1_000_000
KEYS = {"left", "right", "up", "down", "jump", "interact"}


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def require(ok, message):
    if not ok:
        fail("MR_SIM_NETWORK", message)


def rolls(seed, player, seq):
    raw = hashlib.sha256(f"mossrail.input-delivery/v1\0{seed}\0{player}\0{seq}".encode("ascii")).digest()
    return int.from_bytes(raw[:8], "big"), int.from_bytes(raw[8:16], "big")


def deliver(canonical_events, ticks, seed, player, network):
    """Schedule local snapshots; later serial numbers cannot be undone by delays."""
    require(integer(ticks, 1, MAX_TICKS) and integer(seed, 0, 2**64 - 1) and identifier(player),
            "Expected a bounded simulation length, unsigned seed and player ID.")
    require(type(network) is dict and network.keys() == {"latency", "jitter", "loss_ppm"}
            and integer(network["latency"], 0, 60) and integer(network["jitter"], 0, 30)
            and integer(network["loss_ppm"], 0, PPM),
            "Expected exact latency, jitter and packet loss bounds.")
    require(type(canonical_events) is list and len(canonical_events) <= ticks,
            "Expected at most one input snapshot per simulated frame.")
    packets = []
    pending = {}
    before = -1
    for seq, event in enumerate(canonical_events):
        require(type(event) is dict and event.keys() == {"frame", "keys"}
                and integer(event["frame"], before + 1, ticks - 1)
                and type(event["keys"]) is list and len(event["keys"]) <= len(KEYS)
                and all(type(key) is str and key in KEYS for key in event["keys"])
                and len(set(event["keys"])) == len(event["keys"]),
                "Expected ordered distinct full-state native input snapshots.")
        send = before = event["frame"]
        loss, shift = rolls(seed, player, seq)
        lost = loss % PPM < network["loss_ppm"]
        jitter = network["jitter"]
        arrival = None if lost else send + max(0, network["latency"] + shift % (2 * jitter + 1) - jitter)
        packet = {"seq": seq, "sent_frame": send, "arrival_frame": arrival,
                  "status": "lost" if lost else "late" if arrival >= ticks else "stale"}
        packets.append(packet)
        if not lost and arrival < ticks:
            # Enumeration is sequence-ordered, so this replaces lower serials.
            pending[arrival] = (seq, list(event["keys"]))

    controls = []
    last, delay, delivered = -1, 0, 0
    for arrival, (seq, keys) in sorted(pending.items()):
        if seq <= last:
            continue
        last = seq
        packet = packets[seq]
        packet["status"] = "delivered"
        delay += arrival - packet["sent_frame"]
        delivered += 1
        controls.append({"frame": arrival, "keys": keys})
    if not controls or controls[0]["frame"] != 0:
        controls.insert(0, {"frame": 0, "keys": []})

    stats = {status: sum(row["status"] == status for row in packets)
             for status in ("lost", "late", "stale")}
    return {"events": controls}, {"sent": len(packets), "delivered": delivered, **stats,
                                  "mean_latency": delay / delivered if delivered else None,
                                  "packets": packets}
