"""Deterministic, sample-addressed scheduling from authored times and native events."""
import hashlib
import re

from mossrail_document import Fault


CODE = "MR_AUDIO_AUTOMATION"
MAX_MS = 12_000
MAX_SOURCES = 64
MAX_EVENTS = 256
MAX_TICKS = 3600
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")


def need(condition, message):
    if not condition:
        raise Fault(CODE, message)


def integer(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def identifier(value):
    return type(value) is str and ID.fullmatch(value) is not None


def samples(milliseconds, rate):
    """Convert signed whole milliseconds, truncating symmetrically toward zero."""
    count = abs(milliseconds) * rate // 1000
    return -count if milliseconds < 0 else count


def event_positions(telemetry, wanted):
    if telemetry is None:
        return {}, None
    need(type(telemetry) is dict and type(telemetry.get("version")) is int and telemetry["version"] == 1
         and integer(telemetry.get("fps"), 1, 240) and integer(telemetry.get("frame_count"), 1, MAX_TICKS)
         and type(telemetry.get("frames")) is list and len(telemetry["frames"]) == telemetry["frame_count"],
         "Expected a complete version 1 native telemetry stream.")
    first = {}
    for index, row in enumerate(telemetry["frames"]):
        need(type(row) is dict and type(row.get("frame")) is int and row["frame"] == index
             and type(row.get("events")) is list and len(row["events"]) <= MAX_EVENTS,
             "Expected consecutive native audio telemetry frames.")
        for event in row["events"]:
            need(type(event) is dict and identifier(event.get("type")), "Invalid native event name.")
            if event["type"] in wanted:
                first.setdefault(event["type"], index)
    return first, telemetry["fps"]


def seeded_shift(seed, source, event, extent):
    if not extent:
        return 0
    stamp = f"mossrail-audio-jitter-v1\0{seed}\0{source}\0{event if event is not None else '-'}".encode("ascii")
    return int.from_bytes(hashlib.sha256(stamp).digest()[:8], "big") % (2 * extent + 1) - extent


def schedule(sources, telemetry, rate, frames):
    """Return renderable clips in authored order, never inventing event starts.

    Audio starts at the first observed event's frame (exact fps division at
    the sample rate), plus an optional offset and seed-specific whole-ms
    jitter. Negative onset is clamped to zero. Missing triggers and fully
    out-of-range onsets produce no scheduled row. Fades are clipped to the
    number of samples actually available to the source.
    """
    need(integer(rate, 8000, 96000) and integer(frames, 1, rate * MAX_MS // 1000),
         "Invalid bounded audio timeline sample rate or length.")
    need(type(sources) is list and len(sources) <= MAX_SOURCES, "Expected a bounded ordered audio source list.")
    wanted = {source["event"] for source in sources if type(source) is dict and identifier(source.get("event"))}
    positions, fps = event_positions(telemetry, wanted)
    output, seen = [], set()
    for source in sources:
        need(type(source) is dict and identifier(source.get("id")) and source["id"] not in seen,
             "Audio sources require unique bounded IDs.")
        key = source["id"]
        seen.add(key)
        event = source.get("event")
        need("event" not in source or identifier(event), "Expected a bounded native trigger name.")
        duration = source.get("duration_ms")
        offset = source.get("start_ms", 0)
        fade_in, fade_out = source.get("fade_in_ms", 0), source.get("fade_out_ms", 0)
        jitter_extent, seed = source.get("jitter_ms", 0), source.get("seed", 0)
        need(integer(duration, 1, MAX_MS) and integer(offset, 0, MAX_MS)
             and integer(fade_in, 0, MAX_MS) and integer(fade_out, 0, MAX_MS)
             and integer(jitter_extent, 0, MAX_MS) and integer(seed, -(2**63), 2**64 - 1),
             "Invalid source times, fades or deterministic jitter.")
        event_frame = None if event is None else positions.get(event)
        if event is not None and event_frame is None:
            continue
        event_sample = 0 if event_frame is None else event_frame * rate // fps
        jitter = samples(seeded_shift(seed, key, event_frame, jitter_extent), rate)
        requested = event_sample + samples(offset, rate)
        start = max(0, requested + jitter)
        available = max(0, min(frames - start, samples(duration, rate)))
        if available == 0:
            continue
        output.append({"source": key, "start": start, "samples": available,
                       "fade_in": min(available, samples(fade_in, rate)),
                       "fade_out": min(available, samples(fade_out, rate)),
                       "event_frame": event_frame, "jitter": start - requested})
    return output
