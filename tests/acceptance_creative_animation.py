"""Verify audio cue sample positions, paired cels, raster export, and workbench preview."""
import argparse,io,json,subprocess,sys,wave,zipfile
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import decode,encode,sha
def main():
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path);p.add_argument('--skip-ui',action='store_true');a=p.parse_args()
    cmd=[sys.executable,'tools/mossrail_creative_animation.py','--job','fixtures/studio-grade/raster-animation/ronda-timeline.json','--zip']
    b=subprocess.run(cmd,cwd=ROOT,check=True,capture_output=True,timeout=20).stdout
    z=zipfile.ZipFile(io.BytesIO(b));r=decode(z.read('report.json'))
    assert [c['frame'] for c in r['timeline']]==['ready','step','lift','settle','hold','settle','lift','step']
    assert [c['duration_ms'] for c in r['timeline']]==[60,100,120,80,80,80,120,100]
    assert sum(c['duration_ms'] for c in r['apng_frames'])==sum(c['duration_ms'] for c in r['gif_frames'])==740
    assert r['timeline'][0]['source_rgba_sha256']==r['timeline'][4]['source_rgba_sha256'] and r['unique_linked_cels']==4
    sheet=Image.open(io.BytesIO(z.read('spritesheet.png'))).convert('RGBA')
    for box,tr in zip(r['spritesheet_rects'],r['timeline']):
        x,y,w,h=box
        assert sha(sheet.crop((x,y,x+w,y+h)).tobytes())==tr['rgba_sha256']
    with wave.open(io.BytesIO(z.read('cues.wav')),'rb') as f:
        assert f.getnframes()==35520 and f.getframerate()==48000
        raw=f.readframes(35520);bpf=f.getnchannels()*2
        assert all(v==0 for v in raw[:3840*bpf]) and any(raw[3840*bpf:4100*bpf])
    assert [i['sample_index'] for i in r['audio']['markers']]==[3840,8160,25440,31680]
    assert r['audio']['clipped_samples']==0
    if a.evidence:
        a.evidence.mkdir(parents=True,exist_ok=True)
        (a.evidence/'ronda-animation.zip').write_bytes(b)
        for name in ('spritesheet.png','report.json','cues.wav'):(a.evidence/name).write_bytes(z.read(name))
    ui=subprocess.run(['node','tests/acceptance_creative_animation_ui.cjs'],cwd=ROOT,capture_output=True,check=True,timeout=25) if not a.skip_ui else None
    print(json.dumps({'verified':True,'frames':8,'linked_cels':4,'duration_ms':740,'audio_cues_sample_exact':4,
                      'gif_apng_times_honored':True,'spritesheet_frames_exact':True,
                      'verified_workbench_playback':bool(ui and decode(ui.stdout)['verified'])}))
if __name__=='__main__':main()
