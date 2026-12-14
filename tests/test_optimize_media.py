#!/usr/bin/env python3
"""Lossless media packet regressions, with existing artwork and audio only."""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from mossrail_document import Fault
from mossrail_optimize_media import (HEADER, decode_pcm, decode_rgba, encode_pcm,
                                     encode_rgba, run)


class OptimizeMedia(unittest.TestCase):
    def test_existing_image_and_loop(self):
        report = run(ROOT, {"texture": "fixtures/workshop/courier-front.png",
                            "audio": "fixtures/workshop/bank-loop.wav"})
        self.assertEqual(report["schema"], "mossrail.optimize-media/v1")
        for key in ("texture", "audio"):
            stats = report[key]
            self.assertTrue(stats["exact_roundtrip"])
            self.assertEqual(stats["raw_sha256"], stats["decoded_sha256"])
            self.assertLess(stats["codec_bytes"], stats["source_bytes"])
            self.assertGreater(stats["savings_vs_source_ppm"], 0)
        self.assertEqual((report["texture"]["width"], report["texture"]["height"]), (36, 36))
        self.assertEqual(report["audio"]["frames"], 48000)

    def test_rgba_modes_and_alpha(self):
        varied = bytes(value for i in range(256) for value in (18, i, 32, i % 3))
        tiny = bytes([18, 29, 40, 0])
        for raw, w, h in ((varied, 16, 16), (tiny, 1, 1)):
            packet = encode_rgba(raw, w, h)
            self.assertEqual(decode_rgba(packet), (raw, w, h))
            self.assertEqual(packet, encode_rgba(raw, w, h))
        self.assertEqual(encode_rgba(varied, 16, 16)[4], 1)

    def test_stereo_signed_boundary_and_rate(self):
        frames = 256
        values = [s for i in range(frames)
                  for s in ((32760 + i + 32768) % 65536 - 32768, -3 * i)]
        raw = struct.pack(f"<{len(values)}h", *values)
        packet = encode_pcm(raw, 2, frames, 44100)
        self.assertEqual(packet[4], 1)
        self.assertEqual(decode_pcm(packet), (raw, 2, frames, 44100))

    def test_invalid_headers_trailing_and_checksums(self):
        packet = encode_rgba(bytes([7, 8, 9, 10]), 1, 1)
        kind, mode, _, _, rate = HEADER.unpack_from(packet)
        for bad in (packet + b"extra", packet[:-4], HEADER.pack(kind, mode, 0, 1, rate) + packet[HEADER.size:],
                    packet[:-1] + bytes((packet[-1] ^ 1,))):
            with self.assertRaises(Fault):
                decode_rgba(bad)
        with self.assertRaises(Fault):
            decode_pcm(packet)


if __name__ == "__main__":
    unittest.main()
