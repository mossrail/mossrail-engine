"""Read and simulate a versioned game design specification without writing or executing linked files."""
from collections import Counter
from hashlib import sha256
from random import Random

from mossrail_document import Fault, decode
import mossrail_design_combat as combat
import mossrail_design_economy as economy
import mossrail_design_rules as rules
import mossrail_design_trace as trace

SCHEMA = "mossrail.game-design/v1"
REPORT = "mossrail.game-design-report/v1"
MAX_FILE = 256 * 1024
MAX_STEPS = 2_000_000
MAX_EXPERIMENTS = 16_384
PLAN = ("mechanics", "rules", "objectives", "progression", "difficulty", "restrictions")
FIELDS = frozenset(("schema", "title", "economy", "combat", "trace", *PLAN))


def require(condition, message, code="MR_DESIGN_SCHEMA"):
    if not condition:
        raise Fault(code, message)


def read_plan(raw):
    try:
        doc = decode(raw)
    except Fault:
        raise Fault("MR_DESIGN_SCHEMA", "Design requires strict UTF-8 JSON without repeated keys.") from None
    require(type(doc) is dict and set(doc) == FIELDS and doc["schema"] == SCHEMA,
            "Expected the exact game design v1 sections.")
    title = doc["title"]
    require(type(title) is str and bool(title.strip()) and len(title) <= 128
            and all(ord(c) >= 32 and not 127 <= ord(c) <= 159 for c in title)
            and all(not 0xD800 <= ord(c) <= 0xDFFF for c in title),
            "Expected an ordinary title of up to 128 characters.")
    return (doc, rules.validate({key:doc[key] for key in PLAN}),
            economy.validate(doc["economy"]), combat.validate(doc["combat"]))


def stream(seed, preset, domain):
    return Random(int.from_bytes(sha256(f"{seed}:{preset}:{domain}".encode("ascii")).digest(), "big"))


def distribution(values):
    ordered = sorted(values)
    count = len(ordered)
    def percentile(p):
        return ordered[(p * count + 99) // 100 - 1]
    histogram = Counter(ordered)
    # Exact frequencies, not a dense allocation based on the numeric span.
    return {"min": ordered[0], "p50": percentile(50), "p95": percentile(95),
            "max": ordered[-1],
            "distribution": [[value, histogram[value]] for value in sorted(histogram)]}


def simulate(difficulty, economics, battle, restrictions, seed, trials):
    offense = stream(seed, difficulty["id"], "combat")
    store = stream(seed, difficulty["id"], "economy")
    wins = 0
    observations = {k: [] for k in ("money", "reward", "turns", "seconds")}
    for _ in range(trials):
        won, turns, seconds = combat.sample(battle, offense, difficulty["combat_pct"])
        money, reward = economy.sample(economics, store, difficulty["reward_pct"], won)
        wins += int(won)
        for key, value in zip(observations, (money, reward, turns, seconds)):
            observations[key].append(value)
    tables = {key: distribution(values) for key, values in observations.items()}
    metrics = {"money_median": tables["money"]["p50"], "reward_p95": tables["reward"]["p95"],
               "turns_p95": tables["turns"]["p95"], "seconds_p95": tables["seconds"]["p95"],
               "win_ppm": wins * 1_000_000 // trials}
    checks = rules.evaluate(restrictions, metrics)
    return {"id": difficulty["id"], "combat_pct": difficulty["combat_pct"],
            "reward_pct": difficulty["reward_pct"], "wins": wins, "losses": trials-wins,
            "metrics": metrics, "tables": tables, "restrictions": checks,
            "passed": all(check["passed"] for check in checks)}


def analyze(workspace, spec, seed, trials):
    require(type(seed) is int and 0 <= seed <= 2**32-1
            and type(trials) is int and 1 <= trials <= 4096,
            "Expected seed 0..4294967295 and 1..4096 trials.")
    raw, _ = workspace.read(spec, MAX_FILE)
    doc, plan, economic, battle = read_plan(raw)
    trials_total = len(plan["difficulty"]) * trials
    require(trials_total <= MAX_EXPERIMENTS and trials_total * battle["turn_limit"] <= MAX_STEPS,
            "Requested design analysis exceeds the experiment or turn budget.", "MR_DESIGN_BUDGET")
    linked = trace.report(workspace, doc["trace"], plan)
    results = [simulate(preset, economic, battle, plan["restrictions"], seed, trials)
               for preset in plan["difficulty"]]
    curves = {"progression": [[row["rank"], row["unlock_xp"]] for row in plan["progression"]],
              "difficulty": [{"id": row["id"], **row["metrics"]} for row in results]}
    return {"schema": REPORT, "title": doc["title"], "source_sha256": sha256(raw).hexdigest(),
            "seed": seed, "trials": trials, "passed": all(row["passed"] for row in results),
            "design": plan, "model": {"economy": economic, "combat": battle},
            "difficulty": results, "curves": curves, "trace": linked}
