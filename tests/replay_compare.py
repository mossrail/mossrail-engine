"""Compare real native replay captures and representative telemetry regressions."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demos/portable/ronda-neon"
TOOL = ROOT / "tools/replay_compare.py"


def main():
    engine = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        def capture(name, replay, frames=200, capture_frames=1):
            output = temp / name
            subprocess.run([
                str(engine), "--project", str(DEMO), "--frames", str(frames), "--input", str(replay),
                "--out", str(output), "--scale", "1", "--capture", str(capture_frames)
            ], check=True, capture_output=True, timeout=20)
            return output / "telemetry.json"

        baseline = capture("baseline", DEMO/"input.json")
        repeated = capture("again", DEMO/"input.json", capture_frames=3)
        replay = temp / "changed-input.json"
        replay.write_text('{"events":[]}', encoding="utf-8")
        changed = capture("changed", replay)
        shorter = capture("shorter", DEMO/"input.json", frames=190)
        edited = temp / "edited.json"
        original = json.loads(baseline.read_bytes())

        def run(current, rc, *extra):
            out = subprocess.run([sys.executable, str(TOOL), "--baseline", str(baseline), "--current",
                                  str(current), *extra], capture_output=True, text=True, timeout=10)
            assert out.returncode == rc and not out.stderr, (out.returncode, out.stdout, out.stderr)
            assert len(out.stdout.splitlines()) == 1
            return json.loads(out.stdout)

        identical = run(repeated, 0)
        assert identical["baseline_ticks"] == identical["current_ticks"] == 200
        assert identical["difference_count"] == 0 and identical["first_difference"] is None
        divergence = run(changed, 1, "--max-ticks", "2")
        assert divergence == run(changed, 1, "--max-ticks", "2")
        assert divergence["first_difference"]["tick"] == 0
        assert divergence["different_ticks"] > 2 and len(divergence["ticks"]) == 2
        assert divergence["omitted_ticks"] == divergence["different_ticks"] - 2
        assert sum(x["count"] for x in divergence["fields"]) == divergence["difference_count"]
        missing = run(shorter, 1)
        assert missing["first_difference"]["tick"] == 190
        assert missing["first_difference"]["code"] == "MR_REPLAY_REMOVED"
        assert missing["difference_count"] == missing["different_ticks"] == 10

        def write(text):
            edited.write_text(text, encoding="utf-8")

        def export():
            write(json.dumps(original))

        frames = original["frames"]
        for f in frames:
            f["entities"].reverse()
        export()
        assert run(edited, 0)["difference_count"] == 0  # entity identity, not serialization order
        player = next(x for x in frames[4]["entities"] if x["id"] == "player")
        old = player["pivot"][0]
        player["pivot"][0] += 2
        export()
        first = run(edited, 1)["first_difference"]
        assert first == {"tick": 4, "path": ["entities", "player", "pivot", 0], "code": "MR_REPLAY_VALUE",
                         "baseline": {"type": "number", "value": str(old)},
                         "current": {"type": "number", "value": str(old + 2)}}
        flag = ["--tolerance", '["entities","player","pivot",0]=2']
        assert run(edited, 0, *flag)["tolerated_differences"] == 1
        assert run(edited, 1, "--tolerance", '["entities","player","pivot",0]=1.999999999999999999999999999')["difference_count"] == 1
        assert run(edited, 2, "--tolerance", '["entities","typo","pivot",0]=2')["diagnostic"]["code"] == "MR_REPLAY_POLICY"
        assert run(edited, 2, *flag, *flag)["diagnostic"]["code"] == "MR_REPLAY_POLICY"
        player["pivot"][0] = True
        export()
        assert run(edited, 1, *flag)["first_difference"]["code"] == "MR_REPLAY_TYPE"
        player["pivot"][0] = old

        tick = next(f for f in frames if f["events"])
        tick["events"].insert(0, {"type": "injected", "foreign_key": "test"})
        export()
        event_report = run(edited, 1)
        assert event_report["first_difference"]["path"] == ["events", 0, "foreign_key"]
        assert event_report["difference_count"] >= 2  # insertion and order divergence
        tick["events"].pop(0)
        original["seed"] += 1
        export()
        meta = run(edited, 1)
        assert meta["first_difference"]["tick"] is None and meta["first_difference"]["path"] == ["seed"]
        assert meta["metadata_differences"] == 1
        frames[1]["frame"] = 0
        export()
        assert run(edited, 2)["diagnostic"]["code"] == "MR_REPLAY_TRACE"
        for invalid, code in [('{"frames":[],"frames":[]}', "MR_REPLAY_JSON"),
                              ('{"version":NaN}', "MR_REPLAY_JSON"),
                              ('{"version":1e999999999999999999999999999999}', "MR_REPLAY_LIMIT"),
                              ('{"version":2}', "MR_REPLAY_VERSION"),
                              ('[' * 30 + '0' + ']' * 30, "MR_REPLAY_LIMIT")]:
            write(invalid)
            diagnostic = run(edited, 2)["diagnostic"]
            assert (diagnostic["code"], diagnostic["source"]) == (code, "current"), diagnostic
        print("Replay compare: four native captures, exact and noisy traces, field grouping, ordered events, limits.")


if __name__ == "__main__":
    main()
