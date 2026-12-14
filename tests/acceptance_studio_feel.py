"""Run a single paired input replay and inspect real arena's presentation."""
import io,json,sys,zipfile,subprocess,wave
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def test(out):
    p=subprocess.run([sys.executable,'tools/mossrail_studio_feel.py','--job','fixtures/studio-grade/feel/courier-feel.json','--zip'],
                     cwd=ROOT,check=True,capture_output=True,timeout=22)
    with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
        d=json.loads(z.read('review.json'));a=d['variants']['assist'];c=d['variants']['control']
        jumps=[q for q in a['platform']['events'] if q['type']=='jump']
        assert [(q['source'],q['tick']-q['pressed_at']) for q in jumps]==[('coyote',0),('buffered',3)]
        assert not any(q.get('source') in ('coyote','buffered') for q in c['platform']['events'])
        assert c['platform']['frames'][17]['velocity']!=a['platform']['frames'][17]['velocity']
        start=[q for q in a['action']['events'] if q['type']=='start']
        assert len({q['command'] for q in start})==len(start)==4
        assert any(q['type']=='cancel' for q in a['action']['events']) and not any(q['type']=='cancel' for q in c['action']['events'])
        assert max(q['latency_ticks'] for q in a['action']['events'] if q['type']=='active')==5
        sample=next(q['start'] for q in d['samples'] if q['id']=='proof-critical');cue=d['cue_frames'][0]
        assert sample==cue['frame']*800 and d['clock'][cue['tick']]['hold_ticks']>0
        assert d['visual_haptic_probe']['calls']==[cue['haptic']] and d['visual_haptic_probe']['yes']['triggered']
        assert not d['visual_haptic_probe']['no']['triggered']
        b=z.read('feedback.wav')
        with wave.open(io.BytesIO(b)) as f:
            n=f.getnchannels()*f.getsampwidth()
            raw=f.readframes(f.getnframes())
            assert not any(raw[:n*sample]) and any(raw[n*sample:n*(sample+160)])
        poses=d['visual_haptic_probe']['poses']; assert poses[0]['scaleX']>1 and poses[0]['shakeX']!=0
        assert d['visual_haptic_probe']['quiet']==poses[-1]
        if out:
            out.mkdir(parents=True,exist_ok=True)
            for n in ('assist-motion.png','control-motion.png','impact-0.png','feedback.wav'):
                (out/n).write_bytes(z.read(n))
        return d
if __name__=='__main__':
    print(json.dumps(test(Path(sys.argv[1]) if len(sys.argv)==2 else None),ensure_ascii=False,indent=2))
