"""Bounded tile-pair Wave Function Collapse (undirected orthogonal adjacency)."""
from collections import deque
import random

from mossrail_document import Fault

SCHEMA = "MR_PROC_SCHEMA"
UNSAT = "MR_PROC_UNSAT"
BUDGET = "MR_PROC_BUDGET"
MAX_SIDE = 64
MAX_TILES = 8
MAX_WORK = 32_000_000
MAX_ATTEMPTS = 8192


def need(condition, message, code=SCHEMA):
    if not condition:
        raise Fault(code, message)


def fields(value, names):
    return type(value) is dict and value.keys() == names


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def glyph(value):
    return type(value) is str and len(value) == 1 and value.isascii() and value.isalpha()


def generate(width, height, seed, options):
    """Return a solved grid or fail without changing the authored constraints.

    Propagate allowed-neighbor support to a fixed point, then choose low
    entropy cells in a locally seeded tie order. Backtrack with a reversible
    domain trail, without recursion, and stop at fixed resource ceilings.
    """
    need(integer(width, 1, MAX_SIDE) and integer(height, 1, MAX_SIDE)
         and integer(seed, -(1 << 63), (1 << 64) - 1), "Invalid WFC dimensions or seed.")
    need(fields(options, {"tiles", "adjacency", "fixed"}), "Expected exact WFC option fields.")
    tiles, links, pinned = (options[field] for field in ("tiles", "adjacency", "fixed"))
    size = width * height
    need(type(tiles) is list and 1 <= len(tiles) <= MAX_TILES and all(glyph(x) for x in tiles)
         and len(set(tiles)) == len(tiles), "WFC tiles must be one to eight distinct ASCII letters.")
    need(type(links) is list and len(links) <= MAX_TILES**2 and type(pinned) is list and len(pinned) <= size*2,
         "WFC adjacency and pin lists exceed the supported limits.")
    alphabet = sorted(tiles)
    by_tile = {tile: 1 << i for i, tile in enumerate(alphabet)}
    full = (1 << len(alphabet)) - 1
    allowed = [0] * len(alphabet)
    for row in links:
        need(fields(row, {"from", "to"}) and glyph(row["from"]) and glyph(row["to"])
             and row["from"] in by_tile and row["to"] in by_tile,
             "WFC adjacency must name two declared tiles.")
        left, right = by_tile[row["from"]], by_tile[row["to"]]
        allowed[left.bit_length()-1] |= right
        allowed[right.bit_length()-1] |= left
    pins = {}
    for row in pinned:
        need(fields(row, {"at", "tile"}) and type(row["at"]) is list and len(row["at"]) == 2
             and integer(row["at"][0], 0, width-1) and integer(row["at"][1], 0, height-1)
             and glyph(row["tile"]) and row["tile"] in by_tile, "Invalid WFC pin.")
        x, y = row["at"]
        index, bit = y*width+x, by_tile[row["tile"]]
        need(index not in pins or pins[index] == bit, "Conflicting fixed tiles at one cell.", UNSAT)
        pins[index] = bit

    # Small precomputed tables isolate neighbor support from the number of
    # tiles, and each position has at most four immutable neighbors.
    support = [0] * (full+1)
    cardinality = [0] * (full+1)
    for bits in range(1, full+1):
        first = bits & -bits
        support[bits] = allowed[first.bit_length()-1] | support[bits ^ first]
        cardinality[bits] = 1 + cardinality[bits ^ first]
    neighbors = []
    for index in range(size):
        y, x = divmod(index, width)
        neighbors.append(tuple(y2*width+x2 for x2, y2 in ((x-1,y),(x+1,y),(x,y-1),(x,y+1))
                               if 0 <= x2 < width and 0 <= y2 < height))
    domains = [pins.get(index, full) for index in range(size)]
    trail = []
    work = attempts = 0

    def spend(amount):
        nonlocal work
        work += amount
        need(work <= MAX_WORK, "WFC propagation and selection budget exceeded.", BUDGET)

    def reduce_at(index, mask):
        trail.append((index, domains[index]))
        domains[index] = mask

    def propagate(indices):
        pending = deque(indices)
        queued = set(pending)
        while pending:
            index = pending.popleft()
            queued.remove(index)
            spend(1 + len(neighbors[index]))
            accepted = support[domains[index]]
            for other in neighbors[index]:
                current = domains[other]
                reduced = current & accepted
                if reduced == current:
                    continue
                if not reduced:
                    return False
                reduce_at(other, reduced)
                if other not in queued:
                    queued.add(other)
                    pending.append(other)
        return True

    need(propagate(range(size)), "WFC pins and adjacency are incompatible.", UNSAT)
    trail.clear()
    rng = random.Random(seed & ((1 << 64)-1))
    order = list(range(size))
    rng.shuffle(order)
    decisions = []
    while True:
        target = -1
        best = MAX_TILES + 1
        inspected = 0
        for index in order:
            inspected += 1
            entropy = cardinality[domains[index]]
            if 1 < entropy < best:
                target, best = index, entropy
                if best == 2:
                    break
        spend(inspected)
        if target == -1:
            break
        decisions.append((len(trail), target, domains[target]))
        while decisions:
            marker, index, left = decisions.pop()
            while len(trail) > marker:
                old, original = trail.pop()
                domains[old] = original
                spend(1)
            if not left:
                continue
            attempts += 1
            need(attempts <= MAX_ATTEMPTS, "WFC search attempt budget exceeded.", BUDGET)
            options_left = [1 << i for i in range(len(alphabet)) if left & (1 << i)]
            picked = rng.choice(options_left)
            decisions.append((marker, index, left ^ picked))
            reduce_at(index, picked)
            if propagate((index,)):
                break
        else:
            raise Fault(UNSAT, "No WFC grid satisfies the specified adjacency and pins.")

    # Verify all final domains and every single orthogonal pair, never swap or
    # soften constraints to recover a result after search.
    need(all(cardinality[bits] == 1 for bits in domains)
         and all(domains[index] == bit for index, bit in pins.items())
         and all(domains[neighbor] & support[domain] for index, domain in enumerate(domains)
                 for neighbor in neighbors[index] if neighbor > index),
         "No verified WFC grid satisfies the specified constraints.", UNSAT)
    return ["".join(alphabet[bits.bit_length()-1] for bits in domains[start:start+width])
            for start in range(0, size, width)]
