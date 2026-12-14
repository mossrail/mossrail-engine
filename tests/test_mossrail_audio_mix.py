"""Production audio mix CLI against actual Ronda Neon native telemetry and PCM."""

from array import array
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave

ROOT=Path(__file__).resolve().parents[1]
ENGINE=Path(sys.argv.pop(1)).resolve() if len(sys.argv)>1 else ROOT/"build/engine"
CLI=ROOT/"tools/mossrail_audio_mix.py"
SCORE=ROOT/"fixtures/audio-mix/score.json"
WAV=ROOT/"fixtures/workshop/bank-loop.wav"
PROJECT=ROOT/"demos/portable/ronda-neon"
RATE=48000


def read(path):
    return json.loads(path.read_bytes())


def write(path,doc):
    path.write_text(json.dumps(doc),encoding="utf8")
    return path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stereo(path):
    with wave.open(str(path),"rb") as stream:
        pcm=array("h")
        pcm.frombytes(stream.readframes(stream.getnframes()))
        if sys.byteorder!="little":
            pcm.byteswap()
        return stream.getparams(),pcm


def rms(values):
    return math.sqrt(sum(float(v)*v for v in values)/len(values))


class OfflineAudioMix(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.media=self.root/"media"
        self.media.mkdir()
        self.bank=self.media/WAV.name
        shutil.copyfile(WAV,self.bank)
        self.source={p:sha(p) for p in (SCORE,WAV,PROJECT/"project.json",PROJECT/"input.json")}

    def telemetry(self):
        target=self.root/"native"
        run=subprocess.run([ENGINE,"--project",PROJECT/"project.json","--input",PROJECT/"input.json",
                            "--frames","200","--headless","1","--out",target],
                           cwd=self.root,stdin=subprocess.DEVNULL,capture_output=True,timeout=20)
        self.assertEqual(0,run.returncode,(run.stdout,run.stderr))
        return target/"telemetry.json"

    def mix(self,name,*,score=SCORE,telemetry=None,code=0):
        dest=self.root/name
        request=[sys.executable,CLI,"--score",score,"--media-root",self.media,"--out",dest]
        if telemetry is not None:
            request+=["--telemetry",telemetry]
        media_pin=sha(self.bank)
        proc=subprocess.run(request,cwd=self.root,stdin=subprocess.DEVNULL,capture_output=True,timeout=45)
        self.assertEqual(self.source,{p:sha(p) for p in self.source})
        self.assertEqual(media_pin,sha(self.bank))
        self.assertEqual(code,proc.returncode,(proc.stdout,proc.stderr))
        if code:
            return json.loads(proc.stderr or proc.stdout)
        report=read(dest/"report.json")
        if proc.stdout.strip():
            self.assertEqual(report,json.loads(proc.stdout))
        return dest,report

    def test_native_events_spatial_loops_fades_and_deterministic_pcm(self):
        telemetry=self.telemetry()
        trace=read(telemetry)
        events={name:next(row["frame"] for row in trace["frames"] if any(e["type"]==name for e in row["events"]))
                for name in ("interact","goal")}
        self.assertEqual({"interact":19,"goal":178},events)
        left,report=self.mix("first",telemetry=telemetry)
        right,repeated=self.mix("second",telemetry=telemetry)
        self.assertEqual(report,repeated)
        self.assertEqual("mossrail.audio-mix/v1",report["schema"])
        self.assertEqual((RATE,192000,2),(report["rate"],report["frames"],report["channels"]))
        self.assertEqual(report["wav_sha256"],sha(left/"audio.wav"))
        self.assertEqual((left/"audio.wav").read_bytes(),(right/"audio.wav").read_bytes())
        sources={row["id"]:row for row in report["sources"]}
        self.assertEqual(["unused-coin"],report["skipped"])
        for key,event in (("keeper-cue","interact"),("exit-cue","goal")):
            row=sources[key]
            self.assertEqual(events[event],row["event_frame"])
            self.assertEqual(events[event]*RATE//trace["fps"],row["start"])
        bed=sources["bed"]
        self.assertEqual((0,187200,2400,7200),(bed["start"],bed["samples"],bed["fade_in"],bed["fade_out"]))
        voice=bed["voice"]
        self.assertEqual("wav",voice["kind"])
        self.assertEqual(sha(self.bank),voice["sha256"])
        self.assertEqual(self.bank.stat().st_size,voice["verified_bytes"])
        self.assertGreater(voice["chunks_read"],0)
        self.assertGreater(voice["chunk_hits"],voice["chunks_read"])
        self.assertEqual("voice",report["buses"]["music"]["sidechain"])
        beacon=sources["beacon"]["spatial"]
        self.assertTrue(beacon["occluded"])
        self.assertFalse(beacon["obstructed"])
        self.assertGreater(beacon["pan"],.5)
        self.assertGreater(beacon["doppler"],1)
        self.assertLess(beacon["gain"],.5)
        self.assertLess(beacon["lowpass_hz"],3000)
        params, pcm=stereo(left/"audio.wav")
        self.assertEqual((2,2,RATE,192000,"NONE"),params[:5])
        self.assertGreater(len(set(pcm)),100)
        self.assertNotEqual(pcm[::2],pcm[1::2])
        self.assertLessEqual(max(map(abs,pcm)),round(.7*32767)+1)
        self.assertLessEqual(max(map(abs,pcm[-4800*2:])),4)  # quantized filter tail
        self.assertEqual({0},set(pcm[-960*2:]))

    def test_ducking_changes_uncontaminated_right_channel_in_cue_window(self):
        score={"version":1,"rate":RATE,"duration_ms":800,"listener":{"position":[0,0,0],"velocity":[0,0,0],"yaw":0},
               "obstacles":[],"buses":[{"id":"music","gain":1,"sidechain":"voice",
                    "effects":[{"type":"ducking","threshold":.05,"ratio":8,"attack_ms":5,"release_ms":40}]},
                   {"id":"voice","gain":1,"effects":[]}],
               "sources":[{"id":"bed","bus":"music","kind":"tone","frequency":200,"wave":"sine",
                            "duration_ms":800,"gain":.3,"pan":1},
                          {"id":"cue","bus":"voice","kind":"tone","frequency":600,"wave":"sine",
                            "start_ms":200,"duration_ms":350,"gain":.7,"pan":-1}],
               "master":[]}
        active,_=self.mix("duck",score=write(self.root/"duck.json",score))
        score["buses"][0]["effects"]=[]
        score["buses"][0].pop("sidechain")
        plain,_=self.mix("plain",score=write(self.root/"plain.json",score))
        _, d=stereo(active/"audio.wav")
        _, p=stereo(plain/"audio.wav")
        self.assertEqual(d[1:6000:2],p[1:6000:2])
        self.assertEqual(d[::2],p[::2])
        self.assertLess(rms(d[30000+1:45000:2]),.8*rms(p[30000+1:45000:2]))

    def test_failed_pcm_pin_or_invalid_telemetry_leaves_no_output(self):
        path=self.telemetry()
        invalid=read(path)
        invalid["frames"][14]["frame"]=15
        result=self.mix("malformed",telemetry=write(self.root/"bad-native.json",invalid),code=2)
        self.assertIn("MR_AUDIO",json.dumps(result))
        self.assertFalse((self.root/"malformed").exists())
        content=bytearray(self.bank.read_bytes())
        content[-1]^=1
        self.bank.write_bytes(content)
        result=self.mix("bad-pin",telemetry=path,code=2)
        self.assertIn("MR_AUDIO",json.dumps(result))
        self.assertFalse((self.root/"bad-pin").exists())


if __name__=="__main__":
    unittest.main()
