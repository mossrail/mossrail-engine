"""One integrated acceptance run for the actual offline Ronda Neon exports."""
import argparse, hashlib, io, json, subprocess, sys, zipfile
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser();p.add_argument('--rendered');p.add_argument('--evidence',type=Path);a=p.parse_args()
    cmd=[sys.executable,'tools/mossrail_studio_store_trailer.py','--job',
         'fixtures/studio-grade/trailer/ronda-trailer.json','--zip']
    raw=Path(a.rendered).read_bytes() if a.rendered else subprocess.run(cmd,cwd=ROOT,check=True,capture_output=True,timeout=90).stdout
    z=zipfile.ZipFile(io.BytesIO(raw));assert z.testzip() is None
    r=json.loads(z.read('review.json'));fps=r['fps'];n=r['length_frames']
    g=r['gameplay_frame_map']
    assert fps==30 and n==150 and len(g)==120 and r['gameplay_ratio']==.8 and not r['released']
    assert len({f['rgba_png_sha256'] for f in g})>25
    assert any(f['native_events'] for f in g if f['game_tick']==178)
    assert all(s['start_music_sample_at_24k']%12000==0 for s in r['sources'])
    assert all(f['game_tick']==s['start_game_tick']+2*(f['output']-s['start_output_frame'])
               for s in r['sources'] if s['kind']=='gameplay' for f in g
               if s['start_output_frame'] <= f['output'] < s['start_output_frame']+s['duration'])
    for k,dim in {'store-hd':(1920,1080),'compact-hd':(1280,720)}.items():
        v,au=r['outputs'][k]['streams']
        assert (v['codec_name'],v['width'],v['height'],v['r_frame_rate'])==('h264',*dim,'30/1')
        assert au['codec_name']=='aac' and au['channels']==2
        assert abs(float(v['duration'])-float(au['duration']))<1/fps
        assert hashlib.sha256(z.read(k+'.mp4')).hexdigest()==r['outputs'][k]['sha256']
    banner=Image.open(io.BytesIO(z.read('banner.png')));assert banner.size==(640,360)
    rgb=banner.convert('RGB')
    bright=sum(min(px)>150 for px in rgb.crop((100,120,540,202)).getdata())
    assert bright>1000
    m=json.loads(z.read('store-metadata.json'))
    assert set(m)=={'pt-BR','en'} and m['pt-BR']['title']==m['en']['title']=='Ronda Neon'
    assert m['pt-BR']['description']!=m['en']['description']
    if a.evidence:
        a.evidence.mkdir(parents=True,exist_ok=True)
        for k in z.namelist():(a.evidence/k).write_bytes(z.read(k))
    print(json.dumps({'verified':True,'native_frames':len(g),'outputs':list(r['outputs']),
                      'events_at_exit_tick':next(f['native_events'] for f in g if f['game_tick']==178),
                      'card_contrast_sample_pixels':bright,'evidence_sha256':hashlib.sha256(z.read('review.json')).hexdigest()}))
if __name__=='__main__':main()
