import argparse,hashlib,json,shutil,subprocess,sys,tempfile
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
tool=ROOT/'tools/mossrail_creative_image_bridge.py'
def sha(b):return hashlib.sha256(b).hexdigest()
F=ROOT/'fixtures/studio-grade'
with tempfile.TemporaryDirectory() as t:
    w=Path(t)
    inp={'turnaround':F/'concept/sheet-a-imagegen.png','edit':F/'concept/scarf-edit-imagegen.png',
         'base':F/'art-bible-viajante-concept-imagegen.png','mask':F/'concept/scarf-mask.png',
         'ui':F/'interface/ronda-mock-imagegen.png','logo':ROOT/'tools/creative-studio/mossrail-reference-mark.png',
         'banner':F/'trailer/title-imagegen.png','sprite':F/'sprite-replay/cels-imagegen.png','texture':F/'material/materials-imagegen.png'}
    for k,x in inp.items():shutil.copyfile(x,w/(k+'.png'))
    expect=json.loads((F/'concept/sheet-selection.json').read_text())['candidates'][0]['artifact']['sha256']
    assert sha((w/'turnaround.png').read_bytes())==expect
    def pin(name):return {'path':name,'sha256':sha((w/name).read_bytes())}
    def cli(args,fail=None):
        cp=subprocess.run([sys.executable,str(tool),*map(str,args)],text=True,capture_output=True)
        if fail is None:assert cp.returncode==0,cp.stderr
        else:assert cp.returncode==2 and fail in cp.stderr,cp.stderr
    receipts=[]
    def apply(k,job,artifact):
        i=w/(k+'-job.json');q=w/(k+'-req.json');r=w/(k+'-ret.json');out=w/('out-'+k)
        i.write_text(json.dumps(job));cli(['prepare',i,q]);request=json.loads(q.read_text())
        data={'request_sha256':request['request_sha256'],'artifact':pin(artifact),
              'provider_receipt':'Original fixture previously reviewed; declared source, no new remote call.'}
        r.write_text(json.dumps(data));cli(['ingest',i,out,'--receipt',r])
        prov=json.loads((out/'provenance.json').read_text());receipts.append(prov)
        assert prov['candidate_sha256']==data['artifact']['sha256'] and (out/'original.png').read_bytes()==(w/artifact).read_bytes()
        return i,r,out,prov
    turns=[{'id':k,'rect':[x*418,0,418,418]} for x,k in enumerate(('front','side','back'))]
    common={'adapter':'imagegen','verb':'generate','prompt':'Preserve the original generated art and its PNG pixels.'}
    _,_,turn,path=apply('turn',dict(common,id='ronda-turn',kind='turnaround',regions=turns,segment='alpha'),'turnaround.png')
    assert len(path['asset_selection'])==3 and all(r['raw_crop'][2]<418 for r in path['asset_selection'])
    refs=[{'role':k,'file':pin('out-turn/'+k+'.png')} for k in ('front','side','back')]
    with Image.open(w/'banner.png') as im:bw,bh=im.size
    for k in ('concept','ui','logo','banner','sprite','texture'):
        v=dict(common,id=k+'-asset',kind=k)
        if k=='concept':v['references']=refs
        if k=='banner':v['regions']=[{'id':'banner','rect':[0,bh//4,bw,bh//2]}]
        if k=='logo':v['adapter']='external-file'
        if k=='sprite':v['segment']='largest'
        if k=='texture':v['adapter']='local-agent'
        apply(k,v,('base' if k=='concept' else k)+'.png')
    query=json.loads((F/'concept/scarf-edit.json').read_text())
    base=np.asarray(Image.open(w/'base.png').convert('RGBA'));m=np.asarray(Image.open(w/'mask.png').convert('L'))>0
    c=np.asarray(Image.open(w/'edit.png').convert('RGBA'));inside=m&np.any(base!=c,2)
    protect=np.zeros_like(m);y,x=np.argwhere(inside)[0];protect[y,x]=True
    Image.fromarray(np.uint8(protect)*255).save(w/'protect.png')
    i,r,o,receipt=apply('edit',dict(common,id='scarf-edit',kind='concept',verb='edit',prompt=query['job']['prompt'],
             references=[{'role':k,'file':pin(k+'.png')} for k in ('base','mask','protect')]),'edit.png')
    final=np.asarray(Image.open(o/'final.png'));allowed=m&~protect
    assert np.array_equal(final[~allowed],base[~allowed]) and np.array_equal(final[allowed],c[allowed])
    q=json.loads(r.read_text());q['artifact']['sha256']='0'*64;r.write_text(json.dumps(q))
    cli(['ingest',i,w/'reject','--receipt',r],'hash mismatch')
    result={'section':145,'accepted_asset_kinds':len({k['kind'] for k in receipts}),'turnaround_views':3,
      'outside_edit_changes_blocked':receipt['edit']['candidate_outside_changes_rejected'],'originals_preserved':len(receipts),
      'providers_called_this_run':0,'tampered_png_refused':True}
a.evidence.write_text(json.dumps(result,indent=2)+'\n');print(result)
