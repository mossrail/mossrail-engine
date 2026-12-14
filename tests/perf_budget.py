"""CLI verification: deterministic synthetic gates and measured Oficina raster smoke test."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
CLI = [sys.executable, str(ROOT / "tools/perf_budget.py")]

def write(path, samples):
    path.write_text("".join(json.dumps({"tick": t, "duration_ns": v}) + "\n" for t, v in samples))

def run(code, *args):
    ret = subprocess.run([*CLI, *map(str,args)], text=True, capture_output=True, check=False, timeout=8)
    assert ret.returncode == code, (ret.returncode, ret.stderr, ret.stdout)
    return json.loads(ret.stdout)

with TemporaryDirectory() as folder:
    d = Path(folder)
    b, c = d / "baseline.jsonl", d / "candidate.jsonl"
    write(b, [(0, 50_000_000), (1, 1_000_000), (2, 2_000_000), (3, 3_000_000), (4, 4_000_000)])
    write(c, [(0, 500_000_000), (1, 2_000_000), (2, 4_000_000), (3, 6_000_000), (4, 8_000_000)])
    common = [c, "--baseline", b, "--warmup", "1", "--min-samples", "4"]
    ok = run(0, *common, "--max-p95-ms", 8, "--max-median-ms", 5, "--slow-ms", 6,
             "--max-slow-samples", 1, "--max-p95-regression-pct", 100)
    assert ok["candidate"]["median_ms"] == 5
    assert ok["candidate"]["p95_ms"] == 8
    assert ok["candidate"]["slow_samples"] == 1
    assert ok["candidate"]["warmup_samples_discarded"] == 1
    assert ok["candidate"]["slowest"][0]["tick"] == 4
    assert ok["candidate"]["trace_sha256"] == hashlib.sha256(c.read_bytes()).hexdigest()
    assert ok["delta"]["p95_pct"] == 100
    assert len(ok["checks"]) == 4 and all(a["ok"] for a in ok["checks"])
    fail = run(1, *common, "--max-p95-ms", 7.99999, "--max-p95-regression-pct", 99)
    assert len(fail["checks"]) == 2 and not any(a["ok"] for a in fail["checks"])
    assert "not enough" in run(2, c, "--warmup", 5, "--min-samples", 1)["invalid_input"]
    for line, expected in [
        ('{"tick":1,"tick":2,"duration_ns":1}', "duplicate key"),
        ('{"tick":true,"duration_ns":1}', "tick"),
        ('{"tick":0,"duration_ns":-1}', "duration_ns"),
        ('{"tick":0,"duration_ns":NaN}', "not valid JSON"),
        ('{"tick":0,"duration_ns":Infinity}', "not valid JSON"),
        ('{"tick":1,"duration_ns":1}\n{"tick":1,"duration_ns":2}', "tick"),
    ]:
        invalid = d/"invalid.jsonl"
        invalid.write_text(line)
        assert expected in run(2, invalid, "--min-samples", 1)["invalid_input"]
    write(b, [(1, 0)])
    write(c, [(1, 1)])
    z = run(1, c, "--baseline", b, "--min-samples", 1, "--max-p95-regression-pct", 100)
    assert z["delta"]["p95_pct"] is None
    write(b, [(2, 1)])
    assert "tick sequences differ" in run(2,c,"--baseline",b,"--min-samples",1)["invalid_input"]
    write(c, list(enumerate(i * 1_000_000 for i in range(1,21))))
    assert run(0,c)["candidate"]["p95_ms"] == 19
    node = shutil.which("node")
    if node is None:
        raise RuntimeError("Node.js is required for actual raster sampling smoke test")
    c.write_bytes(subprocess.check_output([node, str(ROOT/"tools/profile-raster.cjs"), "64"], timeout=8))
    actual = run(0,c,"--warmup",16,"--min-samples",48)
    assert actual["candidate"]["samples"] == 48
    assert actual["candidate"]["first_tick"] == 16 and actual["candidate"]["last_tick"] == 63
    assert actual["candidate"]["max_ms"] >= actual["candidate"]["p95_ms"] >= 0
    subprocess.run([node, "-e",
                    """const assert=require('node:assert/strict');
                    const {profileTicks}=require('./tools/perf-sampler.cjs');
                    const seen=[];
                    const trace=profileTicks((v,i)=>{seen.push([v,i]);},['a','b']);
                    assert.deepEqual(seen,[['a',0],['b',1]]);
                    const records=trace.trim().split('\\n').map(JSON.parse);
                    assert(records.every((x,i)=>x.tick===i&&x.duration_ns>=0));
                    assert.throws(()=>profileTicks(async()=>{},[0]),/Async/);
                    assert.throws(()=>profileTicks(()=>{},[]));
                    """], cwd=ROOT, timeout=8, check=True)
print("Timing budget: deterministic comparisons, malformed traces, sampler and live Oficina raster all passed.")
