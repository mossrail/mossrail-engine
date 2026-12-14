"""Checksummed local checkpoints, save slots and ordered peer receipt components."""
from copy import deepcopy
import hashlib
import hmac
import json
import math
import re

from mossrail_components_common import key as identifier
from mossrail_document import fail

CHECKPOINT_SCHEMA = "mossrail.components-checkpoint/v1"
PEER_SCHEMA = "mossrail.components-peer-frame/v1"
HEX = re.compile(r"[0-9a-f]{64}\Z")
MAX_BYTES = 2 * 1024 * 1024
MAX_SMALL = 64 * 1024
MAX_TICK = 1_000_000
MAX_INSTANCES = 128
MAX_PEERS = 16
MAX_SLOTS = 16
COUNTER_MAX = 1_000_000


def need(ok, kind, message):
    if not ok:
        fail("MR_COMPONENT_" + kind, message)


def exact_hash(value):
    return type(value) is str and HEX.fullmatch(value) is not None


def integer(value, maximum=COUNTER_MAX):
    return type(value) is int and 0 <= value <= maximum


def data(value, maximum=MAX_BYTES):
    budget = [maximum, 65_536]

    def walk(item, depth):
        budget[1] -= 1
        need(depth <= 32 and budget[1] >= 0, "SAVE_LIMIT", "Component snapshot exceeds its structural bounds.")
        if item is None or type(item) is bool:
            return
        if type(item) is int:
            need(-2**63 <= item < 2**63, "SAVE_SCHEMA", "Component integer is outside its portable bounds.")
        elif type(item) is float:
            need(math.isfinite(item), "SAVE_SCHEMA", "Component number must be finite.")
        elif type(item) is str:
            budget[0] -= len(item)
            need(len(item) <= MAX_SMALL and budget[0] >= 0 and
                 not any(0xd800 <= ord(c) <= 0xdfff for c in item), "SAVE_LIMIT",
                 "Component text exceeds its bounds.")
        elif type(item) is list:
            for child in item:
                walk(child, depth+1)
        elif type(item) is dict:
            for key, child in item.items():
                need(type(key) is str and len(key) <= 256 and "\0" not in key, "SAVE_SCHEMA",
                     "Component data key is invalid.")
                walk(key, depth+1)
                walk(child, depth+1)
        else:
            need(False, "SAVE_SCHEMA", "Expected native JSON-compatible component data.")

    walk(value, 0)
    out = json.dumps(value, ensure_ascii=True, sort_keys=True, allow_nan=False,
                     separators=(",", ":")).encode("ascii")
    need(len(out) <= maximum, "SAVE_LIMIT", "Component snapshot exceeds its byte budget.")
    return out


def sha(value):
    return hashlib.sha256(data(value)).hexdigest()


def envelope(state):
    need(type(state) is dict and state.keys() == {"instances", "tick", "catalog_sha256"}
         and exact_hash(state["catalog_sha256"]) and integer(state["tick"], MAX_TICK)
         and type(state["instances"]) is dict and len(state["instances"]) <= MAX_INSTANCES
         and all(identifier(key) for key in state["instances"]), "SAVE_SCHEMA",
         "Invalid reusable-component snapshot envelope.")
    instances = state["instances"]
    for key, row in instances.items():
        need(type(row) is dict and row.keys() == {"kind", "state", "needs"}
             and identifier(row["kind"]) and type(row["state"]) is dict,
             "SAVE_SCHEMA", "Invalid reusable-component snapshot row.")
        needed = row["needs"]
        if type(needed) is dict:
            need(all(identifier(alias) for alias in needed), "SAVE_SCHEMA", "Invalid dependency aliases.")
            dependencies = needed.values()
        else:
            need(type(needed) is list, "SAVE_SCHEMA", "Expected component dependency references.")
            dependencies = needed
        need(len(dependencies) <= MAX_INSTANCES and all(identifier(other) and other in instances
             and other != key for other in dependencies), "SAVE_SCHEMA", "Missing or invalid component dependency.")
    data(state)
    return deepcopy(state)


def checkpoint(state):
    """Bind a detached full local component state to its catalog identity."""
    clean = envelope(state)
    body = {"schema": CHECKPOINT_SCHEMA, "catalog_sha256": clean["catalog_sha256"], "state": clean}
    return {**body, "sha256": sha(body)}


def restore(checkpoint, expected_catalog_sha256):
    """Verify the catalog anchor and byte checksum before returning state."""
    need(exact_hash(expected_catalog_sha256) and type(checkpoint) is dict
         and checkpoint.keys() == {"schema", "catalog_sha256", "state", "sha256"}
         and checkpoint["schema"] == CHECKPOINT_SCHEMA and exact_hash(checkpoint["sha256"]),
         "SAVE_SCHEMA", "Invalid reusable-component checkpoint envelope.")
    need(checkpoint["catalog_sha256"] == expected_catalog_sha256, "SAVE_CATALOG",
         "Checkpoint belongs to a different reusable-component catalog.")
    state = envelope(checkpoint["state"])
    need(state["catalog_sha256"] == expected_catalog_sha256, "SAVE_CATALOG", "Checkpoint catalog pins disagree.")
    body = {"schema": CHECKPOINT_SCHEMA, "catalog_sha256": expected_catalog_sha256, "state": state}
    need(hmac.compare_digest(checkpoint["sha256"], sha(body)), "SAVE_CHECKSUM", "Checkpoint checksum failed.")
    return state


def args_exact(args, *fields):
    need(type(args) is dict and args.keys() == set(fields), "SAVE_SCHEMA", "Unexpected component command fields.")


def target_state(ctx, target):
    need(identifier(target), "SAVE_REFERENCE", "Expected one exact dependent component ID.")
    source = ctx.get(target)
    need(type(source) is dict, "SAVE_REFERENCE", "Expected a dependent component state object.")
    data(source, MAX_SMALL)
    return deepcopy(source)


def local_receipt(record):
    data(record, MAX_SMALL)
    return {**record, "sha256": sha(record)}


def capture(state, args, ctx):
    args_exact(args, "target")
    count = state["captures"]+1
    need(count <= COUNTER_MAX, "SAVE_LIMIT", "Checkpoint capture counter exhausted.")
    value = target_state(ctx, args["target"])
    state["latest"] = local_receipt({"target": args["target"], "tick": ctx.tick, "state": value})
    state["captures"] = count
    return state


def save_write(state, args, ctx):
    args_exact(args, "slot", "target", "expected")
    slot, expected = args["slot"], args["expected"]
    need(identifier(slot) and integer(expected), "SAVE_SCHEMA", "Expected exact slot and nonnegative revision.")
    prior = state["slots"].get(slot)
    true_rev = prior["rev"] if prior is not None else 0
    need(expected == true_rev, "SAVE_CONFLICT", "Save write expected a different current revision.")
    need(true_rev < COUNTER_MAX and (prior is not None or len(state["slots"]) < MAX_SLOTS),
         "SAVE_LIMIT", "Save slot or revision budget exhausted.")
    saved = local_receipt({"rev": true_rev+1, "tick": ctx.tick, "target": args["target"],
                           "state": target_state(ctx, args["target"])})
    state["slots"][slot] = saved
    state["last"] = {"operation": "write", "slot": slot, "receipt": deepcopy(saved)}
    return state


def save_read(state, args, ctx):
    args_exact(args, "slot")
    slot = args["slot"]
    need(identifier(slot) and slot in state["slots"], "SAVE_REFERENCE", "The requested save slot is unavailable.")
    receipt = state["slots"][slot]
    body = {key: value for key, value in receipt.items() if key != "sha256"}
    need(exact_hash(receipt.get("sha256")) and hmac.compare_digest(receipt["sha256"], sha(body)),
         "SAVE_CHECKSUM", "The requested save slot failed its checksum.")
    state["last"] = {"operation": "read", "slot": slot, "receipt": deepcopy(receipt)}
    return state


def peer_bind(state, args, ctx):
    args_exact(args, "peer")
    need(identifier(args["peer"]) and state["peer"] is None, "PEER_ID",
         "A peer identity is set once on the local component.")
    state["peer"] = args["peer"]
    return state


def other_peer(state, peer):
    need(identifier(state["peer"]) and identifier(peer) and peer != state["peer"], "PEER_ID",
         "A bound peer must select a distinct exact correspondent.")


def peer_send(state, args, ctx):
    args_exact(args, "peer", "target", "expected")
    peer, expected = args["peer"], args["expected"]
    other_peer(state, peer)
    outbound = state["outbound"]
    prior = outbound.get(peer)
    seq = prior["sequence"] if prior is not None else 0
    need(integer(expected) and expected == seq, "PEER_CONFLICT", "Send revision is stale or out of order.")
    need(seq < COUNTER_MAX and (prior is not None or len(outbound) < MAX_PEERS), "PEER_LIMIT",
         "Send channel budget exceeded.")
    sent = local_receipt({"schema": PEER_SCHEMA, "sender": state["peer"], "receiver": peer,
                          "sequence": seq+1, "previous": None if prior is None else prior["sha256"],
                          "tick": ctx.tick, "target": args["target"], "state": target_state(ctx, args["target"])})
    outbound[peer] = {"sequence": seq+1, "sha256": sent["sha256"]}
    state["last_frame"] = sent
    return state


def peer_receive(state, args, ctx):
    need(type(args) is dict and args.keys() in ({"peer", "frame"}, {"peer", "source"}),
         "PEER_SCHEMA", "Supply a peer and either a frame or its active dependency source.")
    peer = args["peer"]
    other_peer(state, peer)
    if "frame" in args:
        packet = args["frame"]
    else:
        need(identifier(args["source"]), "PEER_SCHEMA", "Expected one active peer dependency.")
        source = ctx.get(args["source"])
        need(type(source) is dict, "PEER_SCHEMA", "Expected one active peer dependency state.")
        packet = source.get("last_frame")
    need(type(packet) is dict and packet.keys() ==
         {"schema", "sender", "receiver", "sequence", "previous", "tick", "target", "state", "sha256"}
         and packet["schema"] == PEER_SCHEMA and packet["sender"] == peer and packet["receiver"] == state["peer"]
         and type(packet["state"]) is dict and identifier(packet["target"])
         and integer(packet["sequence"]) and packet["sequence"] > 0 and integer(packet["tick"], MAX_TICK)
         and (packet["previous"] is None or exact_hash(packet["previous"])) and exact_hash(packet["sha256"]),
         "PEER_SCHEMA", "Invalid peer frame shape or correspondent.")
    body = {key: value for key, value in packet.items() if key != "sha256"}
    data(body, MAX_SMALL)
    need(hmac.compare_digest(packet["sha256"], sha(body)), "PEER_CHECKSUM", "Peer frame checksum failed.")
    inbound = state["inbound"]
    prior = inbound.get(peer)
    seq = prior["sequence"] if prior is not None else 0
    previous = prior["sha256"] if prior is not None else None
    need(packet["sequence"] == seq+1 and packet["previous"] == previous
         and (prior is None or packet["tick"] >= prior["tick"]), "PEER_CONFLICT",
         "Peer frame was replayed, skipped, reordered or conflicts with the accepted chain.")
    need(prior is not None or len(inbound) < MAX_PEERS, "PEER_LIMIT", "Receive channel budget exceeded.")
    inbound[peer] = {"sequence": packet["sequence"], "sha256": packet["sha256"], "tick": packet["tick"]}
    state["last_frame"] = deepcopy(packet)
    return state


COMPONENTS = {
    "checkpoint": ({"latest": None, "captures": 0}, {"capture": capture}),
    "save": ({"slots": {}, "last": None}, {"write": save_write, "read": save_read}),
    "multiplayer": ({"peer": None, "outbound": {}, "inbound": {}, "last_frame": None},
                    {"bind": peer_bind, "send": peer_send, "receive": peer_receive}),
}
