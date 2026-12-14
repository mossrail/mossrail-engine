"""Deterministic local technical layouts: seeded caves and BSP room graphs."""
import random

from mossrail_document import fail


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def require(condition):
    if not condition:
        fail("MR_PROC_SCHEMA", "Invalid structural algorithm, dimensions, seed or options.")


def cellular(width, height, rng, fill, steps):
    rows = [[x in (0, width - 1) or y in (0, height - 1) or rng.randrange(1_000_000) < fill
             for x in range(width)] for y in range(height)]
    for _ in range(steps):
        new = [row[:] for row in rows]
        for y in range(1, height - 1):
            for x in range(1, width - 1):
                walls = sum(rows[y + dy][x + dx] for dy in (-1, 0, 1) for dx in (-1, 0, 1)
                            if dx or dy)
                new[y][x] = walls > 4 or walls == 4 and rows[y][x]
        rows = new
    return ["".join("#" if solid else "." for solid in row) for row in rows]


def bsp(width, height, rng, depth):
    rows = [["#"] * width for _ in range(height)]

    def span(a, b):
        return range(min(a, b), max(a, b) + 1)

    def partition(l, t, r, b, left):
        w, h = r - l, b - t
        if left and (w >= 10 or h >= 10):
            across = w >= 10 and (h < 10 or w > h or (w == h and rng.randrange(2) == 0))
            if across:
                s = rng.randrange(l + 5, r - 4)
                ax, ay = partition(l, t, s, b, left - 1)
                bx, by = partition(s, t, r, b, left - 1)
            else:
                s = rng.randrange(t + 5, b - 4)
                ax, ay = partition(l, t, r, s, left - 1)
                bx, by = partition(l, s, r, b, left - 1)
            if rng.randrange(2):
                for x in span(ax, bx):
                    rows[ay][x] = "."
                for y in span(ay, by):
                    rows[y][bx] = "."
            else:
                for y in span(ay, by):
                    rows[y][ax] = "."
                for x in span(ax, bx):
                    rows[by][x] = "."
            return (ax, ay) if rng.randrange(2) else (bx, by)

        room_w, room_h = rng.randrange(3, w - 1), rng.randrange(3, h - 1)
        x0 = rng.randrange(l + 1, r - room_w)
        y0 = rng.randrange(t + 1, b - room_h)
        for y in range(y0, y0 + room_h):
            rows[y][x0:x0 + room_w] = ["."] * room_w
        return x0 + room_w // 2, y0 + room_h // 2

    partition(0, 0, width, height, depth)
    return ["".join(row) for row in rows]


def generate(algorithm, width, height, seed, options):
    require(integer(width, 8, 128) and integer(height, 8, 128)
            and integer(seed, 0, 2**64 - 1) and type(options) is dict)
    rng = random.Random(seed)
    if algorithm == "cellular":
        require(options.keys() == {"fill_ppm", "steps"} and
                integer(options["fill_ppm"], 0, 1_000_000) and integer(options["steps"], 0, 16))
        return cellular(width, height, rng, options["fill_ppm"], options["steps"])
    if algorithm == "bsp":
        require(options.keys() == {"depth"} and integer(options["depth"], 0, 8))
        return bsp(width, height, rng, options["depth"])
    require(False)
