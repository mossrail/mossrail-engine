"""One spoken line, timed visemes, face layers and native close-up movie."""
import hashlib
import io
import json
import subprocess
import sys
import wave
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
JOB='fixtures/studio-grade/face/courier-lights.json'


def test(captures):
    p=subprocess.run([sys.executable,'tools/mossrail_studio_face.py','--job',JOB,'--zip'],cwd=ROOT,
                     check=True,capture_output=True,timeout=45)
    with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
        d=json.loads(z.read('review.json'))
        v=d['voice'];body=d['geometry'];frames=d['directed_timeline']['frames'];rate=d['fps']
        wav=z.read('line.wav')
        with wave.open(io.BytesIO(wav)) as sound:
            assert sound.getnframes()==v['frames']>0 and sound.getframerate()==v['rate']==16000
        assert hashlib.sha256(wav).hexdigest()==v['wav_sha256']
        assert d['frames']==38 and d['max_quantization_ms']<=1000/(2*rate)+.1
        assert len(d['phoneme_timing'])>=10 and {'open','round','wide'}<=set(f['viseme'] for f in d['phoneme_timing'])
        assert frames[12]['context']=='noticing' and frames[12]['beats']==['recognize-ally']
        assert max(abs(a['weights']['curious']-b['weights']['curious']) for a,b in zip(frames,frames[1:]))<.1
        assert body[9]['layer']['blink']['left']==1 and body[9]['layer']['blink']['right']<.6
        assert body[9]['readings']['parts']['eye-l']['height_after']<.01
        assert max(r['readings']['parts']['mouth']['height_after'] for r in body)>.085
        assert body[18]['readings']['parts']['brow-l']['max_displacement']>.005
        video,audio=sorted(d['media']['streams'],key=lambda r:r['codec_type'],reverse=True)
        assert video['codec_type']=='video' and video['codec_name']=='h264' and int(video['nb_frames'])==d['frames']
        assert audio['codec_type']=='audio' and audio['codec_name']=='aac'
        assert abs(float(video['duration'])-float(audio['duration']))<1/rate
        assert len({r['deformed_vertex_sha256'] for r in body})>=24
        if captures:
            captures.mkdir(parents=True,exist_ok=True)
            for n in ('frame-000.png','frame-012.png','frame-019.png','closeup.mp4','line.wav'):
                (captures/n).write_bytes(z.read(n))
        return {**d,'media_drift_ms':1000*abs(float(video['duration'])-float(audio['duration'])),
                'scope':'Synthetic English dialogue from actual offline Flite segments, not a forced aligner for recordings.'}


if __name__=='__main__':
    print(json.dumps(test(Path(sys.argv[1]) if len(sys.argv)==2 else None),ensure_ascii=False,indent=2))
