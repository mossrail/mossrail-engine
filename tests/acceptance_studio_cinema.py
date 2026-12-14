"""One three-shot cut with an animatic and safe-skip state parity."""
import json,subprocess,sys,io,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def test(out):
    p=subprocess.run([sys.executable,'tools/mossrail_studio_cinema.py','--job','fixtures/studio-grade/cinema/ronda-cutscene.json','--zip'],
                     cwd=ROOT,check=True,capture_output=True,timeout=35)
    with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
        d=json.loads(z.read('review.json'))
        assert d['duration_ms']==3750 and len(d['native_frames'])==30
        assert d['viewed']==d['skipped'] and d['skip_rendered_frames']==0
        assert d['viewed']['state']=={'gate-open':True,'briefed':True}
        assert len({s['virtual_lens_pct'] for s in d['shots']})>1
        assert all(a['last_camera']==b['first_camera'] for a,b in zip(d['shots'],d['shots'][1:]))
        assert d['audio']['clipped_samples']==0 and d['audio']['clip_count']==3
        assert 'Siga as luzes.' in z.read('subtitles.srt').decode()
        for n,streams in d['streams'].items():
            v=next(s for s in streams if s['codec_type']=='video');a=next(s for s in streams if s['codec_type']=='audio')
            assert (v['codec_name'],v['width'],v['height'],int(v['nb_frames']))==('h264',640,360,30)
            assert a['codec_name']=='aac' and abs(float(v['duration'])-float(a['duration']))<1/8
        assert z.read('animatic.mp4')!=z.read('final.mp4')
        if out:
            out.mkdir(parents=True,exist_ok=True)
            for f in ('animatic.mp4','final.mp4','subtitles.srt'):(out/f).write_bytes(z.read(f))
        return d
if __name__=='__main__':
    print(json.dumps(test(Path(sys.argv[1]) if len(sys.argv)==2 else None),ensure_ascii=False,indent=2))
