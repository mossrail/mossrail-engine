"""Validate Mossrail production plans as bounded, non-executable data."""
from collections import deque
from datetime import date
import re

from asset_inventory import InventoryError
from scene_dependencies import ref_path

SCHEMA = "mossrail.production/v1"
ID = r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}"
HASH40 = r"[0-9a-f]{40}"
HASH64 = r"[0-9a-f]{64}"
DATE = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
MAX_ROWS = 8192
MAX_REFERENCES = 65536
CAPACITY = {"roadmap": 64, "milestones": 256, "tasks": 2048, "records": 4096,
            "tests": 2048, "assets": 4096, "scenes": 2048, "regressions": 4096}

# A compact shape vocabulary shared by the validator and the generated
# Draft 2020-12 contract. Cross-record invariants are checked below.
FIELDS = {
    "roadmap": {"id": "id", "title": "title", "milestones": ("list", "id", 256)},
    "milestones": {"id": "id", "title": "title", "target": "date_or_null"},
    "tasks": {"id": "id", "title": "title", "milestone": "id",
              "status": ("enum", "todo", "doing", "blocked", "done"),
              "depends_on": ("list", "id", 128), "requirements": ("list", "requirement", 75),
              "files": ("list", "path", 128), "commits": ("list", "commit", 128),
              "tests": ("list", "id", 128), "assets": ("list", "id", 128),
              "scenes": ("list", "id", 128)},
    "records": {"id": "id", "kind": ("enum", "decision", "issue", "risk"), "task": "id_or_null",
                "title": "title", "status": ("enum", "open", "resolved", "accepted"),
                "detail": "detail", "severity": ("enum", "low", "medium", "high", None)},
    **{table: {"id": "id", "path": "path", "status": ("enum", "pending", "pass", "fail", "review"),
               "sha256": "sha_or_null"} for table in ("tests", "assets", "scenes")},
    "regressions": {"id": "id", "task": "id", "test": "id", "title": "title",
                    "status": ("enum", "open", "resolved")},
}


class ProductionError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require(ok, code, message):
    if not ok:
        raise ProductionError(code, message)


def fail_field(location, expected):
    raise ProductionError("MR_PROD_SCHEMA", f"{location}: expected {expected}.")


def text(value, length, multiline):
    return (isinstance(value, str) and 0 < len(value) <= length and bool(value.strip()) and
            all(c in ("\n\t" if multiline else "") or
                32 <= ord(c) < 127 or ord(c) >= 160 and not 0xD800 <= ord(c) <= 0xDFFF
                for c in value))


def shape(value, shape_name, location, counters):
    if isinstance(shape_name, tuple):
        rule, *arg = shape_name
        if rule == "enum":
            if not any(type(value) is type(choice) and value == choice for choice in arg):
                fail_field(location, "a declared enum value")
            return
        element, max_count = arg
        require(isinstance(value, list), "MR_PROD_SCHEMA", f"{location}: expected an array.")
        require(len(value) <= max_count, "MR_PROD_LIMIT", f"{location}: too many values.")
        counters[0] += len(value)
        require(counters[0] <= MAX_REFERENCES, "MR_PROD_LIMIT", "Plan exceeds the reference budget.")
        seen = set()
        for index, item in enumerate(value):
            shape(item, element, f"{location}[{index}]", counters)
            require(item not in seen, "MR_PROD_DUPLICATE", f"{location}: repeated value.")
            seen.add(item)
        return
    if shape_name.endswith("_or_null"):
        if value is None:
            return
        shape_name = shape_name.removesuffix("_or_null")
    if shape_name in ("id", "commit", "sha", "date"):
        pattern = {"id": ID, "commit": HASH40, "sha": HASH64, "date": DATE}[shape_name]
        if not isinstance(value, str) or len(value) > 64 or not re.fullmatch(pattern, value):
            fail_field(location, shape_name)
        if shape_name == "date":
            try:
                date.fromisoformat(value)
            except ValueError:
                fail_field(location, "a real date in YYYY-MM-DD")
        return
    if shape_name == "requirement":
        if type(value) is not int or not 1 <= value <= 75:
            fail_field(location, "integer requirement 1..75")
        return
    if shape_name == "path":
        require(isinstance(value, str), "MR_PROD_SCHEMA", f"{location}: expected a path string.")
        try:
            ref_path(value)
        except (InventoryError, UnicodeError) as err:
            raise ProductionError("MR_PROD_PATH", f"{location}: expected a safe relative path.") from err
        return
    if shape_name in ("title", "detail"):
        if not text(value, 160 if shape_name == "title" else 4096, shape_name == "detail"):
            fail_field(location, "non-empty bounded text without control characters")
        return
    raise AssertionError(f"unknown shape {shape_name}")


def check_dag(tasks):
    fanout = {key: [] for key in tasks}
    degree = {}
    for key, task in tasks.items():
        degree[key] = len(task["depends_on"])
        for prior in task["depends_on"]:
            fanout[prior].append(key)
    ready = deque(key for key, value in degree.items() if value == 0)
    visited = 0
    while ready:
        key = ready.popleft()
        visited += 1
        for dependent in fanout[key]:
            degree[dependent] -= 1
            if not degree[dependent]:
                ready.append(dependent)
    require(visited == len(tasks), "MR_PROD_CYCLE", "Task dependencies must form an acyclic graph.")


def validate(plan):
    """Return the original dict after validating all structural and graph constraints."""
    require(isinstance(plan, dict) and set(plan) == {"schema", "project", *FIELDS}, "MR_PROD_SCHEMA",
            "Plan v1 requires the project and eight arrays, with no extra fields.")
    require(plan["schema"] == SCHEMA, "MR_PROD_VERSION", "Unsupported production plan version.")
    counters = [0]
    shape(plan["project"], "id", "project", counters)
    count = 0
    tables = {}
    all_ids = set()
    for name, fields in FIELDS.items():
        rows = plan[name]
        require(isinstance(rows, list), "MR_PROD_SCHEMA", f"{name}: expected an array.")
        count += len(rows)
        require(len(rows) <= CAPACITY[name] and count <= MAX_ROWS, "MR_PROD_LIMIT",
                f"{name}: plan exceeds the row budget.")
        table = tables[name] = {}
        for i, row in enumerate(rows):
            location = f"{name}[{i}]"
            require(isinstance(row, dict) and row.keys() == fields.keys(), "MR_PROD_SCHEMA",
                    f"{location}: missing or unexpected fields.")
            for field, constraint in fields.items():
                shape(row[field], constraint, f"{location}.{field}", counters)
            identifier = row["id"]
            require(identifier not in all_ids, "MR_PROD_DUPLICATE", f"{location}: repeated stable ID.")
            all_ids.add(identifier)
            table[identifier] = row

    def reference(identifier, table, context):
        require(identifier in tables[table], "MR_PROD_REFERENCE",
                f"{context}: unknown {table} reference '{identifier}'.")

    mapped = set()
    for roadmap in plan["roadmap"]:
        for milestone in roadmap["milestones"]:
            reference(milestone, "milestones", roadmap["id"])
            mapped.add(milestone)
    require(len(mapped) == len(tables["milestones"]), "MR_PROD_REFERENCE",
            "Every milestone must appear in a roadmap.")

    for task in plan["tasks"]:
        key = task["id"]
        reference(task["milestone"], "milestones", key)
        for field, table in (("depends_on", "tasks"), ("tests", "tests"), ("assets", "assets"), ("scenes", "scenes")):
            for identifier in task[field]:
                reference(identifier, table, key)
    check_dag(tables["tasks"])

    for record in plan["records"]:
        if record["task"] is not None:
            reference(record["task"], "tasks", record["id"])

    open_regressions = set()
    for regression in plan["regressions"]:
        task, related = regression["task"], regression["test"]
        reference(task, "tasks", regression["id"])
        reference(related, "tests", regression["id"])
        require(related in tables["tasks"][task]["tests"], "MR_PROD_REFERENCE",
                f"{regression['id']}: regression test must be linked to its task.")
        if regression["status"] == "open":
            open_regressions.add(task)

    for field in ("tests", "assets", "scenes"):
        for evidence in plan[field]:
            require(evidence["status"] != "pass" or evidence["sha256"] is not None, "MR_PROD_EVIDENCE",
                    f"{evidence['id']}: passing evidence requires a SHA-256 pin.")
    for task in plan["tasks"]:
        key, status = task["id"], task["status"]
        if status in ("doing", "done"):
            require(all(tables["tasks"][prior]["status"] == "done" for prior in task["depends_on"]),
                    "MR_PROD_PROGRESS", f"{key}: active work requires completed prerequisites.")
        if status == "done":
            require(key not in open_regressions, "MR_PROD_PROGRESS", f"{key}: completed task has an open regression.")
            for field in ("tests", "assets", "scenes"):
                require(all(tables[field][identifier]["status"] == "pass" for identifier in task[field]),
                        "MR_PROD_PROGRESS", f"{key}: completed task has {field} still awaiting acceptance.")
    return plan


def schema_document():
    """Build the published structural schema; graph invariants stay in validate()."""
    def prop(spec):
        if isinstance(spec, tuple):
            tag, *rest = spec
            if tag == "enum":
                return {"enum": rest}
            return {"type": "array", "minItems": 0, "maxItems": rest[1],
                    "uniqueItems": True, "items": prop(rest[0])}
        if spec.endswith("_or_null"):
            return {"anyOf": [prop(spec.removesuffix("_or_null")), {"type": "null"}]}
        return {"$ref": f"#/$defs/{spec}"}

    def pattern(source, limit):
        # '$' also matches before a trailing newline in several validators.
        return {"type": "string", "pattern": f"^{source}$(?![\\s\\S])", "maxLength": limit}

    def table(fields):
        return {"type": "object", "additionalProperties": False, "required": list(fields),
                "properties": {name: prop(spec) for name, spec in fields.items()}}

    definitions = {
        "id": pattern(ID, 64), "commit": pattern(HASH40, 40), "sha": pattern(HASH64, 64),
        "date": {**pattern(DATE, 10), "format": "date"},
        "requirement": {"type": "integer", "minimum": 1, "maximum": 75},
        "path": {"type": "string", "minLength": 1, "maxLength": 1024,
                 "description": "Project-relative NFC path; the runtime validator additionally checks components and private names."},
        "title": {"type": "string", "minLength": 1, "maxLength": 160},
        "detail": {"type": "string", "minLength": 1, "maxLength": 4096},
        **{name: table(fields) for name, fields in FIELDS.items()},
    }
    condition = {"if": {"required": ["status"], "properties": {"status": {"const": "pass"}}},
                 "then": {"properties": {"sha256": prop("sha")}}}
    for name in ("tests", "assets", "scenes"):
        definitions[name].update(condition)
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "urn:mossrail:production:1",
        "title": "Mossrail production plan v1",
        "description": "Structural contract. Mossrail also enforces safe paths, unique IDs, graph references, budgets and coherent progress.",
        "type": "object", "additionalProperties": False,
        "required": ["schema", "project", *FIELDS],
        "properties": {"schema": {"const": SCHEMA}, "project": prop("id"),
                       **{name: {"type": "array", "maxItems": CAPACITY[name],
                                 "items": {"$ref": f"#/$defs/{name}"}} for name in FIELDS}},
        "$defs": definitions,
    }
