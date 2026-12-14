"""Bounded local PCM16 mixing for deterministic cinematic timelines."""
from array import array
import hashlib
from io import BytesIO
from pathlib import Path
import struct
import sys
import wave

from asset_inventory import InventoryError, project_root
from mossrail_document import Fault, write_new


CODE = "MR_CINEMA_AUDIO"
RATE = 24_000
MAX_MS = 10_000
MAX_CLIPS = 16
MAX_WAV = 2 * 1024 * 1024
FILENAME = "audio.wav"
CLIP_FIELDS = {"path", "offset_ms", "gain_pct"}


def require(ok, message):
    if not ok:
        raise Fault(CODE, message)


def integer(value, lower, upper):
    return type(value) is int and lower <= value <= upper


def split_sample(numerator, denominator):
    """Truncate both negative and positive integer ratios toward zero."""
    return numerator // denominator if numerator >= 0 else -((-numerator) // denominator)


def pcm_clip(workspace, path):
    try:
        raw = workspace.read(path, MAX_WAV)[0]
        with wave.open(BytesIO(raw), "rb") as wav:
            channels, source_rate, frames = wav.getnchannels(), wav.getframerate(), wav.getnframes()
            require(channels in (1, 2) and 8_000 <= source_rate <= 96_000 and frames > 0
                    and wav.getsampwidth() == 2 and wav.getcomptype() == "NONE",
                    "Expected non-empty mono or stereo PCM16 WAV at 8–96 kHz.")
            require(frames * channels * 2 <= min(MAX_WAV, len(raw)),
                    "WAV frame count exceeds its input budget.")
            data = wav.readframes(frames)
            require(len(data) == frames * channels * 2, "WAV samples are incomplete.")
    except (Fault, wave.Error, EOFError, OSError, ValueError, TypeError, struct.error) as exc:
        raise Fault(CODE, "Cannot read a bounded local PCM16 WAV clip.") from exc
    samples = array("h")
    samples.frombytes(data)
    if sys.byteorder != "little":
        samples.byteswap()
    return samples, source_rate, channels, frames


def mix(workspace, shots, timeline, out):
    """Mix only selected shots; clips are truncated at their shot boundary."""
    require(type(timeline) is dict and type(shots) is dict
            and integer(timeline.get("duration_ms"), 1, MAX_MS)
            and type(timeline.get("shots")) is list and 1 <= len(timeline["shots"]) <= 128
            and type(timeline.get("frames")) is list and 1 <= len(timeline["frames"]) <= 48,
            "Expected a selected cinematic timeline of at most 10 seconds.")
    duration_ms = timeline["duration_ms"]
    duration_samples = duration_ms * RATE // 1000
    track = array("i", [0]) * duration_samples
    clip_count = 0
    next_start = 0
    for shot_row in timeline["shots"]:
        require(type(shot_row) is dict and type(shot_row.get("id")) is str and shot_row["id"] in shots
                and type(shots[shot_row["id"]]) is dict
                and integer(shot_row.get("start_ms"), 0, duration_ms - 1)
                and shot_row["start_ms"] == next_start,
                "Selected audio shots must have contiguous valid timeline anchors.")
        shot = shots[shot_row["id"]]
        start_ms, span = shot_row["start_ms"], shot.get("duration_ms")
        require(integer(span, 1, duration_ms - start_ms), "Invalid selected audio shot duration.")
        next_start = start_ms + span
        declarations = shot.get("audio", [])
        require(type(declarations) is list and clip_count + len(declarations) <= MAX_CLIPS,
                "Cinematic exceeds its 16-clip audio budget.")
        for clip in declarations:
            require(type(clip) is dict and clip.keys() == CLIP_FIELDS and type(clip["path"]) is str
                    and clip["path"].lower().endswith(".wav")
                    and integer(clip["offset_ms"], 0, span - 1) and integer(clip["gain_pct"], 0, 200),
                    "Invalid WAV cue path, shot-relative offset or gain.")
            clip_count += 1
            pcm, rate, channels, frames = pcm_clip(workspace, clip["path"])
            first = (start_ms + clip["offset_ms"]) * RATE // 1000
            boundary = next_start * RATE // 1000
            resampled = min(boundary - first, (frames * RATE + rate - 1) // rate)
            for index in range(resampled):
                source = min(frames - 1, (index * rate + RATE // 2) // RATE) * channels
                value = pcm[source] if channels == 1 else split_sample(pcm[source] + pcm[source + 1], 2)
                track[first + index] += split_sample(value * clip["gain_pct"], 100)
    require(next_start == duration_ms, "Selected shot audio does not cover the declared timeline.")

    clipped = sum(sample < -32768 or sample > 32767 for sample in track)
    pcm = array("h", (max(-32768, min(32767, sample)) for sample in track))
    cues = []
    frame_rows = timeline["frames"]
    for index, frame in enumerate(frame_rows):
        require(type(frame) is dict and type(frame.get("index")) is int and frame["index"] == index
                and integer(frame.get("time_ms"), 0, duration_ms - 1),
                "Invalid cinematic audio frame sample.")
        end_ms = (frame_rows[index + 1].get("time_ms") if index + 1 < len(frame_rows)
                  and type(frame_rows[index + 1]) is dict else duration_ms)
        require(integer(end_ms, frame["time_ms"] + 1, duration_ms), "Audio frame samples must increase strictly.")
        first = frame["time_ms"] * RATE // 1000
        last = end_ms * RATE // 1000
        peak = max(map(abs, pcm[first:last]), default=0)
        cues.append({"index": index, "amplitude_ppm": peak * 1_000_000 // 32768})

    if sys.byteorder != "little":
        pcm.byteswap()
    encoded = BytesIO()
    try:
        with wave.open(encoded, "wb") as wav:
            wav.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
            wav.writeframes(pcm.tobytes())
        raw_output = encoded.getvalue()
        with project_root(Path(out)) as output:
            write_new(output, FILENAME, raw_output, mode=0o600)
    except (InventoryError, wave.Error, ValueError, TypeError, OSError) as exc:
        raise Fault(CODE, "Cannot publish cinematic WAV in the selected local stage.") from exc
    return {"file": FILENAME, "sha256": hashlib.sha256(raw_output).hexdigest(), "bytes": len(raw_output),
            "sample_rate": RATE, "channels": 1, "pcm_samples": duration_samples,
            "duration_ms": duration_ms, "clip_count": clip_count, "clipped_samples": clipped, "cues": cues}
