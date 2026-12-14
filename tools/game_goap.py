#!/usr/bin/env python3
"""Mossrail's deterministic, bounded Boolean GOAP runtime for offline gameplay."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import heapq
import itertools
import json
import os
from pathlib import Path
import re
import stat
import sys


ID = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,63}\Z")
INPUT_LIMIT = 256 * 1024


class GoapError(ValueError):
    """Stable diagnostic for malformed planning or execution data."""

    def __init__(self, code, location, message, **extra):
        super().__init__(message)
        self.data = {"code": code, "location": location, "message": message, **extra}


def fail(code, location, message, **extra):
    raise GoapError(code, location, message, **extra)


def obj(value, location, required, optional=()):
    if not isinstance(value, dict) or not set(required) <= value.keys() <= set(required) | set(optional):
        fail("GOAP_SCHEMA", location, "Missing or unknown fields.",
             required=list(required), optional=list(optional))
    return value


def identifier(value, location):
    if not isinstance(value, str) or not ID.fullmatch(value):
        fail("GOAP_SCHEMA", location, "Expected ASCII identifier of 1–64 characters.")
    return value


def integer(value, location, lo, hi):
    if type(value) is not int or not lo <= value <= hi:
        fail("GOAP_SCHEMA", location, "Integer out of range.", minimum=lo, maximum=hi)
    return value


@dataclass(frozen=True)
class Action:
    id: str
    cost: int
    require_true: int
    require_false: int
    set_true: int
    set_false: int

    def ready(self, state):
        return (state & self.require_true) == self.require_true and not state & self.require_false

    def apply(self, state):
        return (state & ~self.set_false) | self.set_true


@dataclass(frozen=True)
class Domain:
    facts: tuple[str, ...]
    actions: tuple[Action, ...]

    def masks(self, assignments, location):
        return bit_masks(assignments, self.facts, location)

    def world(self, state):
        return {name: bool(state & 1 << i) for i, name in enumerate(self.facts)}


def bit_masks(assignments, facts, location):
    if not isinstance(assignments, dict) or len(assignments) > len(facts):
        fail("GOAP_SCHEMA", location, "Expected a Boolean fact map within the domain size.")
    indices = {name: i for i, name in enumerate(facts)}
    yes = no = 0
    for key, value in assignments.items():
        if not isinstance(key, str) or key not in indices:
            fail("GOAP_UNKNOWN_FACT", location, "Fact is not declared in the domain.",
                 fact=key if isinstance(key, str) else None)
        if type(value) is not bool:
            fail("GOAP_SCHEMA", location+"."+key, "Expected a boolean.")
        if value:
            yes |= 1 << indices[key]
        else:
            no |= 1 << indices[key]
    return yes, no


def compile_domain(source):
    """Validate a version-1 domain and build immutable, reusable bitset actions."""
    obj(source, "domain", ("version", "facts", "actions"))
    integer(source["version"], "domain.version", 1, 1)
    raw_facts = source["facts"]
    if not isinstance(raw_facts, list) or not 1 <= len(raw_facts) <= 32:
        fail("GOAP_SCHEMA", "domain.facts", "Expected 1–32 declared facts.")
    facts = tuple(sorted(identifier(n, "domain.facts") for n in raw_facts))
    if len(set(facts)) != len(facts):
        fail("GOAP_DUPLICATE_ID", "domain.facts", "Fact IDs must be unique.")
    raw_actions = source["actions"]
    if not isinstance(raw_actions, list) or len(raw_actions) > 64:
        fail("GOAP_SCHEMA", "domain.actions", "Expected 0–64 declarative actions.")
    actions = []
    seen = set()
    for i, item in enumerate(raw_actions):
        loc = f"domain.actions[{i}]"
        obj(item, loc, ("id", "cost", "requires", "effects"))
        aid = identifier(item["id"], loc+".id")
        if aid in seen:
            fail("GOAP_DUPLICATE_ID", loc+".id", "Action IDs must be unique.", action=aid)
        seen.add(aid)
        cost = integer(item["cost"], loc+".cost", 1, 10000)
        req = bit_masks(item["requires"], facts, loc+".requires")
        effect = bit_masks(item["effects"], facts, loc+".effects")
        if not any(effect):
            fail("GOAP_SCHEMA", loc+".effects", "Action needs at least one effect.")
        actions.append(Action(aid, cost, *req, *effect))
    return Domain(facts, tuple(sorted(actions, key=lambda action: action.id)))


def plan(domain, initial, goal, *, max_expansions=4096, max_states=8192, max_cost=1000000):
    """Return the minimum-cost plan and predicted facts, or a bounded-search outcome."""
    max_expansions = integer(max_expansions, "limits.max_expansions", 0, 65536)
    max_states = integer(max_states, "limits.max_states", 1, 65536)
    max_cost = integer(max_cost, "limits.max_cost", 0, 1000000)
    start, _ = domain.masks(initial, "initial")
    yes, no = domain.masks(goal, "goal")
    queue = [(0, 0, 0, start)]
    tie = itertools.count(1)
    scores = {start: (0, 0)}
    prev = {}
    expanded = evaluated = 0
    pruned_cost = False

    def report(status, reason=None, sequence=None, cost=None, final=None):
        result = {"version": 1, "status": status, "metrics": {
            "expanded": expanded, "discovered": len(scores), "actions_evaluated": evaluated}}
        if reason:
            result["reason"] = reason
        if sequence is not None:
            result.update(actions=sequence, cost=cost, final=domain.world(final))
        return result

    while queue:
        cost, steps, _, state = heapq.heappop(queue)
        if (cost, steps) != scores[state]:
            continue
        if state & yes == yes and not state & no:
            sequence = []
            cursor = state
            while cursor != start:
                cursor, name = prev[cursor]
                sequence.append(name)
            return report("ok", sequence=list(reversed(sequence)), cost=cost, final=state)
        if expanded == max_expansions:
            return report("limit", "expansions")
        expanded += 1
        for action in domain.actions:
            evaluated += 1
            if not action.ready(state):
                continue
            target = action.apply(state)
            proposed = cost + action.cost, steps + 1
            previous = scores.get(target)
            if previous is not None and previous <= proposed:
                continue
            if proposed[0] > max_cost:
                pruned_cost = True
                continue
            if previous is None and len(scores) >= max_states:
                return report("limit", "states")
            scores[target] = proposed
            prev[target] = state, action.id
            heapq.heappush(queue, (*proposed, next(tie), target))
            # An improved cost leaves a stale entry. Compact lazily so the
            # frontier remains bounded by twice the configured state budget.
            if len(queue) >= 2 * max_states:
                queue[:] = [row for row in queue if row[:2] == scores[row[3]]]
                heapq.heapify(queue)
    return report("limit", "cost") if pruned_cost else report("unreachable", "exhausted")


def apply_action(domain, world, action_id):
    """Recheck a planned action against current observations before predicting effects."""
    state, _ = domain.masks(world, "world")
    identifier(action_id, "action")
    action = next((a for a in domain.actions if a.id == action_id), None)
    if action is None:
        fail("GOAP_UNKNOWN_ACTION", "action", "Action is not declared.", action=action_id)
    if not action.ready(state):
        unmet = {name: bool(action.require_true & (1 << i))
                 for i, name in enumerate(domain.facts)
                 if ((action.require_true & ~state) | (action.require_false & state)) & (1 << i)}
        fail("GOAP_PRECONDITION", "action", "Refresh observations or replan.", action=action_id, unmet=unmet)
    return {"version": 1, "status": "ok", "action": action_id,
            "cost": action.cost, "final": domain.world(action.apply(state))}


def execute(op, request):
    if op == "plan":
        obj(request, "request", ("domain", "initial", "goal"), ("limits",))
        limits = obj(request.get("limits", {}), "limits", (), ("max_expansions", "max_states", "max_cost"))
        return plan(compile_domain(request["domain"]), request["initial"], request["goal"], **limits)
    if op == "apply":
        obj(request, "request", ("domain", "world", "action"))
        return apply_action(compile_domain(request["domain"]), request["world"], request["action"])
    fail("GOAP_SCHEMA", "operation", "Unknown GOAP operation.")


def load_request(path):
    def pairs(items):
        values = {}
        for key, value in items:
            if key in values:
                fail("GOAP_JSON", "request", "Duplicate JSON member.", key=key[:64])
            values[key] = value
        return values

    def invalid(_):
        fail("GOAP_JSON", "request", "Non-finite JSON constant.")

    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(descriptor, "rb") as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            fail("GOAP_IO", "request", "Expected a regular request file.")
        raw = source.read(INPUT_LIMIT+1)
    if len(raw) > INPUT_LIMIT:
        fail("GOAP_SIZE", "request", "Request exceeds 256 KiB.")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=invalid)
    except (UnicodeError, json.JSONDecodeError, RecursionError, ValueError) as e:
        if isinstance(e, GoapError):
            raise
        fail("GOAP_JSON", "request", "Malformed UTF-8 JSON or excessive nesting.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("plan", "apply"))
    parser.add_argument("request", type=Path)
    args = parser.parse_args()
    try:
        response = execute(args.operation, load_request(args.request))
    except (GoapError, OSError) as error:
        diagnostic = error.data if isinstance(error, GoapError) else {
            "code": "GOAP_IO", "location": "request", "message": "Cannot read request file."}
        print(json.dumps({"version": 1, "status": "error", "diagnostics": [diagnostic]}), file=sys.stderr)
        return 2
    print(json.dumps(response, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
