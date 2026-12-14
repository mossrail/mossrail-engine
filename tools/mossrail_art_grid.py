"""Art Intelligence: bounded, evidence-based pixel-grid reconstruction."""
import argparse,hashlib,io,json,os,re,tempfile
from pathlib import Path
import numpy as np
from PIL import Image
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED

def need(c,m):
    if not c:raise ValueError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def png(a):
    f=io.BytesIO();Image.fromarray(a).save(f,format='PNG');return f.getvalue()
def edges(im):
    a=im.astype(np.float32)/255
    a[:,:,:3]*=a[:,:,3:4]
    # Ignore low-contrast compression traces and cap any single very bright edge.
    return [np.clip(np.linalg.norm(np.diff(a,axis=axis),axis=2)-.045,0,.8) for axis in (1,0)]
def axis_fit(signal,step_max=20):
    x=np.asarray(signal,dtype=float); n=len(x)
    if n<12 or np.count_nonzero(x>max(x.max()*.27,.04))<3:
        return None
    positions=np.arange(1,n+1);total=x.sum()
    c=x-np.mean(x);power=np.dot(c,c)
    if total<=1e-10 or power<=1e-10:return None
    rows=[]
    for p in range(2,min(step_max,n//3)+1):
        autocorr=float(np.dot(c[p:],c[:-p])/power)
        counts=np.bincount(positions%p,weights=x,minlength=p)
        k=int(np.argmax(counts));aligned=float(counts[k]/total);expected=1/p
        strength=max(0,(aligned-expected)/(1-expected))
        significant=x[(positions%p==k)]
        observed=int(np.count_nonzero(significant>max(x.max()*.22,.025)))
        score=strength*.75+max(0,autocorr)*.25
        if observed>=3 and strength>=.52 and autocorr>=.10:
            rows.append((score,p,k,aligned,autocorr,observed))
    if not rows:return None
    best=max(rows)
    # Related harmonics with almost the same support are not independent grids.
    near=[r for r in rows if r[0]>=best[0]-.055]
    unrelated=[r for r in near if max(r[1],best[1])%min(r[1],best[1])]
    if unrelated:return None
    # Use the coarsest compatible harmonic that still explains the observed edges.
    z=max(near,key=lambda r:(r[1],r[0]))
    if z[0]<.55:return None
    return {'step':z[1],'origin':z[2],'alignment':round(z[3],5),'autocorrelation':round(z[4],5),
        'edge_lines':z[5],'confidence_heuristic':round(z[0],5)}
def analyze(im):
    need(im.ndim==3 and im.shape[2]==4 and im.dtype==np.uint8 and im.shape[0]*im.shape[1]<=2_000_000,'RGBA image outside operation limits')
    horizontal,vertical=edges(im)
    x=axis_fit(horizontal.sum(0));y=axis_fit(vertical.sum(1))
    if not x or not y:
        return {'status':'review','reason':'insufficient or ambiguous grid evidence','axes':[x,y]},None,None
    px,py=x['step'],y['step'];ox,oy=x['origin'],y['origin']
    if px!=py:
        return {'status':'review','reason':'non-square or competing grid steps','axes':[x,y]},None,None
    w=(im.shape[1]-ox)//px;h=(im.shape[0]-oy)//py
    need(w>0 and h>0,'no complete cells inside grid')
    crop=im[oy:oy+h*py,ox:ox+w*px]
    cells=crop.reshape(h,py,w,px,4).transpose(0,2,1,3,4).reshape(h,w,px*py,4)
    rgba=np.median(cells,axis=2).astype(np.uint8)
    visible=cells[:,:,:,3]>=32
    # Robust RGBA color independent of arbitrary invisible RGB.
    colors=np.where(visible[:,:,:,None],cells[:,:,:,:3],np.nan)
    relevant=visible.any(2)
    rgba[:,:,:3]=0
    rgba[relevant,:3]=np.rint(np.nanmedian(colors[relevant],axis=1)).astype(np.uint8)
    rgba[rgba[:,:,3]==0,:3]=0
    distance=np.max(np.abs(cells.astype(np.int16)-rgba[:,:,None]),axis=3)
    distance=np.where((cells[:,:,:,3]==0)&(rgba[:,:,None,3]==0),0,distance)
    samples=(distance<=18).mean(2)
    confidence=np.rint(samples*255).astype(np.uint8)
    summary={'status':'candidate','units':'source pixels','axes':[x,y],'native_size':[w,h],
             'crop':[ox,oy,w*px,h*py],'cells_low_support':int(np.sum(samples<.65)),
             'cell_support_threshold':.65,'confidence_is_calibrated_probability':False}
    if float((samples<.65).mean())>.25:
        return dict(summary,status='review',reason='too many internally inconsistent cells'),None,None
    return summary,rgba,confidence

def rawzip(path,files):
    fd,name=tempfile.mkstemp(prefix='.art-grid-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as raw:
            with ZipFile(raw,'w') as z:
                for k,v in sorted(files.items()):z.writestr(ZipInfo(k),v,compress_type=ZIP_DEFLATED)
            raw.flush();os.fsync(raw.fileno())
        os.link(name,path)
    finally:os.unlink(name)

def execute(source,out,asset,revision,mode):
    need(isinstance(asset,str) and re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,63}',asset),'invalid stable asset ID')
    need(not source.is_symlink() and source.stat().st_size<=24*1024*1024,'source exceeds byte budget')
    raw=source.read_bytes()
    need(sha(raw)==revision,'revision mismatch')
    with Image.open(io.BytesIO(raw)) as f:
        need(f.width*f.height<=2_000_000 and not f.is_animated,'unsupported source image')
        info=f.info;arr=np.asarray(f.convert('RGBA'))
    if info.get('icc_profile'):
        msg={'status':'review','reason':'convert embedded ICC into the project working space before grid estimation'}
        native=support=None
    else:msg,native,support=analyze(arr)
    receipt=dict(msg,operation='art.154',asset=asset,source_sha256=revision,mode=mode,mutates_original=False)
    files={}
    if native is not None:
        preview=np.repeat(np.repeat(native,4,0),4,1)
        need(preview.shape[0]*preview.shape[1]<=8_000_000,'preview budget exceeded')
        b=png(native);files.update({'candidate.png':b,'preview-nearest-4x.png':png(preview),'cell-support.png':png(support)})
        if native.shape[0]<=128 and native.shape[1]<=128:
            files['workbench.json']=json.dumps({'schema':'mossrail.creative-core/v1','workspace':'2d','active':'reconstructed',
                'documents':{'reconstructed':{'type':'MossCanvas','w':native.shape[1],'h':native.shape[0],'rgba':native.ravel().tolist()}}}).encode()
        receipt.update(candidate_sha256=sha(b),artifact_revision=sha(b),accepted=False,
           undo={'kind':'keep-original','sha256':revision,'original_in_bundle':mode=='apply'})
    if mode=='apply' and native is not None:
        files['original']=raw;files['native.png']=files['candidate.png'];receipt.update(accepted=True)
    files['report.json']=json.dumps(receipt,ensure_ascii=False,indent=2).encode()
    if out is not None:rawzip(out,files)
    return receipt

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path);p.add_argument('--output',type=Path)
    p.add_argument('--asset',required=True);p.add_argument('--expect',required=True);p.add_argument('--apply',action='store_true')
    a=p.parse_args()
    try:
        need(not a.apply or a.output is not None,'apply requires a new output archive')
        print(json.dumps(execute(a.source,a.output,a.asset,a.expect,'apply' if a.apply else 'dry-run'),ensure_ascii=False))
    except (ValueError,TypeError,OSError) as e:p.exit(2,'Mossrail Art Grid: '+str(e)+'\n')
