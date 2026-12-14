"""Exact declared weights for balance experiments, not native RNG emulation."""
from fractions import Fraction
import re

from mossrail_document import Fault


CODE = "MR_BALANCE_LOOT"
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
MAX_WEIGHT = 1_000_000


def need(ok, message):
    if not ok:
        raise Fault(CODE, message)


def validate(raw):
    """Validate and detach the 1–32 declaration-order loot entries."""
    need(type(raw) is dict and raw.keys() == {"entries"} and type(raw["entries"]) is list
         and 1 <= len(raw["entries"]) <= 32, "Expected a bounded loot entry list.")
    entries, seen = [], set()
    for row in raw["entries"]:
        need(type(row) is dict and row.keys() == {"id", "weight"} and type(row["id"]) is str
             and ID.fullmatch(row["id"]) is not None and row["id"] not in seen
             and type(row["weight"]) is int and 1 <= row["weight"] <= MAX_WEIGHT,
             "Expected distinct bounded loot IDs and positive integer weights.")
        seen.add(row["id"])
        entries.append({"id": row["id"], "weight": row["weight"]})
    return {"entries": entries}


def sample(model, rng):
    """Draw exactly one integer in the cumulative weight interval."""
    entries = model["entries"]
    total = sum(row["weight"] for row in entries)
    value = rng.randrange(total)
    need(type(value) is int and 0 <= value < total, "Loot RNG returned a value outside its requested range.")
    for row in entries:
        if value < row["weight"]:
            return row["id"]
        value -= row["weight"]
    raise AssertionError("Validated loot intervals must cover the draw range.")


def expected(model):
    """Return the exact reduced theoretical distribution per configured loot ID."""
    entries = model["entries"]
    total = sum(row["weight"] for row in entries)
    out = {}
    for row in entries:
        share = Fraction(row["weight"], total)
        out[row["id"]] = {"numerator": share.numerator, "denominator": share.denominator}
    return out
