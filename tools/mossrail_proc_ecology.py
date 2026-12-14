"""Deterministic walkable ecology sites and bounded symbolic vegetation."""
from collections import deque
from hashlib import sha256
from random import Random
import re

from mossrail_document import Fault


ALPHABET = re.compile(r"[A-Z+\-\[\]]*\Z")
SYMBOL = re.compile(r"[A-Z+\-\[\]]\Z")
COUNTS = ("vegetation_count", "encounter_count", "loot_count", "quest_count")
MAX_WORD = 4096
MAX_SIDE = 256


def need(ok, message, code="MR_PROC_SCHEMA"):
    if not ok:
        raise Fault(code, message)


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def word(value, lower, upper):
    return type(value) is str and lower <= len(value) <= upper and ALPHABET.fullmatch(value) is not None


def rewrite(grammar):
    need(type(grammar) is dict and grammar.keys() == {"axiom", "rules", "iterations"}
         and word(grammar["axiom"], 1, 64) and integer(grammar["iterations"], 0, 8),
         "Expected a bounded vegetation axiom, ordered iteration count and rewrite rules.")
    rules = grammar["rules"]
    need(type(rules) is dict and len(rules) <= 32 and all(
        type(key) is str and SYMBOL.fullmatch(key) and word(value, 0, 64) for key, value in rules.items()),
         "Expected bounded single-symbol rewrite rules using the vegetation alphabet.")
    output = grammar["axiom"]
    for _ in range(grammar["iterations"]):
        next_parts = []
        length = 0
        for symbol in output:
            replacement = rules.get(symbol, symbol)
            length += len(replacement)
            need(length <= MAX_WORD, "Vegetation rewrite exceeds the symbol budget.", "MR_PROC_UNSAT")
            next_parts.append(replacement)
        output = "".join(next_parts)
    depth = 0
    for symbol in output:
        if symbol == "[":
            depth += 1
        elif symbol == "]":
            depth -= 1
            need(depth >= 0, "Vegetation result has unbalanced branch delimiters.", "MR_PROC_UNSAT")
    need(depth == 0, "Vegetation result has unbalanced branch delimiters.", "MR_PROC_UNSAT")
    return {"axiom": grammar["axiom"], "iterations": grammar["iterations"], "result": output,
            "sha256": sha256(output.encode("ascii")).hexdigest()}


def largest(rows):
    width, height = len(rows[0]), len(rows)
    seen = set()
    best = []
    for y, row in enumerate(rows):
        for x, cell in enumerate(row):
            if cell != "." or (x, y) in seen:
                continue
            queue = deque([(x, y)])
            seen.add((x, y))
            found = []
            while queue:
                cx, cy = queue.popleft()
                found.append((cx, cy))
                for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                    if 0 <= nx < width and 0 <= ny < height and rows[ny][nx] == "." and (nx, ny) not in seen:
                        seen.add((nx, ny))
                        queue.append((nx, ny))
            if len(found) > len(best):
                best = found
    return sorted(best, key=lambda cell: (cell[1], cell[0]))


def generate(rows, seed, options):
    """Derive distinct encounter/loot/vegetation sites and directed quest links."""
    need(type(rows) is list and 1 <= len(rows) <= MAX_SIDE and type(rows[0]) is str
         and 1 <= len(rows[0]) <= MAX_SIDE
         and all(type(row) is str and len(row) == len(rows[0]) and set(row) <= {".", "#"} for row in rows),
         "Expected a bounded rectangular ecology grid.")
    need(integer(seed, 0, 2**64 - 1), "Expected an unsigned integer ecology seed.")
    need(type(options) is dict and options.keys() == {*COUNTS, "grammar"}
         and all(integer(options[key], 0, 32) for key in COUNTS),
         "Expected exact ecology options and counts from zero through 32.")
    grammar = rewrite(options["grammar"])
    vegetation_n, encounter_n, loot_n, quest_n = (options[key] for key in COUNTS)
    count = vegetation_n + encounter_n + loot_n
    region = largest(rows)
    need(count <= len(region), "Not enough distinct walkable ecology cells in one region.", "MR_PROC_UNSAT")
    need(quest_n <= encounter_n * loot_n, "Not enough distinct encounter-to-loot quest pairs.", "MR_PROC_UNSAT")

    rng = Random(seed)
    points = iter(rng.sample(region, count))

    def group(kind, amount):
        return [{"id": f"{kind}-{i + 1:02}", "kind": kind, "at": list(next(points))}
                for i in range(amount)]

    encounters = group("encounter", encounter_n)
    loot = group("loot", loot_n)
    vegetation = [{key: placement[key] for key in ("id", "at")}
                  for placement in group("vegetation", vegetation_n)]
    pairs = [(start["id"], end["id"]) for start in encounters for end in loot]
    edges = [{"from": start, "to": end} for start, end in rng.sample(pairs, quest_n)]
    quests = [{"id": f"quest-{i + 1:02}", **edge} for i, edge in enumerate(edges)]
    return {"sites": encounters + loot, "vegetation": {"grammar": grammar, "placements": vegetation},
            "quests": quests, "graph": {"nodes": [site["id"] for site in encounters + loot],
            "edges": edges, "acyclic": True, "walkable_region_cells": len(region)}}
