"""Prove scoped reproducible native build and incremental reuse for the trusted Mossrail probe."""
from pathlib import Path
from tempfile import TemporaryDirectory

from mossrail_build_execute import SOURCE, execute
from mossrail_build_identity import compare, fingerprint
from mossrail_build_profiles import plan
from mossrail_document import Fault


def _require(condition, message, code="MR_FOUNDATION_BUILD"):
    if not condition:
        raise Fault(code, message)


def _summary(row):
    return {key: row[key] for key in ("mode", "duration_ms", "cache_key", "cache_hit",
            "changed", "rebuilt_objects", "bytes", "sha256")}


def run(root, spec):
    """Build only the installed project probe, using two disjoint private disposable caches."""
    _require(type(spec) is dict and set(spec) == {"schema", "profile", "jobs"}
             and spec["schema"] == "mossrail.foundation-build/v1"
             and spec["profile"] in ("development", "release")
             and type(spec["jobs"]) is int and 1 <= spec["jobs"] <= 4,
             "Expected foundation-build/v1 and an installed development or release probe.",
             "MR_FOUNDATION_BUILD_PLAN")
    _require(Path(root).resolve() == SOURCE,
             "Build evidence applies only to the locally installed trusted Mossrail source.",
             "MR_FOUNDATION_BUILD_SCOPE")
    chosen = plan(spec["profile"], "native", None, spec["jobs"], "probe")
    before = fingerprint(SOURCE)
    try:
        with TemporaryDirectory(prefix="mossrail-foundation-build-") as temp:
            directory = Path(temp)
            shared = directory / "shared"
            isolated = directory / "isolated"
            cold = execute(chosen, shared, mode="incremental", target="probe")
            warm = execute(chosen, shared, mode="incremental", target="probe")
            clean = execute(chosen, isolated, mode="full", target="probe")
            _require(cold["artifact"] == warm["artifact"]
                     and cold["artifact"].is_relative_to(shared)
                     and clean["artifact"].is_relative_to(isolated)
                     and not clean["artifact"].samefile(cold["artifact"]),
                     "Expected an independent clean output and same-path incremental output.")
            _require(compare(cold, warm)["equal"] and compare(cold, clean)["equal"]
                     and cold["cache_key"] == warm["cache_key"] == clean["cache_key"]
                     and cold["source"] == warm["source"] == clean["source"] == before,
                     "Pinned source, toolchain, or output differs across build runs.")
            name = cold["artifact"].name
            _require(not cold["cache_hit"] and name in cold["changed"]
                     and not clean["cache_hit"] and name in clean["changed"]
                     and warm["cache_hit"] and not warm["changed"] and not warm["rebuilt_objects"],
                     "Expected real cold/clean products and zero warm rebuilds.")
            # Read-only hashes are compared by the existing pinned build reports;
            # verify direct byte equality independently as well (streamed, bounded by execute()).
            with cold["artifact"].open("rb") as a, clean["artifact"].open("rb") as b:
                while True:
                    first, second = a.read(256 * 1024), b.read(256 * 1024)
                    _require(first == second, "Clean artifact bytes differ.")
                    if not first:
                        break
    except OSError as exc:
        raise Fault("MR_FOUNDATION_BUILD_IO", "Private build scratch storage was unavailable.") from exc
    _require(fingerprint(SOURCE) == before, "Installed source changed during verification.")
    return {"schema": "mossrail.foundation-build-report/v1", "ok": True, "target": "probe",
            "profile": spec["profile"], "arch": chosen["arch"], "compiler": cold["compiler"],
            "source": before, "runs": {"cold": _summary(cold), "warm": _summary(warm), "clean": _summary(clean)},
            "byte_for_byte": True, "isolated_clean_cache": True, "durable_cache": False,
            "timing_gate": False, "source_change_exercised": False, "artifact_executed": False}
