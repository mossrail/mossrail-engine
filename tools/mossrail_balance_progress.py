"""Bounded rank progression for the local balance experiment."""
from bisect import bisect_right

from mossrail_document import Fault


CODE = "MR_BALANCE_PROGRESS"
XP_LIMIT = 1_000_000
ROUND_LIMIT = 64
FIELDS = {"rank_xp", "win_xp", "loss_xp", "round_limit"}


def need(ok, message):
    if not ok:
        raise Fault(CODE, message)


def integer(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def validate(raw):
    """Return a detached rank model with bounded integer rewards."""
    need(type(raw) is dict and raw.keys() == FIELDS, "Expected an exact progression model.")
    thresholds = raw["rank_xp"]
    need(type(thresholds) is list and 1 <= len(thresholds) <= 32
         and all(integer(value, 0, XP_LIMIT) for value in thresholds)
         and thresholds[0] == 0 and all(a < b for a, b in zip(thresholds, thresholds[1:])),
         "Expected 1–32 strictly increasing XP thresholds starting at zero.")
    need(integer(raw["round_limit"], 1, ROUND_LIMIT), "Expected a progression round limit from 1 to 64.")
    for key in ("win_xp", "loss_xp"):
        pair = raw[key]
        need(type(pair) is list and len(pair) == 2 and all(integer(value, 0, XP_LIMIT) for value in pair)
             and pair[0] + pair[1] * (len(thresholds) - 1) <= XP_LIMIT,
             "Expected bounded base and per-rank XP coefficients and rewards.")
    return {"rank_xp": thresholds[:], "win_xp": raw["win_xp"][:], "loss_xp": raw["loss_xp"][:],
            "round_limit": raw["round_limit"]}


def rank(model, xp):
    """Return the 1-based rank reached at this amount of nonnegative XP."""
    need(integer(xp, 0, XP_LIMIT * ROUND_LIMIT), "Accumulated XP exceeds its progression budget.")
    return bisect_right(model["rank_xp"], xp)


def award(model, rank, won):
    """Use the rank before the round: base + (rank - 1) * per_rank."""
    need(integer(rank, 1, len(model["rank_xp"])) and type(won) is bool,
         "Expected a legal pre-round rank and a boolean result.")
    base, per_rank = model["win_xp" if won else "loss_xp"]
    return base + (rank - 1) * per_rank


def goal(model, xp):
    """The final rank was reached; a timed-out simulation without it is censored.

    Callers should count a failure to reach the target by round_limit
    separately from observed completion times. No final rank is inferred.
    """
    return rank(model, xp) == len(model["rank_xp"])
