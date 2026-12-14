"""Deterministic scoped A/B laboratory for authored Mossrail balance tables."""
import hashlib
from random import Random

from mossrail_document import decode, fail

SCHEMA = "mossrail.balance/v1"
MAX_BYTES = 128 * 1024
MAX_TURNS = 2_000_000
MAX_TRIALS = 4096
SETTINGS = {"schema", "combat", "progression", "economy", "loot", "strategies", "limits"}
LIMITS = {"min_win_ppm": 1_000_000, "max_goal_p95_round": 64,
          "min_goal_ppm": 1_000_000, "min_wallet_p50": 1_000_000_000,
          "max_p95_ticks": 1_000_000_000}


def need(condition, message, code="MR_BALANCE_SCHEMA"):
    if not condition:
        fail(code, message)


def between(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def table(workspace, path):
    from mossrail_balance_battle import validate as combat
    from mossrail_balance_loot import validate as loot
    from mossrail_balance_market import validate as market
    from mossrail_balance_progress import validate as progression
    from mossrail_access_policy import identifier

    raw, _ = workspace.read(path, MAX_BYTES)
    d = decode(raw)
    need(type(d) is dict and d.keys() == SETTINGS and d["schema"] == SCHEMA,
         "Expected the exact Mossrail balance format version 1.")
    game = combat(d["combat"])
    xp = progression(d["progression"])
    economy = market(d["economy"])
    drops = loot(d["loot"])
    tactics = d["strategies"]
    limits = d["limits"]
    need(type(tactics) is list and 1 <= len(tactics) <= 8, "Provide one to eight strategy rows.")
    need(type(limits) is dict and limits.keys() == LIMITS.keys() and
         all(between(limits[k], 0, maximum) for k, maximum in LIMITS.items()),
         "Balance gates must use the documented bounded integer metrics.")
    powers = {r["id"] for r in d["combat"]["powers"]}
    recipes = {r["id"] for r in d["economy"]["recipes"]}
    prices = {r["id"] for r in d["economy"]["prices"]}
    need(all(r["id"] in prices for r in d["loot"]["entries"]),
         "Every loot item must have a declared economy row.")
    strategies = {}
    for row in tactics:
        need(type(row) is dict and row.keys() == {"id", "power", "craft", "auto_buy", "sell_loot"} and
             identifier(row["id"]) and row["id"] not in strategies and
             type(row["power"]) is str and row["power"] in powers and
             (row["craft"] is None or type(row["craft"]) is str and row["craft"] in recipes) and
             type(row["auto_buy"]) is bool and type(row["sell_loot"]) is bool,
             "Invalid strategy or unresolved power/recipe reference.")
        strategies[row["id"]] = dict(row)
    return {"combat": game, "progression": xp, "economy": economy, "loot": drops,
            "strategies": strategies, "limits": dict(limits),
            "worst_turns": d["combat"]["base"]["turn_limit"] * d["progression"]["round_limit"],
            "sha256": hashlib.sha256(raw).hexdigest()}


def trial(model, strategy, seed, index):
    from mossrail_balance_battle import sample as battle
    from mossrail_balance_loot import sample as drop
    from mossrail_balance_market import cycle, make_state
    from mossrail_balance_progress import award, goal, rank
    # Same per-trial seed across all strategies and candidate. Separate streams
    # per round and subsystem keep a longer fight from shifting later rewards.
    paired = Random((seed << 32) | index)
    xpmodel = model["progression"]
    state = make_state(model["economy"])
    xp = 0
    reached = 0 if goal(xpmodel, xp) else None
    local_loot = {}
    win = 0
    turns = []
    ticks = []
    for round_number in range(1, xpmodel["round_limit"] + 1):
        before = rank(xpmodel, xp)
        match = battle(model["combat"], strategy["power"], before, Random(paired.getrandbits(96)))
        item_rng = Random(paired.getrandbits(96))
        market_rng = Random(paired.getrandbits(96))
        won = match["won"]
        turns.append(match["turns"])
        ticks.append(match["ticks"])
        xp += award(xpmodel, before, won)
        win += int(won)
        item = drop(model["loot"], item_rng) if won else None
        if item is not None:
            local_loot[item] = local_loot.get(item, 0) + 1
        cycle(model["economy"], state, item, strategy, market_rng, won)
        if reached is None and goal(xpmodel, xp):
            reached = round_number
    return {"wins": win, "battles": len(turns), "turns": turns, "ticks": ticks,
            "goal_round": reached, "wallet": state["wallet"], "crafted": state["crafted"],
            "spent": state["spend"], "loot": local_loot, "final_rank": rank(xpmodel, xp)}


def gates(model, data):
    definitions = {
        "min_win_ppm": (data["win_ppm"], "min"),
        "max_goal_p95_round": (data["goal_round"]["p95"], "max"),
        "min_goal_ppm": (data["reached_ppm"], "min"),
        "min_wallet_p50": (data["wallet"]["p50"], "min"),
        "max_p95_ticks": (data["ticks"]["p95"], "max"),
    }
    result = []
    for key, (actual, kind) in definitions.items():
        limit = model["limits"][key]
        result.append({"gate": key, "value": actual, "limit": limit, "kind": kind,
                       "passed": actual is not None and (actual >= limit if kind == "min" else actual <= limit)})
    return result


def run(workspace, spec, candidate, seed, trials):
    from mossrail_balance_loot import expected
    from mossrail_balance_reports import compare, pareto, summarize
    need(between(seed, 0, 2**32-1) and between(trials, 1, MAX_TRIALS),
         "Expected seed 0..4294967295 and 1..4096 trials.")
    base = table(workspace, spec)
    alternative = table(workspace, candidate) if candidate is not None else None
    intended = [base, alternative] if alternative is not None else [base]
    if alternative is not None:
        need(base["strategies"].keys() == alternative["strategies"].keys(),
             "Paired experiments require the same strategy IDs.", "MR_BALANCE_PAIR")
    budget = sum(m["worst_turns"] * len(m["strategies"]) for m in intended) * trials
    need(budget <= MAX_TURNS, "Requested A/B run exceeds the budget of 2000000 turns.", "MR_BALANCE_BUDGET")

    def run_model(model):
        stats = {label: summarize(trial(model, strategy, seed, index) for index in range(trials))
                 for label, strategy in sorted(model["strategies"].items())}
        checks = {label: gates(model, value) for label, value in stats.items()}
        return {"strategies": stats, "pareto": pareto(stats), "checks": checks,
                "passed": all(row["passed"] for check in checks.values() for row in check),
                "source_sha256": model["sha256"], "loot_expected_per_victory": expected(model["loot"]),
                "progression_curve": [[i+1, xp] for i,xp in enumerate(model["progression"]["rank_xp"])]}

    primary = run_model(base)
    secondary = run_model(alternative) if alternative is not None else None
    return {"schema": "mossrail.balance-report/v1", "seed": seed, "trials": trials,
            "turn_budget": budget, **primary, "candidate": secondary,
            "comparison": compare(primary, secondary) if secondary is not None else None,
            "passed": primary["passed"] if secondary is None else secondary["passed"]}
