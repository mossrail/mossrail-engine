"""Native benchmark console contract, regression oracle and negative policy cases."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "tools/native_benchmark.py"
SUITE = ROOT / "fixtures/native-benchmark-v1.json"


def main():
    engine = Path(sys.argv[1]).resolve()
    def run(expected, *extra, executable=engine):
        res = subprocess.run([sys.executable, str(RUNNER), "--engine", str(executable), *extra],
                             capture_output=True, text=True, timeout=35)
        assert res.returncode == expected and not res.stderr, (res.returncode, res.stdout, res.stderr)
        assert len(res.stdout.splitlines()) == 1
        return json.loads(res.stdout)

    report = run(0)
    assert report["version"] == 1 and report["ok"]
    assert report["passed_cases"] == 3 and report["native_invocations_succeeded"] == 9
    cases = {x["id"]: x for x in report["cases"]}
    assert cases["navigation-clareira"]["proof"] == {"found": True, "cost": 11828, "cells": 12}
    assert cases["physics-sensors"]["proof"] == {"queries": 3, "nearest_hit": 3}
    assert cases["ronda-neon-replay"]["proof"]["frames"] == 200 and cases["ronda-neon-replay"]["proof"]["goal"]
    for case in cases.values():
        assert case["ok"] and case["deterministic"] and [case["expected_sha256"]] == case["observed_sha256"]
        assert len(case["fixture"]["sha256"]) == 64 and case["fixture"]["bytes"] > 0
        stats = case["wall_ns"]
        assert stats["min"] > 0 and stats["min"] <= stats["median"] <= stats["max"] and len(stats["samples"]) == 3

    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        config = temp / "suite.json"
        suite = json.loads(SUITE.read_bytes())
        suite["cases"] = suite["cases"][:1]
        suite["repetitions"] = 2
        extra = ("--suite", str(config))
        config.write_text(json.dumps(suite), encoding="utf-8")
        assert run(0, *extra)["native_invocations_succeeded"] == 2
        suite["cases"][0]["expected_sha256"] = "0"*64
        config.write_text(json.dumps(suite), encoding="utf-8")
        failed = run(1, *extra)["cases"][0]
        assert failed["deterministic"] and failed["diagnostic"]["code"] == "MR_BENCH_REGRESSION"

        # Explicitly opt into a test-only fake binary; the suite cannot pick commands.
        fake = temp / "native-runner-test-only"
        fake.write_text("#!" + sys.executable + "\nimport json,os\nprint(json.dumps("
                        '{"found":True,"cost":os.getpid(),"cells":[]}))\n', encoding="utf-8")
        fake.chmod(0o755)
        unstable = run(1, *extra, executable=fake)["cases"][0]
        assert not unstable["deterministic"] and unstable["diagnostic"]["code"] == "MR_BENCH_NONDETERMINISTIC"

        suite["cases"][0]["command"] = ["not-allowed"]
        config.write_text(json.dumps(suite), encoding="utf-8")
        assert run(2, *extra)["diagnostic"]["code"] == "MR_BENCH_SUITE"
        del suite["cases"][0]["command"]
        suite["cases"][0]["id"] = "../../arbitrary"
        config.write_text(json.dumps(suite), encoding="utf-8")
        assert run(2, *extra)["diagnostic"]["code"] == "MR_BENCH_CASE"
        config.write_text('{"version":1,"version":1}', encoding="utf-8")
        assert run(2, *extra)["diagnostic"]["code"] == "MR_BENCH_JSON"
    print("Native benchmark: 9 native invocations, route/collision/200-frame replay oracles, "
          "golden regression, nondeterminism and rejected command/path input.")


if __name__ == "__main__":
    main()
