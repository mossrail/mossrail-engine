#!/usr/bin/env python3
"""Pinned, lazy PCM plus deterministic technical oscillator regression fixtures."""
from hashlib import sha256
import math
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import wave
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from mossrail_audio_stage import AudioBank, CACHE_CHUNKS, CHUNK_FRAMES, HASH_BLOCK
from mossrail_document import Fault
import mossrail_audio_stage as stage


class AudioStage(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory(prefix="mossrail-audio-stage-")))
        self.path=self.root/"pcm.wav"

    def wav(self,frames,*,channels=1,rate=22050,format=2):
        with wave.open(str(self.path),"wb") as stream:
            stream.setparams((channels,format,rate,0,"NONE","not compressed"))
            stream.writeframes(frames)
        return {"kind":"wav","path":self.path.name,"sha256":sha256(self.path.read_bytes()).hexdigest()}

    def test_stereo_pcm16_resampling_inputs_are_exact_and_unmodified(self):
        source=self.wav(struct.pack("<hhhhhh",-32768,0,0,32767,32767,32767),channels=2)
        content=self.path.read_bytes()
        with AudioBank(self.root,48000) as bank:
            voice=bank.open_voice(source)
            self.assertEqual((voice.rate,voice.length),(22050,3))
            self.assertEqual(voice.stats()["chunks_read"],0)
            self.assertEqual(voice.sample(0),-.5)
            self.assertEqual(voice.sample(1),32767/65536)
            self.assertAlmostEqual(voice.sample(0.5),(-.5+32767/65536)*.5)
            self.assertEqual(voice.sample(2.9),32767/32768)
            self.assertEqual(voice.sample(-1),0)
            self.assertEqual(voice.sample(3),0)
            ob=voice.stats()
            self.assertEqual((ob["channels"],ob["sha256"],ob["verified_bytes"]),
                             (2,source["sha256"],len(content)))
            self.assertEqual((ob["chunks_read"],ob["cached_chunks"]),(1,1))
            self.assertGreater(ob["chunk_hits"],0)
        self.assertEqual(self.path.read_bytes(),content)
        with self.assertRaises(Fault):
            voice.sample(0)

    def test_lru_keeps_bounded_chunks_without_full_file_read(self):
        frame_count=CHUNK_FRAMES*(CACHE_CHUNKS+14)
        # Large enough to force more than one authenticated read; PCM is
        # generated as a technical test fixture only.
        frames=struct.pack("<"+"h"*frame_count,*[100 if i%2 else -100 for i in range(frame_count)])
        source=self.wav(frames)
        original=stage.os.pread
        reads=[]
        def tracked(fd,count,offset):
            reads.append((count,offset))
            return original(fd,count,offset)
        with patch.object(stage.os,"pread",tracked), AudioBank(self.root,48000) as bank:
            voice=bank.open_voice(source)
            self.assertEqual(voice.stats()["chunks_read"],0)
            for chunk in range(CACHE_CHUNKS+2):
                self.assertEqual(voice.sample(chunk*CHUNK_FRAMES),-100/32768)
            self.assertEqual(voice.stats()["cached_chunks"],CACHE_CHUNKS)
            self.assertEqual(voice.stats()["chunks_read"],CACHE_CHUNKS+2)
            self.assertEqual(voice.sample(0),-100/32768)
            self.assertEqual(voice.stats()["chunks_read"],CACHE_CHUNKS+3)
        self.assertEqual(max(count for count,_ in reads),HASH_BLOCK)
        self.assertGreater(len(reads),CACHE_CHUNKS+3)

    def test_oscillator_and_noise_are_deterministic_and_independent_of_read_order(self):
        with AudioBank(self.root,48000) as bank:
            tones=[bank.open_voice({"kind":"tone","wave":wave,"frequency":3000,"duration_ms":500,"seed":12})
                   for wave in ("sine","square","triangle","noise")]
            self.assertTrue(all((tone.rate,tone.length)==(48000,24000) for tone in tones))
            sine,square,triangle,noise=tones
            self.assertAlmostEqual(sine.sample(4),1)
            self.assertAlmostEqual(sine.sample(12),-1)
            self.assertEqual((square.sample(4),square.sample(12)),(1,-1))
            self.assertEqual((triangle.sample(0),triangle.sample(4),triangle.sample(8)),(-1,0,1))
            a=noise.sample(9.3)
            noise.sample(20)
            self.assertEqual(a,noise.sample(9.3))
            other=bank.open_voice({"kind":"tone","wave":"noise","duration_ms":500,"seed":13})
            self.assertNotEqual(a,other.sample(9.3))
            self.assertFalse(noise.stats()["verified_bytes"])
            with self.assertRaises(Fault):
                sine.sample(math.nan)

    def test_wrong_pin_unsupported_format_symlink_and_changed_file_fail_closed(self):
        source=self.wav(struct.pack("<hh",0,200))
        (self.root/"alias.wav").symlink_to(self.path)
        with AudioBank(self.root,48000) as bank:
            for invalid in ({**source,"sha256":"0"*64},{**source,"path":"alias.wav"},
                            {**source,"path":"../pcm.wav"}):
                with self.assertRaises(Fault) as denied:
                    bank.open_voice(invalid)
                self.assertEqual(denied.exception.data["code"],"MR_AUDIO_MEDIA")
        bad=self.wav(b"\x80\x80",format=1)
        with AudioBank(self.root,48000) as bank,self.assertRaises(Fault):
            bank.open_voice(bad)
        source=self.wav(struct.pack("<hh",0,200))
        with self.assertRaises(Fault), AudioBank(self.root,48000) as bank:
            voice=bank.open_voice(source)
            with self.path.open("r+b") as output:
                output.seek(-2,2)
                output.write(b"\x01\x02")
            with self.assertRaises(Fault):
                voice.stats()
            # The close boundary independently rejects changed storage.
        self.assertEqual(self.path.read_bytes()[-2:],b"\x01\x02")


if __name__=="__main__":
    unittest.main()
