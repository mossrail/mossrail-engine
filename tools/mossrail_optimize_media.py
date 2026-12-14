"""Measure exact, lossless RGBA8 and PCM16LE compression on existing media."""
from array import array
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import struct
import sys
import wave
import zlib

from mossrail_document import Fault, Workspace

SCHEMA = "mossrail.optimize-media/v1"
MAX_SOURCE = 16 * 1024**2
MAX_RGBA = 16 * 1024**2
MAX_PCM = 8 * 1024**2
HEADER = struct.Struct(">4sBIII")
RGBA = b"MRX1"
PCM = b"MRA1"


def _require(ok, code="FORMAT"):
    if not ok:
        raise Fault("MR_OPT_MEDIA_" + code, "Unsupported or invalid optimized media payload.")


def _deflate(raw):
    return zlib.compress(raw, level=9)


def _inflate(payload, size):
    try:
        dec = zlib.decompressobj()
        raw = dec.decompress(payload, size + 1)
        _require(len(raw) == size and dec.eof and not dec.unused_data)
        return raw
    except zlib.error:
        raise Fault("MR_OPT_MEDIA_FORMAT", "Invalid compressed media data.") from None


def _packet(data, magic, max_raw):
    _require(isinstance(data, bytes) and HEADER.size < len(data) <= max_raw + 65536)
    kind, mode, n, m, rate = HEADER.unpack_from(data)
    _require(kind == magic and mode in (0, 1))
    return mode, n, m, rate, data[HEADER.size:]


def _encode(magic, n, m, raw, alternative, rate=0):
    options = (_deflate(raw), _deflate(alternative))
    mode = int(len(options[1]) < len(options[0]))
    return HEADER.pack(magic, mode, n, m, rate) + options[mode]


def _rgba_size(w, h):
    _require(type(w) is int and type(h) is int and 1 <= w <= 4096 and
             1 <= h <= 4096 and w * h * 4 <= MAX_RGBA, "LIMIT")
    return w * h * 4


def encode_rgba(raw, width, height):
    size = _rgba_size(width, height)
    _require(isinstance(raw, bytes) and len(raw) == size)
    planar = b"".join(raw[ch::4] for ch in range(4))
    return _encode(RGBA, width, height, raw, planar)


def decode_rgba(data):
    mode, width, height, rate, payload = _packet(data, RGBA, MAX_RGBA)
    _require(rate == 0)
    size = _rgba_size(width, height)
    raw = _inflate(payload, size)
    if mode:
        channels = bytearray(size)
        stride = width * height
        for ch in range(4):
            channels[ch::4] = raw[ch * stride:(ch + 1) * stride]
        raw = bytes(channels)
    return raw, width, height


def _pcm_size(channels, frames):
    _require(type(channels) is int and type(frames) is int and
             1 <= channels <= 8 and 1 <= frames <= MAX_PCM // (channels * 2), "LIMIT")
    return channels * frames * 2


def _words(raw):
    words = array("H")
    words.frombytes(raw)
    if sys.byteorder != "little":
        words.byteswap()
    return words


def _flat(words):
    if sys.byteorder != "little":
        words.byteswap()
    return words.tobytes()


def encode_pcm(raw, channels, frames, rate=48000):
    size = _pcm_size(channels, frames)
    _require(isinstance(raw, bytes) and len(raw) == size)
    _require(type(rate) is int and 8000 <= rate <= 192000)
    values = _words(raw)
    deltas = array("H")
    for channel in range(channels):
        previous = 0
        for index in range(channel, len(values), channels):
            value = values[index]
            deltas.append((value - previous) & 0xffff)
            previous = value
    delta_bytes = _flat(deltas)
    return _encode(PCM, channels, frames, raw, delta_bytes[::2] + delta_bytes[1::2], rate)


def decode_pcm(data):
    mode, channels, frames, rate, payload = _packet(data, PCM, MAX_PCM)
    _require(8000 <= rate <= 192000)
    size = _pcm_size(channels, frames)
    raw = _inflate(payload, size)
    if mode:
        packed = bytearray(size)
        packed[::2], packed[1::2] = raw[:size//2], raw[size//2:]
        deltas = _words(packed)
        values = array("H", [0]) * len(deltas)
        for channel in range(channels):
            previous = 0
            for i in range(frames):
                previous = (previous + deltas[channel * frames + i]) & 0xffff
                values[i * channels + channel] = previous
        raw = _flat(values)
    return raw, channels, frames, rate


def _texture(blob):
    try:
        from PIL import Image
    except ImportError:
        raise Fault("MR_OPT_MEDIA_DEPENDENCY", "Pillow required for PNG decoding.") from None
    _require(len(blob) >= 29 and blob.startswith(b"\x89PNG\r\n\x1a\n") and
             blob[12:16] == b"IHDR" and blob[24] in (1, 2, 4, 8))
    try:
        with Image.open(BytesIO(blob), formats=["PNG"]) as im:
            w, h = im.size
            _rgba_size(w, h)
            _require(not getattr(im, "is_animated", False))
            return im.convert("RGBA").tobytes(), w, h
    except Image.DecompressionBombError:
        raise Fault("MR_OPT_MEDIA_LIMIT", "Texture exceeds decoding limits.") from None
    except (OSError, SyntaxError, ValueError, EOFError):
        raise Fault("MR_OPT_MEDIA_FORMAT", "PNG could not be decoded.") from None


def _audio(blob):
    try:
        with wave.open(BytesIO(blob), "rb") as wav:
            channels, frames, rate = wav.getnchannels(), wav.getnframes(), wav.getframerate()
            _require(wav.getcomptype() == "NONE" and wav.getsampwidth() == 2 and 8000 <= rate <= 192000)
            size = _pcm_size(channels, frames)
            raw = wav.readframes(frames + 1)
            _require(len(raw) == size)
            return raw, channels, frames, rate
    except (wave.Error, EOFError, OSError, ValueError):
        raise Fault("MR_OPT_MEDIA_FORMAT", "WAV PCM16LE could not be decoded.") from None


def _metrics(source, raw, packet, decoded, codec):
    _require(decoded == raw, "ROUNDTRIP")
    out = len(packet)
    def savings(size):
        reduction = (size - out) * 1_000_000
        return (1 if reduction >= 0 else -1) * (abs(reduction) // size)
    return {"source_bytes": len(source), "raw_bytes": len(raw), "codec_bytes": out,
            "codec": codec, "exact_roundtrip": True, "source_sha256": sha256(source).hexdigest(),
            "raw_sha256": sha256(raw).hexdigest(), "decoded_sha256": sha256(decoded).hexdigest(),
            "codec_sha256": sha256(packet).hexdigest(), "savings_vs_raw_ppm": savings(len(raw)),
            "savings_vs_source_ppm": savings(len(source))}


def run(root, spec):
    if not isinstance(root, Workspace):
        with Workspace(root, Path(root) / "build/engine", read_only=True) as ws:
            return run(ws, spec)
    _require(type(spec) is dict and spec.keys() == {"texture", "audio"} and
             all(type(spec[k]) is str and spec[k].lower().endswith(ext)
                 for k, ext in (("texture", ".png"), ("audio", ".wav"))), "SPEC")
    png, _ = root.read(spec["texture"], MAX_SOURCE)
    wav, _ = root.read(spec["audio"], MAX_SOURCE)
    rgba, w, h = _texture(png)
    pixels = encode_rgba(rgba, w, h)
    decoded, dw, dh = decode_rgba(pixels)
    _require((w, h) == (dw, dh), "ROUNDTRIP")
    texture = _metrics(png, rgba, pixels, decoded, "zlib-planar-rgba8" if pixels[4] else "zlib-rgba8")
    del png, rgba, pixels, decoded
    pcm, channels, frames, rate = _audio(wav)
    sound = encode_pcm(pcm, channels, frames, rate)
    decoded, dc, df, dr = decode_pcm(sound)
    _require((channels, frames, rate) == (dc, df, dr), "ROUNDTRIP")
    audio = _metrics(wav, pcm, sound, decoded, "zlib-delta-planar-pcm16le" if sound[4] else "zlib-pcm16le")
    return {"schema": SCHEMA, "texture": {"width": w, "height": h, **texture},
            "audio": {"channels": channels, "frames": frames, "rate_hz": rate, **audio},
            "scope": "exact-rgba-and-pcm-not-container-metadata"}
