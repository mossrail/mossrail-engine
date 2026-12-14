"""Normalize bounded compiler observations and observed performance thresholds."""
import math
import re

from asset_inventory import InventoryError
from mossrail_document import Fault, decode, fail
from scene_dependencies import ref_path

MAX_BYTES = 256 * 1024
MAX_ROWS = 128
COMPILER_LINE = re.compile(
    r"(?P<path>[^:]{1,512}):(?P<line>[0-9]{1,8}):(?P<column>[0-9]{1,8}):\s*"
    r"(?P<severity>fatal error|error|warning|note):\s*(?P<message>.*)\Z")
SAFE_PATH = re.compile(r"[A-Za-z0-9][A-Za-z0-9/_.-]*\Z")
METRIC = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,63}\Z")
UNITS = {"ms", "bytes", "fps", "ppm", "%"}
COMPILE_DOC = "docs/AGENT-SURFACE.md"
PERFORMANCE_DOC = "docs/METRICAS-DE-PRODUCAO.md"


def require(ok, message):
    if not ok:
        fail("MR_DIAGNOSTICS_SCHEMA", message)


def compiler_location(path, line, column):
    if not SAFE_PATH.fullmatch(path) or line < 1 or column < 1:
        return None
    try:
        ref_path(path)
    except InventoryError:
        return None
    return {"path": path, "line": line, "column": column}


def compiler_rows(text):
    rows = []
    for line in text.splitlines():
        m = COMPILER_LINE.fullmatch(line)
        if m is None:
            continue
        declared = m["severity"]
        severity = "info" if declared == "note" else "error" if declared == "fatal error" else declared
        lower = m["message"].lower()
        if "not declared" in lower or "undeclared identifier" in lower:
            cause = "unresolved_identifier"
            actions = ["check spelling and declaration scope", "rebuild the affected translation unit"]
        elif "no such file or directory" in lower or "file not found" in lower:
            cause = "missing_include_or_file"
            actions = ["check the declared include or dependency path", "rebuild using the project toolchain"]
        elif "expected" in lower:
            cause = "syntax_or_type_expectation"
            actions = ["inspect the cited expression or adjacent declaration", "rerun the compiler after reviewing the edit"]
        else:
            cause = "compiler_" + declared.replace(" ", "_")
            actions = ["inspect the cited source in the local compiler context", "rebuild after reviewing related diagnostics"]
        row = {"code": "MR_DIAG_COMPILE", "severity": severity,
               "message": {"error": "The compiler reported an error.",
                           "warning": "The compiler reported a warning.",
                           "info": "The compiler reported a related note."}[severity],
               "cause": cause, "suggested_actions": actions, "documentation": COMPILE_DOC}
        loc = compiler_location(m["path"], int(m["line"]), int(m["column"]))
        if loc is not None:
            row["location"] = loc
        rows.append(row)
        require(len(rows) <= MAX_ROWS, "Compiler diagnostics exceed the observation row budget.")
    require(bool(rows), "No supported compiler diagnostic found.")
    return rows


def natural_real(value):
    return type(value) in (int, float) and 0 <= value <= 10**15 and (
        type(value) is int or math.isfinite(value))


def performance(text):
    try:
        observed = decode(text.encode("utf-8"))
    except Fault as exc:
        raise Fault("MR_DIAGNOSTICS_SCHEMA", "Expected one typed performance JSON observation.") from exc
    require(type(observed) is dict and observed.keys() == {"metric", "value", "limit", "unit"}
            and type(observed["metric"]) is str and METRIC.fullmatch(observed["metric"])
            and natural_real(observed["value"]) and natural_real(observed["limit"])
            and type(observed["unit"]) is str and observed["unit"] in UNITS,
            "Expected metric, finite nonnegative value and limit, and a supported unit.")
    metric, value, limit, unit = (observed[key] for key in ("metric", "value", "limit", "unit"))
    exceeded = value < limit if unit == "fps" else value > limit
    direction = "minimum" if unit == "fps" else "maximum"
    return [{"code": "MR_DIAG_PERFORMANCE_LIMIT" if exceeded else "MR_DIAG_PERFORMANCE",
             "severity": "warning" if exceeded else "info",
             "message": f"{metric}: observed {value} {unit}; {direction} {limit} {unit}.",
             "cause": "observed_threshold_missed" if exceeded else "observed_threshold_met",
             "suggested_actions": ["repeat the same measured workload", "profile the measured bottleneck"]
             if exceeded else ["retain this observation as a comparable baseline"],
             "documentation": PERFORMANCE_DOC}]


def convert(domain, text):
    """Return only structured observations; never execute build-log input."""
    require(type(text) is str and len(text.encode("utf-8", errors="replace")) <= MAX_BYTES,
            "Expected diagnostic text within the byte budget.")
    if domain == "compilation":
        return compiler_rows(text)
    if domain == "performance":
        return performance(text)
    require(False, "Unsupported diagnostic domain.")
