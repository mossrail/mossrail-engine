"""Exercise shipped data-only tools in isolated serial and parallel workspaces."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import signal
import subprocess
from tempfile import TemporaryDirectory, TemporaryFile
from threading import Barrier, BrokenBarrierError

from mossrail_document import Fault, Workspace, decode, encode

BASE = Path(__file__).resolve().parents[1]
SPEC = "mossrail.foundation-parallel/v1"
REPORT = "mossrail.foundation-parallel-report/v1"
LIMIT = 2 * 1024 * 1024
FIXTURES = {
    "components": "fixtures/reusable-components/courier.json",
    "asset": "fixtures/workshop/courier-front.png",
    "simulation": "fixtures/npc-simulation/watchpost.json",
}
JOBS = (*FIXTURES, "validation")


def need(ok, message):
    if not ok:
        raise Fault("MR_FOUNDATION_PARALLEL", message)


def digest(raw):
    return sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def asset_plan(raw):
    return {"schema": "mossrail.asset-build/v1",
            "profile": {"platform": "desktop", "max_image_edge": 4096, "thumb_edge": 18,
                        "compression": 6, "audio_rate": 24000},
            "assets": [{"id": "courier", "path": "courier.png", "sha256": digest(raw), "kind": "image",
                        "deps": [], "license": "Shipped local Mossrail fixture",
                        "origin": "authored", "author": "Mossrail"}]}


def _inputs(name, sources):
    if name == "components":
        return {"plan.json": sources[name]}, ["components", "run", "--plan", "plan.json"]
    if name == "asset":
        raw = sources[name]
        args = ["asset-build", "--plan", "plan.json", "--cache", "cache"]
        return {"courier.png": raw, "plan.json": encode(asset_plan(raw))}, args
    if name == "simulation":
        return {"scenario.json": sources[name]}, ["npc", "simulate", "--scenario", "scenario.json", "--require-goal"]
    return {"plan.json": b'{"schema":"mossrail.component-plan/v1","instances":[],"transactions":false}'}, [
        "components", "run", "--plan", "plan.json"]


def _invoke(home, engine, args):
    runner = ["/usr/bin/prlimit", "--fsize=" + str(LIMIT), "--as=805306368", "--cpu=12", "--core=0", "--"]
    command = [*runner, str(BASE / "mossrail"), "--workspace", str(home), "--engine", str(engine), *args]
    with TemporaryFile(dir=home) as out, TemporaryFile(dir=home) as err:
        proc = subprocess.Popen(command, cwd=BASE, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                start_new_session=True,
                                env={"PATH": "/usr/local/bin:/usr/bin:/bin", "LC_ALL": "C.UTF-8",
                                     "PYTHONDONTWRITEBYTECODE": "1"})
        try:
            exit_code = proc.wait(timeout=18)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            need(False, "A fixed local tool exceeded the exercise deadline.")
        out.seek(0)
        err.seek(0)
        body, diag = out.read(LIMIT + 1), err.read(LIMIT + 1)
        need(len(body) < LIMIT and len(diag) < LIMIT, "A fixed tool exceeded its output budget.")
    return exit_code, body, diag


def _facts(name, report):
    if name == "components":
        need(report.get("schema") == "mossrail.component-report/v1" and report.get("tick") == 2
             and all(row.get("ok") is True for row in report["transactions"]),
             "The real component fixture did not complete its ordered transactions.")
        target = report["instances"]["follow"]["state"]["target_position"]
        need(target == [23, 0, 12], "The attached camera did not see the final actor location.")
        return {"transactions": len(report["transactions"]), "camera_target": target}
    if name == "asset":
        need(report.get("schema") == "mossrail.asset-build-report/v1" and len(report["entries"]) == 1,
             "The fixed art input did not build a real asset.")
        asset = report["entries"][0]
        need(asset["id"] == "courier" and asset["cache_hit"] is False and len(asset["artifacts"]) >= 2,
             "The asset build did not emit fresh derivatives in its isolated cache.")
        return {"asset": "courier", "derivatives": [row["suffix"] for row in asset["artifacts"]]}
    need(report.get("schema") == "mossrail.npc-simulation-report/v1" and report.get("passed") is True
         and report["goal"]["reached"] is True and report["goal"]["first_tick"] == 6,
         "The shipped behavior simulation did not reach the declared goal.")
    return {"ticks": len(report["frames"]), "goal_tick": report["goal"]["first_tick"]}


def _job(name, engine, sources):
    with TemporaryDirectory(prefix="mossrail-fundamentals-") as path:
        home = Path(path)
        inputs, args = _inputs(name, sources)
        for key, raw in inputs.items():
            (home / key).write_bytes(raw)
        exit_code, out, err = _invoke(home, engine, args)
        need(all((home / key).read_bytes() == raw for key, raw in inputs.items()),
             "A fixed tool changed its authored input.")
        expected = set(inputs) | ({"cache"} if name == "asset" else set())
        need({p.name for p in home.iterdir()} == expected, "A job left an unexpected local artifact.")
        if name == "asset":
            need((home / "cache").is_dir() and not (home / "cache").is_symlink(), "Asset cache is not isolated.")
        if name == "validation":
            need(exit_code == 2 and not out and err, "The ordinary invalid data case was not refused.")
            value = decode(err)
            code = value["diagnostics"][0]["code"]
            need(code == "MR_COMPONENT_PLAN", "The ordinary validation diagnostic did not stay stable.")
            facts = {"diagnostic": code}
        else:
            need(exit_code == 0 and out and not err, "A fixed shipped tool rejected its sample inputs.")
            value = decode(out)
            facts = _facts(name, value)
        wire = canonical(value)
        return wire, {"id": name, "exit": exit_code, "report_sha256": digest(wire),
                      "input_sha256": {key: digest(raw) for key, raw in sorted(inputs.items())},
                      "facts": facts, "isolated": True}


def run(root, spec):
    if type(spec) is str:
        spec = decode(root.read(spec, 16384)[0])
    need(type(spec) is dict and spec == {"schema": SPEC}, "Use the fixed foundation parallel plan.")
    try:
        engine = Path(root.engine).resolve(strict=True)
        with Workspace(BASE, engine, read_only=True) as reader:
            sources = {k: reader.read(p, LIMIT)[0] for k, p in FIXTURES.items()}
        serial = [_job(name, engine, sources) for name in JOBS]
        ready = Barrier(3, timeout=5)

        def parallel_job(index, name):
            if index < 3:
                ready.wait()
            return _job(name, engine, sources)

        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = [pool.submit(parallel_job, i, name) for i, name in enumerate(JOBS)]
            parallel = [f.result() for f in futures]
    except (OSError, BrokenBarrierError, subprocess.SubprocessError):
        raise Fault("MR_FOUNDATION_PARALLEL", "Could not run the bounded local exercise.") from None
    need(serial == parallel, "A complete canonical job report differed between serial and parallel execution.")
    return {"schema": REPORT, "passed": True, "workers": 3,
            "serial_parallel_identical": True, "jobs": [row for _, row in serial]}
