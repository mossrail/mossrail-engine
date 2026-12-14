"""Loot Monte Carlo contract and the real engine's first assigned pickup."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/loot_balance.py"


def main():
    engine = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        temp = Path(tmp)
        project = temp / "rogue"
        subprocess.run([str(engine), "--new", str(project), "--template", "roguelike"],
                       check=True, capture_output=True, timeout=20)
        loot = project / "loot.json"
        def run(path, rc=0, seed=73, draws=200_000, first=8, colors=32):
            cmd = [sys.executable, str(TOOL), "--table", str(path), "--project-seed", str(seed),
                   "--draws", str(draws), "--first", str(first), "--palette-size", str(colors)]
            res = subprocess.run(cmd, text=True, capture_output=True, timeout=10)
            assert res.returncode == rc and not res.stderr, (res.returncode, res.stdout, res.stderr)
            assert len(res.stdout.splitlines()) == 1
            return res.stdout, json.loads(res.stdout)

        text, report = run(loot)
        assert run(loot)[0] == text
        assert report["table_sha256"] == hashlib.sha256(loot.read_bytes()).hexdigest()
        assert [x["observed"] for x in report["items"]] == [119781, 60133, 20086]
        assert [x["ideal_probability"] for x in report["items"]] == [[6, 10], [3, 10], [1, 10]]
        assert [x["engine_probability"] for x in report["items"]] == [
            [2576980379, 4294967295], [1288490187, 4294967295], [429496729, 4294967295]]
        assert sum(x["engine_probability"][0] for x in report["items"]) == 4294967295
        assert report["first_picks"] == ["ember", "ember", "ember", "ember", "jade", "ember", "jade", "ember"]
        assert abs(report["total_variation_ppb"] - 1_095_000) <= 1
        assert run(loot, seed=0x991B, draws=8)[1]["first_picks"] == run(
            loot, seed=0x991A, draws=8)[1]["first_picks"]  # constructor's zero remap

        replay = project / "input.json"
        ticks = 2 + max(evt["frame"] for evt in json.loads(replay.read_bytes())["events"])
        out = temp / "capture"
        subprocess.run([str(engine), "--project", str(project), "--input", str(replay), "--frames",
                        str(ticks), "--out", str(out), "--headless", "1"],
                       check=True, capture_output=True, timeout=20)
        trace = json.loads((out / "telemetry.json").read_bytes())
        first_item = next(event["item"] for tick in trace["frames"] for event in tick["events"]
                          if event["type"] == "coin")
        assert first_item == report["first_picks"][0]
        single = temp / "single.json"
        single.write_text('[{"id":"exclusive","weight":1000,"color":15}]', encoding="utf-8")
        assert run(single, colors=16, draws=9)[1]["items"] == [
            {"id": "exclusive", "weight": 1000, "ideal_probability": [1000, 1000],
             "engine_probability": [4294967295, 4294967295], "observed": 9, "error_ppb": 0}]

        for raw, code in [
            ('[]', "MR_LOOT_TABLE"), ('[{"id":"x","weight":0,"color":0}]', "MR_LOOT_WEIGHT"),
            ('[{"id":"x","weight":true,"color":0}]', "MR_LOOT_WEIGHT"),
            ('[{"id":"x","weight":1.0,"color":0}]', "MR_LOOT_JSON"),
            ('[{"id":"x","weight":1,"color":32}]', "MR_LOOT_COLOR"),
            ('[{"id":"x","id":"x","weight":1,"color":0}]', "MR_LOOT_JSON"),
            ('[{"id":"x","weight":1,"color":0},{"id":"x","weight":1,"color":0}]', "MR_LOOT_ID"),
            ('[{"id":"🦊","weight":1,"color":0,"unknown":null}]', "MR_LOOT_ROW"),
            ('[{"id":"\\ud800","weight":1,"color":0}]', "MR_LOOT_ID"),
            (' ' * 32769, "MR_LOOT_LIMIT")]:
            single.write_text(raw, encoding="utf-8")
            assert run(single, 2)[1]["diagnostic"]["code"] == code
        assert run(loot, 2, draws=1_000_001)[1]["diagnostic"]["code"] == "MR_LOOT_POLICY"
        print("Loot balance: native roguelike table and real pickup, 200000 deterministic draws, exact modulo odds and invalid tables.")


if __name__ == "__main__":
    main()
