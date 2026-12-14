"""Offline English guide audio and Segment timings from the same Flite utterance."""

import base64
import ctypes as c
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import wave

_TEXT = re.compile(r"[A-Za-z0-9 ,.!?;:'-]{1,240}\Z")
_PHONE = re.compile(r"[A-Za-z0-9_+-]{1,16}\Z")
_MAX_WAV = 2 * 1024 * 1024


def _safe_text(text):
    return (type(text) is str and _TEXT.fullmatch(text) is not None and
            re.search("[A-Za-z]", text) is not None)


def _bind(lib, name, result, *arguments):
    method = getattr(lib, name)
    method.restype = result
    method.argtypes = arguments
    return method


def _native(text):
    core = c.CDLL("libflite.so.1", mode=c.RTLD_GLOBAL)
    voice_lib = c.CDLL("libflite_cmu_us_slt.so.1")
    ptr, string = c.c_void_p, c.c_char_p
    init = _bind(core, "flite_init", c.c_int)
    register = _bind(voice_lib, "register_cmu_us_slt", ptr, string)
    synth = _bind(core, "flite_synth_text", ptr, string, ptr)
    relation = _bind(core, "utt_relation", ptr, ptr, string)
    head = _bind(core, "relation_head", ptr, ptr)
    next_item = _bind(core, "item_next", ptr, ptr)
    phone_name = _bind(core, "item_feat_string", string, ptr, string)
    phone_end = _bind(core, "item_feat_float", c.c_float, ptr, string)
    get_wave = _bind(core, "utt_wave", ptr, ptr)
    save_wave = _bind(core, "cst_wave_save_riff", c.c_int, ptr, string)
    delete = _bind(core, "delete_utterance", None, ptr)
    init()
    voice = register(None)
    if not voice:
        raise RuntimeError("Unavailable local voice")
    utterance = synth(text.encode("ascii"), voice)
    if not utterance:
        raise RuntimeError("No synthesized utterance")
    try:
        segment = relation(utterance, b"Segment")
        audio = get_wave(utterance)
        if not segment or not audio:
            raise RuntimeError("Utterance does not contain both audio and segments")
        rows = []
        item = head(segment)
        addresses = set()
        last = 0.0
        while item:
            if item in addresses or len(rows) >= 512:
                raise RuntimeError("Unbounded Segment relation")
            addresses.add(item)
            raw = phone_name(item, b"name")
            phone = raw.decode("ascii") if raw else ""
            end = float(phone_end(item, b"end"))
            if not _PHONE.fullmatch(phone) or not math.isfinite(end) or not last < end <= 30:
                raise RuntimeError("Invalid phone name or Segment end time")
            rows.append([phone, end])
            last = end
            item = next_item(item)
        if not rows:
            raise RuntimeError("Empty Segment relation")
        with tempfile.TemporaryDirectory(prefix="mossrail-flite-") as tmp:
            output = Path(tmp) / "utterance.wav"
            save_wave(audio, os.fsencode(output))
            with output.open("rb") as source:
                wav = source.read(_MAX_WAV + 1)
            if len(wav) > _MAX_WAV:
                raise RuntimeError("Wave exceeds the output bound")
    finally:
        delete(utterance)
    return {"wave": base64.b64encode(wav).decode("ascii"), "segments": rows}


def _worker():
    import resource

    # The helper is a disposable native process. Disable core files, limit its
    # CPU and file output, and accept only the bounded in-memory English line.
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CPU, (4, 5))
    resource.setrlimit(resource.RLIMIT_FSIZE, (_MAX_WAV, _MAX_WAV))
    line = sys.stdin.buffer.read(300).decode("ascii")
    if not _safe_text(line):
        return 2
    try:
        result = _native(line)
    except (OSError, RuntimeError, ValueError):
        return 3
    sys.stdout.write(json.dumps(result, allow_nan=False, separators=(",", ":")))
    return 0


def synthesize(text):
    """Return (mono PCM16 WAV bytes, sample-aligned Segment timing receipt)."""
    from mossrail_document import fail

    if not _safe_text(text):
        fail("MR_STUDIO_FLITE", "Expected one bounded English guide line without markup.")
    try:
        run = subprocess.run(
            [sys.executable, "-I", str(Path(__file__).resolve()), "--worker"],
            input=text.encode("ascii"), capture_output=True, check=False, timeout=8)
        if run.returncode or len(run.stdout) > 3_000_000:
            raise ValueError("Local Flite did not produce a bounded Wave/Segment witness.")
        body = json.loads(run.stdout)
        wav = base64.b64decode(body["wave"], validate=True)
        with wave.open(io.BytesIO(wav), "rb") as stream:
            rate, count = stream.getframerate(), stream.getnframes()
            pcm = stream.readframes(count)
            if (stream.getcomptype() != "NONE" or stream.getnchannels() != 1
                    or stream.getsampwidth() != 2 or not 8000 <= rate <= 48000
                    or not 0 < count <= rate*30 or len(pcm) != count*2
                    or not any(pcm) or len(wav) > _MAX_WAV):
                raise ValueError("Invalid measured PCM wave.")
        segments = []
        last = 0
        for phone, end in body["segments"]:
            end_sample = math.floor(end * rate + 0.5)
            # The Flite Segment clock and PCM use separate float/int domains;
            # tolerate no more than 3 ms of overhang at the final sample.
            if end_sample > count:
                if end_sample - count > math.ceil(rate * 0.003):
                    raise ValueError("Segment extends materially beyond the audio.")
                end_sample = count
            if end_sample <= last or not _PHONE.fullmatch(phone):
                raise ValueError("Invalid sample-aligned Segment timing.")
            segments.append({"phoneme": phone, "start_ms": last*1000/rate,
                             "end_ms": end_sample*1000/rate, "start_sample": last,
                             "end_sample": end_sample, "flite_end_seconds": end})
            last = end_sample
        if not segments or len(segments) > 512:
            raise ValueError("Missing or unbounded Segment timing.")
    except (subprocess.SubprocessError, OSError, ValueError, TypeError, KeyError, wave.Error, EOFError):
        fail("MR_STUDIO_FLITE", "Local Flite could not produce coherent audio and phoneme timing.")
    return wav, {
        "engine": "Flite", "voice": "cmu_us_slt", "language": "en-US", "rate": rate,
        "frames": count, "duration_ms": count*1000/rate, "segments": segments,
        "timing_source": "same-utterance-Segment", "trailing_samples": count-last,
        "wav_sha256": hashlib.sha256(wav).hexdigest(),
    }


if __name__ == "__main__" and sys.argv[1:] == ["--worker"]:
    raise SystemExit(_worker())
