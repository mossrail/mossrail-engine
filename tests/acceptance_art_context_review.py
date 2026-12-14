import argparse,io,json,sys,tempfile,zipfile
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_context_review import capture,run
from mossrail_art_grid import sha
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
engine=ROOT/'build/engine';game=ROOT/'demos/portable/ronda-neon-gerador'
with tempfile.TemporaryDirectory() as t:
    root=Path(t);g=root/'game';g.symlink_to(game,target_is_directory=True)
    # Input validation pins the manifest and input bytes, paths stay within project root.
    work=ROOT
    p=game/'project.json';q=game/'input.json';casepath=ROOT/'docs/evidence/art-intelligence/.184-tmp'
    casepath.mkdir(exist_ok=False)
    def pin(p):return {'path':str(p.relative_to(work)),'sha256':sha(p.read_bytes())}
    jobs=[]
    try:
        for i,(tick,scale,light) in enumerate([(0,1,'scene'),(19,1,'neutral'),(178,2,'scene')]):
            c={'id':'state-'+str(i),'tick':tick,'scale':scale,'lighting':light,'entities':['player']}
            raw,visual=capture(engine,p,q,c,root/f'baseline-{i}')
            f=casepath/f'{i}.png';f.write_bytes(raw)
            if i==1:
                l,y,r,b=next(u['topmost_rect'] for u in visual['entities'] if u['id']=='player')
                bmp=Image.open(io.BytesIO(raw)).convert('RGBA')
                for x,yy in [(0,0),(l,y)]:old=bmp.getpixel((x,yy));bmp.putpixel((x,yy),(255-old[0],old[1],old[2],old[3]))
                bmp.save(f);c['justifications']=[{'entity':'player','rect':[l,y,1,1],'reason':'Known one-pixel palette witness in the comparison fixture'}]
            c['reference']={**pin(f),'label':'captured technical baseline' if i!=1 else 'technical baseline with two injected witness defects'}
            jobs.append(c)
        o=root/'review.zip';r=run(work,engine,{'project':pin(p),'inputs':pin(q),'cases':jobs},o);s=r['cases']
        assert [s[x]['unjustified_pixels'] for x in ('state-0','state-1','state-2')]==[0,1,0] and s['state-1']['unjustified_bbox']==[0,0,1,1]
        assert s['state-1']['justifications'][0]['changed']==1 and s['state-1']['assets'][0]['changed_pixels']==1
        assert s['state-0']['camera']!=s['state-2']['camera'] and s['state-2']['scale']==2
        with zipfile.ZipFile(o) as zz:assert len(zz.namelist())==7
    finally:
        for f in casepath.glob('*.png'):f.unlink()
        casepath.rmdir()
a.evidence.write_text(json.dumps({'section':184,**r,'reference_scope':'deterministic technical captures and two injected fixture defects, not independent artistic approval'},indent=2)+'\n')
