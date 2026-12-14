"""One native game run, sound-bank render and measured action sync."""
import io,json,subprocess,sys,wave,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def test(output):
    p=subprocess.run([sys.executable,'tools/mossrail_studio_sfx.py','--job','fixtures/studio-grade/sound/ronda-surface-bank.json','--zip'],
                     cwd=ROOT,check=True,capture_output=True,timeout=26)
    with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
        d=json.loads(z.read('review.json'))
        sound={x['id']:x for x in d['mix_report']['sources']}
        assert all(sound[x['event_id']]['start']==x['sample'] for x in d['cues'])
        assert {'step-stone-0','step-stone-1','step-grate-0','step-grate-1'}<={x['cue'] for x in d['cues']}
        assert next(q['sample'] for q in d['cues'] if q['cue']=='relay-impact')==142400
        assert sound['step-stone-0-10']['spatial']['pan']<0 and next(r['spatial']['pan'] for k,r in sound.items() if k.startswith('step-grate'))>0
        a=d['mixed_analysis'];assert a['clipped_samples']==0 and len(a['spectrum']['spectrogram'])>=16
        assert not d['oscillators']['grate-step']['seed_variation']['equal_pcm']
        assert d['oscillators']['briefing']['seed_variation']['equal_pcm']
        assert set(d['imported_waveforms'])=={'foley-walk','river'}
        with wave.open(io.BytesIO(z.read('game-sfx.wav'))) as f:
            assert (f.getframerate(),f.getnchannels(),f.getnframes())==(48000,2,168000)
        if output:
            output.mkdir(parents=True,exist_ok=True)
            for name in ('game-sfx.wav','spectrogram.json','relay-impact.wav','grate-step.wav'):
                (output/name).write_bytes(z.read(name))
        return d
if __name__=='__main__':
    print(json.dumps(test(Path(sys.argv[1]) if len(sys.argv)==2 else None),ensure_ascii=False,indent=2))
