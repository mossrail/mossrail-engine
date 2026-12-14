"""One authored quartet, actual game cues and a click-free file seam."""
import io,json,struct,subprocess,sys,wave,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def test(output):
    p=subprocess.run([sys.executable,'tools/mossrail_studio_chiptune.py','--job','fixtures/studio-grade/music/ronda-chiptune.json','--zip'],
                     cwd=ROOT,check=True,capture_output=True,timeout=24)
    with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
        d=json.loads(z.read('review.json'));s=d['score']; w=d['wave']
        assert d['runtime_ticks']=={'interact':19,'goal':178} and d['adaptive_bars']=={'0':0,'1':2,'2':1}
        assert w['clipped_samples']==w['seam_delta']==0 and .09<w['peak']<.8
        b=z.read('ronda-loop.wav')
        with wave.open(io.BytesIO(b)) as f:
            assert (f.getnframes(),f.getframerate(),f.getnchannels())==(192000,24000,2)
            raw=f.readframes(f.getnframes())
            assert raw[:4]==raw[-4:]==b'\0'*4 and any(raw[4:-4])
        assert {(n['bar'],n['layer']) for n in s['notes']}>={(1,'dust'),(2,'glint')}
        assert not any(n['layer']=='dust' and n['bar']!=1 for n in s['notes'])
        m=z.read('ronda.midi'); assert m.startswith(b'MThd') and m.count(b'MTrk')==5
        t=[json.loads(line) for line in z.read('ronda-tracker.txt').splitlines()]
        assert t[-1]['type']=='loop_end' and t[-1]['tick']==1536
        if output:
            output.mkdir(parents=True,exist_ok=True)
            for k in ('ronda-loop.wav','ronda.midi','ronda-tracker.txt'):(output/k).write_bytes(z.read(k))
        return d
if __name__=='__main__':
    print(json.dumps(test(Path(sys.argv[1]) if len(sys.argv)==2 else None),ensure_ascii=False,indent=2))
