"""Closed, bounded game-design rules and checks against observed metrics."""
import math
import re

from mossrail_document import Fault

SCHEMA_ERROR = "MR_DESIGN_SCHEMA"
REFERENCE_ERROR = "MR_DESIGN_REFERENCE"
MAX_ROWS = 128
MAX_SUMMARY_BYTES = 512
MAX_VALUE = 1_000_000_000
MAX_PERCENT = 1_000
MAX_PPM = 1_000_000
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
SECTIONS = {
    "mechanics": {"id", "summary"},
    "rules": {"id", "mechanic", "summary"},
    "objectives": {"id", "rule", "summary"},
    "progression": {"objective", "rank", "unlock_xp"},
    "difficulty": {"id", "combat_pct", "reward_pct"},
    "restrictions": {"id", "metric", "min", "max"},
}
METRICS = frozenset(("money_median", "win_ppm", "reward_p95", "turns_p95", "seconds_p95"))


def require(condition, message, code=SCHEMA_ERROR):
    if not condition:
        raise Fault(code, message)


def is_id(value):
    return type(value) is str and ID.fullmatch(value) is not None


def is_summary(value):
    if type(value) is not str or not value.strip():
        return False
    if any(ord(char) < 32 or 127 <= ord(char) <= 159 for char in value):
        return False
    try:
        return len(value.encode("utf-8")) <= MAX_SUMMARY_BYTES
    except UnicodeEncodeError:
        return False


def is_integer(value, minimum, maximum):
    return type(value) is int and minimum <= value <= maximum


def validate(raw):
    """Validate exact fields, references and ordered progression without rewriting input."""
    require(type(raw) is dict and raw.keys() == SECTIONS.keys(),
            "Expected the six game design sections.")
    id_sets = {}
    for section, fields in SECTIONS.items():
        rows = raw[section]
        minimum = 0 if section == "restrictions" else 1
        require(type(rows) is list and minimum <= len(rows) <= (64 if section == "objectives" else MAX_ROWS),
                f"Invalid game design row count in {section}.")
        seen = set()
        for row in rows:
            require(type(row) is dict and row.keys() == fields,
                    f"Invalid game design fields in {section}.")
            if "id" in fields:
                key = row["id"]
                require(is_id(key), f"Invalid game design identifier in {section}.")
                require(key not in seen, f"Duplicate game design identifier in {section}.",
                        REFERENCE_ERROR)
                seen.add(key)
            if "summary" in fields:
                require(is_summary(row["summary"]), f"Invalid game design summary in {section}.")
        id_sets[section] = seen

    for section, ref, target in (("rules", "mechanic", "mechanics"),
                                 ("objectives", "rule", "rules"),
                                 ("progression", "objective", "objectives")):
        for row in raw[section]:
            key = row[ref]
            require(is_id(key), f"Invalid game design reference in {section}.")
            require(key in id_sets[target], f"Unresolved game design reference in {section}.",
                    REFERENCE_ERROR)

    objectives, last_rank, last_xp = set(), 0, 0
    for row in raw["progression"]:
        objective, rank, xp = row["objective"], row["rank"], row["unlock_xp"]
        require(objective not in objectives, "Duplicate objective in progression.", REFERENCE_ERROR)
        objectives.add(objective)
        require(is_integer(rank, 1, MAX_VALUE) and is_integer(xp, 0, MAX_VALUE)
                and rank > last_rank and xp >= last_xp,
                "Progression needs increasing positive ranks and nondecreasing experience.")
        last_rank, last_xp = rank, xp
    require(objectives == id_sets["objectives"], "Progression must cover every objective exactly once.",
            REFERENCE_ERROR)

    for row in raw["difficulty"]:
        require(all(is_integer(row[field], 0, MAX_PERCENT) for field in ("combat_pct", "reward_pct")),
                "Difficulty percentages must be bounded nonnegative integers.")

    for row in raw["restrictions"]:
        metric = row["metric"]
        require(type(metric) is str and metric in METRICS, "Unsupported game design restriction metric.")
        maximum = MAX_PPM if metric == "win_ppm" else MAX_VALUE
        low, high = row["min"], row["max"]
        require(is_integer(low, 0, maximum) and is_integer(high, 0, maximum) and low <= high,
                "Game design restriction bounds are invalid.")
    return raw


def evaluate(restrictions, observed):
    """Compare inclusive limits to observed metrics; missing/invalid data never passes."""
    results = []
    for row in restrictions:
        actual = observed.get(row["metric"])
        if not (type(actual) is int or (type(actual) is float and math.isfinite(actual))):
            actual = None
        passed = actual is not None and row["min"] <= actual <= row["max"]
        results.append({**row, "actual": actual, "passed": passed})
    return results
