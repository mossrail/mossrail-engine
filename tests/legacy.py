"""Compare decoded content, sample bytes and the complete legacy telemetry."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

from PIL import Image, ImageSequence

GAMES = {"platformer": 120, "topdown-rpg": 192, "roguelike": 120}


def sha(content):
    return hashlib.sha256(content).hexdigest()


def artifact(path):
    with Image.open(path / "screenshot.png") as image:
        png = sha(image.convert("RGBA").tobytes())
        dimensions = list(image.size)
    with Image.open(path / "animation.gif") as image:
        gif = [sha(frame.convert("RGBA").tobytes()) for frame in ImageSequence.Iterator(image)]
    with wave.open(str(path / "audio.wav"), "rb") as sound:
        pcm = sha(sound.readframes(sound.getnframes()))
        assert sound.getframerate() == 48000 and sound.getnchannels() == 1 and sound.getsampwidth() == 2
    data = json.loads((path / "telemetry.json").read_text())
    assert len(gif) == 60 and data["frames"][-1]["goal"] and gif[-1] == png
    events = [[f["frame"], e] for f in data["frames"] for e in f["events"]]
    return dict(rgba=png, size=dimensions, gif=gif, pcm=pcm, frames=data["frame_count"],
                events=events, final=data["frames"][-1], state=sha(json.dumps(data, sort_keys=True).encode()))


def run(binary, references):
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        env = {k: v for k, v in os.environ.items() if k not in {"DISPLAY", "WAYLAND_DISPLAY", "PULSE_SERVER"}}

        def cli(*args):
            subprocess.run([binary, *map(str, args)], check=True, env=env, stdout=subprocess.DEVNULL)

        for game, frames in GAMES.items():
            project = root / game
            cli("--new", project, "--template", game)
            fixture = Path(__file__).parent / "fixtures" / f"{game}-input.json"
            cli("--validate", project, "--input", fixture)
            out = root / f"{game}-first"
            replay = root / f"{game}-second"
            for dest in (out, replay):
                cli("--project", project, "--frames", frames, "--input", fixture,
                    "--out", dest, "--scale", 4, "--capture", 60)
            first = artifact(out)
            assert first == artifact(replay), f"repeat diverged: {game}"
            headless = root / f"{game}-headless"
            cli("--project", project, "--frames", frames, "--input", fixture, "--out", headless, "--headless", 1)
            emitted = json.loads((headless / "telemetry.json").read_text())
            visual = json.loads((out / "telemetry.json").read_text())
            assert [f.name for f in headless.iterdir()] == ["telemetry.json"]
            assert emitted["visual_diagnostics"] is False
            for h, v in zip(emitted["frames"], visual["frames"], strict=True):
                assert h["warnings"] == []
                assert h == {**v, "warnings": []}, f"headless simulation diverged in {game}"
            if references is not None:
                for key, expected in references[game].items():
                    assert first[key] == expected, f"legacy changed: {game}/{key}"
            results[game] = first
    return results


if __name__ == "__main__":
    binary = str(Path(sys.argv[1]).resolve())
    fixture = Path(__file__).parent / "fixtures" / "legacy-1.0.json"
    print("Legacy PNG/GIF RGBA, WAV PCM, events and telemetry verified:",
          ", ".join(run(binary, json.loads(fixture.read_text()))))
