"""Portable image-agent handoff, checked import, regional edit and segmentation."""
import argparse,hashlib,json,re
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import label
from mossrail_creative_rig3d import check
from mossrail_creative_hybrid import integer
SCHEMA='mossrail.image-agent/v1'
TYPES={'turnaround','concept','ui','logo','banner','sprite','texture'}
BRIDGES={'imagegen':{'generate','edit'},'local-agent':{'generate','edit'},'external-file':{'generate'}}

def sha(b):return hashlib.sha256(b).hexdigest()
def canonical(j):return json.dumps(j,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def key(x):return isinstance(x,str) and re.fullmatch('[a-z][a-z0-9_-]{0,50}',x)
def pin(root,ref):
    check(isinstance(ref,dict) and ref.keys()=={'path','sha256'},'invalid pinned artifact')
    r=Path(ref['path']);check(not r.is_absolute() and '..' not in r.parts,'artifact must be in workspace')
    p=(root/r).resolve();check(p.is_relative_to(root) and not (root/r).is_symlink() and p.is_file(),'missing regular artifact')
    check(p.stat().st_size<=16*1024*1024,'artifact byte budget')
    raw=p.read_bytes();check(sha(raw)==ref['sha256'],'artifact hash mismatch');return p,raw
def png(p):
    with Image.open(p,formats=['PNG']) as im:
        check(im.width*im.height<=8_000_000 and not im.is_animated,'image outside size or format limits')
        return np.array(im.convert('RGBA'))
def regions(a,rows):
    check(len(rows)<=32 and len({r['id'] for r in rows})==len(rows),'region quota or duplicate')
    for row in rows:
        k=row['id']; x,y,w,h=row['rect'];check(key(k) and k not in ('original','base-original'),'invalid region ID')
        integer(x,0,a.shape[1]-1);integer(y,0,a.shape[0]-1)
        integer(w,1,a.shape[1]-x);integer(h,1,a.shape[0]-y)
        yield k,x,y,w,h
def prepare(d,root):
    check(d['kind'] in TYPES and d['adapter'] in BRIDGES and key(d['id']),'invalid image handoff')
    check(d['verb'] in BRIDGES[d['adapter']] and isinstance(d['prompt'],str) and 1<=len(d['prompt'])<=12_000,'invalid generation verb or prompt')
    refs=d.get('references',[])
    role={'front','side','back','style','base','mask','protect'}
    check(isinstance(refs,list) and len(refs)<=12,'reference limit')
    bundle={}
    for r in refs:
        k=r['role'];check(k in role and k not in bundle,'invalid or duplicate reference role')
        p,raw=pin(root,r['file']);a=png(p)
        bundle[k]={'sha256':sha(raw),'dimensions':[a.shape[1],a.shape[0]],'path':r['file']['path']}
    if d['verb']=='edit':
        check({'base','mask'}<=bundle.keys(),'regional edit requires base and mask')
        check(all(bundle[k]['dimensions']==bundle['base']['dimensions'] for k in ('mask','protect') if k in bundle),'reference masks do not align')
    return {'schema':SCHEMA,'job':d,'request_sha256':sha(canonical(d)),
            'files':bundle,'transport':'agent handoff; no generator called by this local tool',
            'expected':['request_sha256','artifact','provider_receipt']}
def binary(a):
    check(np.all(a[:,:,3]==255) and np.all(a[:,:,0]==a[:,:,1]) and np.all(a[:,:,0]==a[:,:,2]) and
          np.all((a[:,:,0]==0)|(a[:,:,0]==255)),'masks must be opaque black or white')
    return a[:,:,0]>0
def segment(a,mode):
    if mode=='none':return a,[0,0,a.shape[1],a.shape[0]]
    check(mode in ('alpha','largest'),'unknown segmentation')
    m=a[:,:,3]>12
    if mode=='largest':
        components,n=label(m)
        check(n>0,'empty isolated alpha')
        counts=np.bincount(components.ravel());counts[0]=0;m=components==int(np.argmax(counts))
        a=a.copy();a[~m]=0
    yy,xx=np.where(m);check(len(xx)>0,'empty isolated alpha')
    x,y=int(xx.min()),int(yy.min());w,h=int(xx.max())-x+1,int(yy.max())-y+1
    return a[y:y+h,x:x+w].copy(),[x,y,w,h]
def ingest(job,report,root,out):
    request=prepare(job,root)
    check(report.keys()=={'request_sha256','artifact','provider_receipt'} and report['request_sha256']==request['request_sha256'],
          'candidate references a different request')
    witness=report['provider_receipt'];check(isinstance(witness,str) and 1<=len(witness)<=1024,'provider receipt required')
    p,raw=pin(root,report['artifact']);a=png(p)
    check(a.shape[0]*a.shape[1]<=8_000_000,'candidate pixel budget')
    derived=a;edit=None;base_blob=None
    if job['verb']=='edit':
        refs={r['role']:r['file'] for r in job['references']}
        base_path,base_blob=pin(root,refs['base']);b=png(base_path)
        check(a.shape==b.shape,'edited candidate size differs from pinned base')
        allowed=binary(png(pin(root,refs['mask'])[0]))
        if 'protect' in refs:allowed&=~binary(png(pin(root,refs['protect'])[0]))
        check(allowed.any(),'mask permits no edit')
        derived=b.copy();derived[allowed]=a[allowed]
        unchanged=sha(b[~allowed].tobytes());check(sha(derived[~allowed].tobytes())==unchanged,'outside pixels changed')
        edit={'changed':int(np.sum(np.any(b!=derived,axis=2))),
              'candidate_outside_changes_rejected':int(np.sum(np.any(b!=a,axis=2)&~allowed)),
              'outside_pixel_hash':unchanged}
    crops=list(regions(derived,job.get('regions',[{'id':'final','rect':[0,0,derived.shape[1],derived.shape[0]]}])))
    check(crops,'at least one prepared asset required')
    if job['kind']=='turnaround':check({'front','side','back'}<={r[0] for r in crops},'turnaround requires front, side and back output')
    artifacts=[]
    for k,x,y,w,h in crops:
        patch,bounds=segment(derived[y:y+h,x:x+w],job.get('segment','none'))
        artifacts.append((k,patch,[x+bounds[0],y+bounds[1],bounds[2],bounds[3]]))
    out.mkdir()
    (out/'original.png').write_bytes(raw)
    if base_blob is not None:(out/'base-original.png').write_bytes(base_blob)
    prepared=[]
    for id_,a,bounds in artifacts:
        path=out/(id_+'.png');check(not path.exists(),'prepared asset name reserved')
        Image.fromarray(a).save(path); prepared.append({'id':id_,'filename':path.name,'sha256':sha(path.read_bytes()),'raw_crop':bounds})
    payload={'request':request,'candidate_sha256':report['artifact']['sha256'],'provider_receipt':witness,
       'provider_status':'receipt supplied by caller; artifact pin verified, provider identity not independently authenticated',
       'kind':job['kind'],'original_preserved':sha((out/'original.png').read_bytes())==report['artifact']['sha256'],
       'asset_selection':prepared,'edit':edit}
    (out/'provenance.json').write_bytes(canonical(payload))
    return payload
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('verb',choices=['prepare','ingest']);p.add_argument('job',type=Path)
    p.add_argument('output',type=Path);p.add_argument('--receipt',type=Path);a=p.parse_args()
    try:
        check(a.job.stat().st_size<=512*1024,'request size budget')
        data=json.loads(a.job.read_text());root=a.job.resolve().parent
        if a.verb=='prepare':
            b=canonical(prepare(data,root))
            with a.output.open('xb') as f:f.write(b)
        else:
            check(a.receipt is not None and a.receipt.stat().st_size<=512*1024,'receipt required')
            ingest(data,json.loads(a.receipt.read_text()),root,a.output)
    except (ValueError,KeyError,TypeError,OSError) as e:p.exit(2,'MossImageBridge: '+str(e)+'\n')
