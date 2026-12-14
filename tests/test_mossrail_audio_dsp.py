"""Analytical filters, actual native animation synchronization and PCM voice."""
from pathlib import Path
import hashlib
import json
import math
import subprocess
import sys
import tempfile
import unittest
import wave

ROOT=Path(__file__).resolve().parents[1]
ENGINE=Path(sys.argv.pop(1)).resolve() if len(sys.argv)>1 else ROOT/"build/engine"
sys.path.insert(0,str(ROOT/"tools"))
from mossrail_audio_dsp import process
from mossrail_document import Fault

R=8000

def tone(hz,n=2400):
    return [(math.sin(math.tau*hz*i/R),0.) for i in range(n)]

def rms(rows):
    return math.sqrt(sum(l*l for l,_ in rows[400:])/len(rows[400:]))

class AudioDSP(unittest.TestCase):
    def test_echo_feedback_reverb_chorus(self):
        impulse=[(1.,-.5)]+[(0.,0.)]*639
        for kind in ("delay","echo"):
            fx={"type":kind,"ms":10,"feedback":.5,"wet":1}
            y=process(impulse,[fx],R)
            self.assertEqual([y[i] for i in (0,80,160,240)],[(0.,0.),(1.,-.5),(.5,-.25),(.25,-.125)])
        rv=process(impulse,[{"type":"reverb","decay":.5,"wet":1}],R)
        self.assertAlmostEqual(rv[184][0],1/3)
        self.assertAlmostEqual(rv[368][0],1/6)
        fx={"type":"chorus","ms":10,"depth_ms":4,"hz":5,"wet":1}
        y=process(impulse,[fx],R)
        self.assertEqual(y,process(impulse,[fx],R))
        self.assertNotEqual([i for i,(l,_) in enumerate(y) if l],[i for i,(_,r) in enumerate(y) if r])

    def test_filters_dynamics_and_limiter(self):
        lo,hi=tone(100),tone(2500)
        lp={"type":"lowpass","hz":500};hp={"type":"highpass","hz":500}
        self.assertGreater(rms(process(lo,[lp],R)),10*rms(process(hi,[lp],R)))
        self.assertGreater(rms(process(hi,[hp],R)),10*rms(process(lo,[hp],R)))
        eq={"type":"eq","hz":500,"q":2,"db":12}
        self.assertGreater(rms(process(tone(500),[eq],R)),3*rms(tone(500)))
        fx={"threshold":.3,"ratio":8,"attack_ms":2,"release_ms":10}
        source=[(.2,.1)]*2400;side=[(0.,0.)]*400+[(1.,0.)]*800+[(0.,0.)]*1200
        y=process(source,[{"type":"ducking",**fx}],R,side)
        self.assertLess(y[1000][0],.1)
        self.assertAlmostEqual(y[-1][0],.2,places=6)
        self.assertEqual(process([(2.,-1.)],[{"type":"limiter","ceiling":.5}],R),[(.5,-.25)])
        self.assertLess(process([(1.,.5)]*800,[{"type":"compressor",**fx}],R)[-1][0],.5)
        actual=process([(.25,-.25)],[{"type":"distortion","drive":4,"wet":1}],R)
        self.assertEqual(actual,[(math.tanh(1),-math.tanh(1))])
        with self.assertRaises(Fault):process(source,[{"type":"ducking",**fx}],R)
        with self.assertRaises(Fault):process(source,[{"type":"lowpass","hz":4000}],R)

    def test_real_native_animation_cue_triggers_synthetic_voice_pcm(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)
            animation=subprocess.run([ENGINE,"animation-2d","sample",
                         ROOT/"fixtures/animation2d/harpia.json","--rig",ROOT/"demos/studio/harpia-mesh.rig.json"],
                         cwd=ROOT,capture_output=True,timeout=20,check=True)
            anim=p/"anim.json";anim.write_bytes(animation.stdout)
            voice=p/"guide.wav"
            subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-f","lavfi",
                            "-i","flite=text=Follow the lights:voice=slt","-acodec","pcm_s16le",voice],
                            capture_output=True,timeout=20,check=True)
            score=p/"score.json"
            score.write_text(json.dumps({
                "version":1,"rate":48000,"duration_ms":1100,
                "listener":{"position":[0,0,0],"velocity":[0,0,0],"yaw":0},"obstacles":[],"master":[],
                "buses":[{"id":"voice","gain":1,"effects":[]}],
                "sources":[{"id":"guide","kind":"wav","bus":"voice","path":"guide.wav",
                            "sha256":hashlib.sha256(voice.read_bytes()).hexdigest(),"duration_ms":900,
                            "start_ms":75,"event":"animation.harpia-contact","gain":.6}]
            }))
            out=p/"out"
            cli=subprocess.run([sys.executable,ROOT/"tools/mossrail_audio_mix.py","--score",score,
                                "--media-root",p,"--animation",anim,"--out",out],cwd=ROOT,
                                capture_output=True,timeout=20)
            self.assertEqual(cli.returncode,0,cli.stderr.decode())
            seen=json.loads(cli.stdout)["sources"][0]
            self.assertEqual((seen["event_frame"],seen["start"],seen["voice"]["rate"]),(0,3600,16000))
            with wave.open(str(out/"audio.wav")) as wav:
                pcm=wav.readframes(wav.getnframes())
            self.assertFalse(any(pcm[:3600*4]))
            self.assertTrue(any(pcm[3600*4:48000*4]))


if __name__=="__main__":unittest.main()
