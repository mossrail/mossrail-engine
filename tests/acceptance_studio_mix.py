"""One dense native-cue scene across three accessible audio profiles."""
import io,json,subprocess,sys,wave,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def test(out):
    p=subprocess.run([sys.executable,'tools/mossrail_studio_mix.py','--job','fixtures/studio-grade/mix/ronda-voice-mix.json','--zip'],
                     cwd=ROOT,check=True,capture_output=True,timeout=30)
    with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
        d=json.loads(z.read('review.json'));profiles=d['profiles']
        assert set(profiles)=={'headphones','phone','dialogue-focus'} and all(q['in_spec'] for q in profiles.values())
        assert len({q['mix']['wav_sha256'] for q in profiles.values()})==3
        assert all(q['mix']['master']['clipped_samples']==0 for q in profiles.values())
        assert profiles['headphones']['ducking_probe']['bed_attenuation_db']>3
        assert profiles['headphones']['ducking_probe']['voice_vs_bed_and_sfx_db']>5
        assert all(abs(q['spatial']['pan'])<1e-8 for q in profiles['phone']['mix']['sources'])
        for loc,words in [('en','Follow the lights.'),('pt-BR','Siga as luzes.')]:
            q=d['captions'][loc]; line=next(e for e in q['cues'] if e['kind']=='dialogue')
            assert line['start_sample']==15200 and not line['truncated'] and line['lane']==0
            assert words in z.read(loc+'.vtt').decode()
            assert any(c['lane']==1 and c['start_sample']==line['start_sample'] for c in q['cues'])
        if out:
            out.mkdir(parents=True,exist_ok=True)
            for fname in ('headphones.wav','phone.wav','dialogue-focus.wav','en.vtt','pt-BR.vtt'):
                (out/fname).write_bytes(z.read(fname))
        return d
if __name__=='__main__':
    print(json.dumps(test(Path(sys.argv[1]) if len(sys.argv)==2 else None),ensure_ascii=False,indent=2))
