"""Exercise engine-native replay, genuine gate, and representative regressions."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demos/portable/ronda-neon"
CHECK = ROOT / "tools/gameplay_check.py"

def main():
    engine = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        subprocess.run([
            str(engine), "--project", str(DEMO), "--frames", "200", "--input", str(DEMO/"input.json"),
            "--out", str(tmp/"run"), "--scale", "1", "--capture", "1"
        ], check=True, capture_output=True, timeout=20)
        trace = tmp/"run/telemetry.json"
        rules = tmp/"rules.json"
        genuine = json.loads(trace.read_text())
        spec = {"version": 1, "rules": [
            {"id": "goal", "mode": "final", "path": ["goal"], "op": "eq", "value": True},
            {"id": "player-in-level", "entity": "player", "mode": "every", "path": ["pivot",1], "op": "lte", "value": 180},
            {"id": "dialogue", "mode": "eventually", "path": ["dialogue","actor"], "op": "eq", "value": "keeper", "to": 120},
            {"id": "goal-once", "mode": "occurrences", "collection": "events", "path": ["type"], "op": "eq", "value": "goal", "min": 1, "max": 1},
            {"id": "goal-latched", "mode": "count", "path": ["goal"], "op": "eq", "value": True, "min": 10},
        ]}
        cmd = [sys.executable, str(CHECK), "--trace", str(trace), "--rules", str(rules)]
        def run(expected):
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
            assert out.returncode == expected, (out.returncode,out.stdout,out.stderr)
            assert not out.stderr and len(out.stdout.splitlines()) == 1
            return json.loads(out.stdout)
        rules.write_text(json.dumps(spec))
        actual = run(0)
        assert actual["ok"] and actual["frame_count"] == 200
        assert actual["rules"][3]["matching_items"] == 1
        assert actual == run(0)
        f = genuine["frames"]
        f[27]["entities"][0]["pivot"][1] = 500
        f[-1]["goal"] = False
        goal_events = next(x["events"] for x in f if any(e["type"]=="goal" for e in x["events"]))
        goal_events.append({"type":"goal"})
        trace.write_text(json.dumps(genuine))
        report = {x["id"]:x for x in run(1)["rules"]}
        assert report["goal"]["diagnostic"]["frame"] == 199
        assert report["player-in-level"]["diagnostic"]["observed"] == 500
        assert report["player-in-level"]["diagnostic"]["frame"] == 27
        assert report["goal-once"]["matching_frames"] == 1 and report["goal-once"]["matching_items"] == 2
        f[28]["frame"] = 30
        trace.write_text(json.dumps(genuine))
        assert run(2)["diagnostic"]["code"] == "MR_QA_TRACE"
        rules.write_text('{"version":1,"version":1,"rules":[]}')
        assert run(2)["diagnostic"]["code"] == "MR_QA_JSON"
        rules.write_text('{"version":1,"rules":[{"id":"bad","mode":"final","path":["goal"],"op":"eq","value":1e1000}]}')
        assert run(2)["diagnostic"]["code"] == "MR_QA_JSON"
        spec["rules"][0]["mode"] = "execute"
        rules.write_text(json.dumps(spec))
        assert run(2)["diagnostic"]["code"] == "MR_QA_RULE"
        print("Gameplay QA: 200 actual native frames; 5 positive invariants; 3 regressions and 4 invalid inputs detected.")

if __name__ == "__main__":
    main()
