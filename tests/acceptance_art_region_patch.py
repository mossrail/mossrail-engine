import argparse,io,json,sys,tempfile,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_grid import sha
from mossrail_art_region_patch import main
from mossrail_art_palette_registry import canonical
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
with tempfile.TemporaryDirectory() as d:
    root=Path(d);base=np.full((14,14,4),[87,90,110,255],np.uint8);candidate=base.copy();candidate[2:10,2:10]=[160,30,70,140]
    allowed=np.zeros((14,14),np.uint8);allowed[2:8,2:8]=255;protect=np.zeros_like(allowed);protect[4:6,4:6]=255
    def pin(k,mat):
        f=root/(k+'.png');Image.fromarray(mat).save(f,compress_level=1);return {'path':f.name,'sha256':sha(f.read_bytes())}
    def bw(v):return np.stack([v,v,v,np.full_like(v,255)],axis=2)
    mask=pin('mask',bw(allowed));approved=pin('protect',bw(protect))
    job={'asset':'regional-fixture','layers':[dict(id=k,source=pin(k,base+i),candidate=pin(k+'-edit',candidate),mask=mask,approved=approved,region=[3,3,4,4]) for i,k in enumerate(['ink','light'])]}
    # Use a distinct latter layer without overflowing alpha in the fixture.
    job['layers'][1]['source']=pin('light',base^np.array([1,0,0,0],np.uint8))
    j=root/'job.json';j.write_text(json.dumps(job));pr=main('preview',root,j,root/'preview.zip')
    routes={k['id']:k['source'] for k in job['layers']};approved_hash=sha(canonical(pr))
    j.write_text(json.dumps(dict(patch=pr,approved_patch_sha256=approved_hash,routes=routes)));main('apply',root,j,root/'apply.zip')
    nxt={}
    with zipfile.ZipFile(root/'apply.zip') as z:
        for q in pr['layers']:
            k=q['id'];raw=z.read('layers/'+k+'.png')
            orig=np.asarray(Image.open(root/routes[k]['path']));res=np.asarray(Image.open(io.BytesIO(raw)))
            expected=np.zeros((14,14),bool);expected[3:7,3:7]=True;expected&=~(protect==255)
            assert np.array_equal(np.any(orig!=res,axis=2),expected)
            path=root/(k+'-result.png');path.write_bytes(raw);nxt[k]={'path':path.name,'sha256':sha(raw)}
    j.write_text(json.dumps(dict(patch=pr,approved_patch_sha256=approved_hash,routes=nxt)));main('undo',root,j,root/'undo.zip')
    with zipfile.ZipFile(root/'undo.zip') as z:
        assert all(z.read(f'layers/{k}.png')==(root/v['path']).read_bytes() for k,v in routes.items())
    j.write_text(json.dumps(dict(patch=pr,approved_patch_sha256='0'*64,routes=routes)))
    try:main('apply',root,j,root/'stale.zip');raise AssertionError('stale approval accepted')
    except ValueError as e:assert 'digest mismatch' in str(e)
a.evidence.write_text(json.dumps({'section':185,'layer_edits':[len(q['edits']) for q in pr['layers']],'outside_mask_exact':True,'protected_pixels_exact':True,'original_png_bytes_restored':True,'stale_review_rejected':True},indent=2)+'\n')
