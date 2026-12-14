"""Offline playtest aggregates from real, separately recorded native sessions."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demos/portable/ronda-neon"
CHECK = ROOT / "tools/playtest_metrics.py"


def main():
    engine = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        idle = temp / "idle-input.json"
        idle.write_text('{"events":[]}', encoding="utf-8")

        def capture(name, input_path, frames):
            out = temp / name
            subprocess.run([
                str(engine), "--project", str(DEMO), "--frames", str(frames), "--input", str(input_path),
                "--out", str(out), "--scale", "1", "--capture", "1"
            ], check=True, capture_output=True, timeout=15)
            return out / "telemetry.json"

        input_path = DEMO / "input.json"
        a = [capture("control-pass-1", input_path, 200), capture("control-idle", idle, 180),
             capture("control-pass-2", input_path, 220)]
        b = [capture(f"treatment-{i}", input_path, frames) for i, frames in enumerate((200, 210, 220))]

        def run(paths, rc, *opts):
            result = subprocess.run([sys.executable, str(CHECK), *opts, *map(str, paths)], text=True,
                                    capture_output=True, timeout=15)
            assert result.returncode == rc and not result.stderr, (result.returncode, result.stdout, result.stderr)
            assert len(result.stdout.splitlines()) == 1 and str(temp) not in result.stdout
            return json.loads(result.stdout)

        consent = "--ack-consent"
        assert run([temp/"not-even-readable"], 2)["diagnostic"] == {
            "scope": "policy", "code": "MR_PLAYTEST_CONSENT"}
        assert run(a[:2], 0, consent)["baseline"] == {"sessions": 2, "suppressed": True}
        control = run(a, 0, consent, "--event", "jump", "--event", "goal", "--event", "absent")
        assert control == run(a[::-1], 0, consent, "--event", "goal", "--event", "jump", "--event", "absent")
        cohort = control["baseline"]
        assert cohort["goal_reached"] == 2 and cohort["goal_not_observed"] == 1
        assert cohort["completion_rate_bps"] == 6667 and cohort["time_to_first_goal"] is None
        observed = [json.loads(x.read_text(encoding="utf-8")) for x in a]
        fps = observed[0]["fps"]
        count = sum(event["type"] == "jump" for p in observed for f in p["frames"] for event in f["events"])
        assert list(cohort["requested_event_totals"]) == ["absent", "goal", "jump"]
        assert cohort["requested_event_totals"] == {"jump": count, "goal": 2, "absent": 0}
        assert cohort["recorded_time"] == {"min_ms": round(180_000/fps), "median_ms": round(200_000/fps),
                                            "mean_ms": round(200_000/fps), "max_ms": round(220_000/fps)}
        comparison = run(a, 0, consent, *(arg for path in b for arg in ("--variant", str(path))))
        assert comparison["mode"] == "cohort_comparison" and comparison["variant"]["completion_rate_bps"] == 10000
        assert comparison["variant_minus_baseline_completion_bps"] == 3333
        first_hit = next(i for i, f in enumerate(observed[0]["frames"], 1) if f["goal"])
        assert comparison["variant"]["time_to_first_goal"] == dict.fromkeys(
            ("min_ms", "median_ms", "mean_ms", "max_ms"), round(first_hit*1000/fps))
        assert run(a, 0, consent, "--variant", str(b[0]))["variant_minus_baseline_completion_bps"] is None
        assert run(a, 2, consent, "--variant", str(a[0]))["diagnostic"] == {
            "scope": "variant", "session": 1, "code": "MR_PLAYTEST_DUPLICATE"}
        for options, code in [
            (["--event", "raw/path"], "MR_PLAYTEST_POLICY"),
            (["--event", "goal", "--event", "goal"], "MR_PLAYTEST_POLICY"),
            (["--event", "goal"] * 33, "MR_PLAYTEST_LIMIT"),
        ]:
            assert run(a, 2, consent, *options)["diagnostic"]["code"] == code
        bad = temp / "bad_trace.json"
        observed[0]["frames"][0]["events"].append({"type": 17, "private_data": "never include"})
        bad.write_text(json.dumps(observed[0]), encoding="utf-8")
        assert run([*a[:2], bad], 2, consent) == {
            "version": 1, "ok": False, "diagnostic": {
                "scope": "baseline", "session": 3, "code": "MR_PLAYTEST_EVENT"}}
        bad.write_text('{"version":1,"version":1}', encoding="utf-8")
        assert run([bad], 2, consent)["diagnostic"]["code"] == "MR_PLAYTEST_JSON"
        print("Playtest metrics: six native captures; completion, timing, event counts, comparison, and privacy gates.")


if __name__ == "__main__":
    main()
