#!/usr/bin/env python3
"""Prove that a Mossrail layout archive can start clean and reach a real runtime."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def run(source, *args, timeout=45, input=None, quiet=True):
    return subprocess.run([str(x) for x in args], cwd=source, text=True, input=input,
                          capture_output=quiet, check=True, timeout=timeout).stdout


def wire(method, number=None, **params):
    request = {"jsonrpc": "2.0", "method": method}
    if number is not None:
        request["id"] = number
    if params:
        request["params"] = params
    return json.dumps(request) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--jobs", type=int, default=4, choices=range(1, 9))
    p.add_argument("--archive", type=Path)
    p.add_argument("--compiled-reference", nargs=2, type=Path, metavar=("BASELINE_TAR", "ENGINE"),
                   help="Prove runtime using a previously verified binary only if native sources and build plan match.")
    args = p.parse_args()
    with tempfile.TemporaryDirectory(prefix="mossrail-bootstrap-") as tmp:
        root = Path(tmp)
        source_archive = args.archive.resolve() if args.archive else root / "source.tar.gz"
        if args.archive is None:
            run(ROOT, sys.executable, "tools/source_release.py", source_archive)
        with tarfile.open(source_archive) as archive:
            # Only the Mossrail release root is expected; no links or devices.
            for m in archive.getmembers():
                path = Path(m.name)
                assert (m.isdir() or m.isreg()) and not path.is_absolute()
                assert path.parts[0] == "pixel-engine-oficina" and ".." not in path.parts
            archive.extractall(root, filter="data")
        source = root / "pixel-engine-oficina"
        assert not (source / "build").exists()
        run(source, "sha256sum", "--quiet", "-c", "OFICINA-MANIFEST.sha256")
        structure = json.loads(run(source, sys.executable, "tests/test_engine_layout.py", "--workspace", source))
        catalog = json.loads(run(source, "./scripts/check-engine-layout", "--namespace", "runtime"))
        assert catalog["module_count"] == structure["namespaces"] and catalog["selected"] == "runtime"
        assert "core/scene.cpp" in catalog["modules"][0]["paths"]
        if args.compiled_reference:
            baseline_archive, engine = (path.resolve() for path in args.compiled_reference)
            prior = root / "baseline"
            with tarfile.open(baseline_archive) as archive:
                archive.extractall(prior, filter="data")
            prior = prior / "pixel-engine-oficina"
            run(prior, "sha256sum", "--quiet", "-c", "OFICINA-MANIFEST.sha256")
            ext = {".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".hxx"}
            def sources(directory):
                return {p.relative_to(directory).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in directory.rglob("*") if p.is_file() and p.suffix.lower() in ext}
            assert sources(prior) == sources(source), "Native source differs from previously verified build."
            assert run(prior, "make", "-n") == run(source, "make", "-n"), "Native build plan differs."
            proof = json.loads((prior / "docs/evidence/BYOA-11-GATE-RECEIPT.json").read_text())
            expected = proof["artifacts"]["build/engine"]["sha256"]
            assert hashlib.sha256(engine.read_bytes()).hexdigest() == expected
            (source / "build").mkdir()
            shutil.copy2(engine, source / "build/engine")
        else:
            run(source, "make", f"-j{args.jobs}", timeout=900, quiet=False)
        feed = wire("initialize", 1, protocolVersion="2025-11-25", capabilities={},
                    clientInfo={"name": "bootstrap-check", "version": "1"})
        feed += wire("notifications/initialized")
        feed += wire("tools/list", 2)
        def verify_mcp(*command):
            lines = [json.loads(s) for s in run(source, *command, input=feed).splitlines()]
            assert lines[0]["result"]["protocolVersion"] == "2025-11-25"
            tools = lines[1]["result"]["tools"]
            assert any(tool["name"] == "scene_inspect" for tool in tools)
            return lines
        assert verify_mcp("./mcp/serve") == verify_mcp("./mossrail", "mcp")
        demo = "demos/portable/ronda-neon"
        run(source, "./build/engine", "--validate", demo, "--input", demo+"/input.json")
        run(source, "./build/engine", "--project", demo, "--frames", 200, "--headless", 1,
            "--input", demo+"/input.json", "--out", root/"replay")
        frames = json.loads((root/"replay"/"telemetry.json").read_text())["frames"]
        assert len(frames) == 200 and frames[-1]["goal"]
        print(json.dumps({"section": 70, "cold_source_build": not bool(args.compiled_reference),
                          "matched_verified_binary_and_source_plan": bool(args.compiled_reference),
                          "manifest_sha256_checked": True,
                          "canonical_mcp_equals_legacy": True, "native_replay_frames": len(frames),
                          "goal": True, "engine_sha256": hashlib.sha256((source/"build"/"engine").read_bytes()).hexdigest(),
                          "catalog_sha256": structure["catalog_sha256"]}, sort_keys=True))


if __name__ == "__main__":
    main()
