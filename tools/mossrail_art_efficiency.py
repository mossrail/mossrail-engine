"""Art 192: cached deterministic local color generation with measured costs."""
import argparse,json,time
from pathlib import Path
import numpy as np
from mossrail_art_grid import need,png,rawzip,sha
from mossrail_art_identity import image
from mossrail_art_palette_registry import canonical,name
from mossrail_art_colorimetry import M1,M2

def labs_for(rows):
    s=rows.astype(float)/255
    linear=np.where(s<=.04045,s/12.92,((s+.055)/1.055)**2.4)
    return np.cbrt(linear @ M1.T) @ M2.T

VERSION='mossrail-art-192/1'
def generate(src,cfg,dense):
    h,w=src.shape[:2];x,y,a,b=cfg['region']; pal=np.asarray(cfg['palette'],dtype=np.uint8)
    region=src[y:y+b,x:x+a];data=src if dense else region
    flat=data[:,:,:3].reshape(-1,3)
    if dense:rgb=flat; inverse=None
    else:rgb,inverse=np.unique(flat,return_inverse=True,axis=0);inverse=inverse.reshape(-1)
    labs=labs_for(rgb)
    colors=labs_for(pal);idx=np.empty(len(rgb),np.int32)
    loss=np.empty(len(rgb),float)
    for i in range(0,len(rgb),4096):
        diff=(labs[i:i+4096,None,:]-colors[None,:,:])**2
        dist=diff.sum(axis=2);at=np.argmin(dist,axis=1)
        idx[i:i+4096]=at;loss[i:i+4096]=dist[np.arange(len(at)),at]
    out=src.copy()
    if dense:
        value=pal[idx].reshape(h,w,3)[y:y+b,x:x+a]
        losses=loss.reshape(h,w)[y:y+b,x:x+a]
    else:
        value=pal[idx[inverse]].reshape(b,a,3);losses=loss[inverse].reshape(b,a)
    active=region[:,:,3]>0
    out[y:y+b,x:x+a,:3][active]=value[active]
    metric=float(np.sqrt(losses[active]).mean()) if active.any() else 0.
    return out,metric,len(rgb)
def timed(fn):
    w=time.perf_counter_ns();c=time.process_time_ns();v=fn()
    return v,dict(wall_ns=time.perf_counter_ns()-w,cpu_ns=time.process_time_ns()-c,gpu_ns=None,energy_joules=None)
def cached(directory,key,im,cfg):
    f=directory/(key+'.zip')
    import zipfile,io
    from PIL import Image
    if f.exists():
        need(f.is_file() and not f.is_symlink() and f.stat().st_size<=8_000_000,'invalid cache record')
        with zipfile.ZipFile(f) as z:
            need(set(z.namelist())=={'meta.json','out.png'} and all(n.file_size<=8_000_000 for n in z.infolist()),'cache archive limits')
            m=json.loads(z.read('meta.json'));data=z.read('out.png')
        need(m['key']==key and m['png_sha256']==sha(data),'cache content integrity mismatch')
        with Image.open(io.BytesIO(data)) as p:
            need(p.size==im.shape[1::-1],'cached raster geometry mismatch')
            r=np.asarray(p.convert('RGBA'))
        need(m['rgba_sha256']==sha(r.tobytes()),'cached pixels altered')
        return r,m['loss'],0,True
    r,l,n=generate(im,cfg,False);data=png(r)
    m={'key':key,'png_sha256':sha(data),'rgba_sha256':sha(r.tobytes()),'loss':l}
    try:rawzip(f,{'meta.json':canonical(m),'out.png':data})
    except FileExistsError:pass
    return r,l,n,False
def run(root,cache,d,out):
    need(cache.is_dir() and not cache.is_symlink(),'cache must be an existing private directory')
    budget=d['max_attempts'];jobs=d['batch'];need(type(budget) is int and 1<=budget<=32 and 1<=len(jobs)<=budget,'batch exceeds attempt limit')
    report=[];files={};seen=set();pixels=0
    for q in jobs:
        k=name(q['id']);need(k not in seen,'duplicate batch ID');seen.add(k)
        src=image(root,q['source']);h,w=src.shape[:2];pixels+=h*w;need(pixels<=4_000_000,'batch pixel budget')
        cfg={key:q[key] for key in ('region','palette')};x,y,a,b=cfg['region'];palette=cfg['palette']
        need(all(type(n) is int for n in cfg['region']) and 0<=x<x+a<=w and 0<=y<y+b<=h,'bad region')
        need(2<=len(palette)<=64 and all(len(c)==3 and all(type(v) is int and 0<=v<=255 for v in c) for c in palette),'invalid palette')
        key=sha(canonical({'version':VERSION,'source':q['source']['sha256'],'parameters':cfg}))
        (r,l,n,hit),new=timed(lambda:cached(cache,key,src,cfg));comparison=None
        if d.get('compare_dense',False):
            (ref,loss,count),old=timed(lambda:generate(src,cfg,True))
            need(np.array_equal(r,ref) and abs(l-loss)<1e-10,'regional generation differs from dense baseline')
            comparison={**old,'samples':count,'mean_oklab_loss':loss,'exact_rgba':True}
        report.append(dict(id=k,key=key,hit=hit,optimized={**new,'samples':n,'mean_oklab_loss':l},
           dense=comparison,region=cfg['region'],rgba_sha256=sha(r.tobytes())))
        files[f'outputs/{k}.png']=png(r)
    r=dict(operation='art.192',implementation=VERSION,attempts=len(jobs),results=report,
      scope='CPU-only local palette generation, no external model, GPU or energy not measured')
    rawzip(out,{**files,'report.json':canonical(r)});return r
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('cache',type=Path);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:run(a.root.resolve(),a.cache.resolve(),json.loads(a.job.read_text()),a.out)
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Efficiency: '+str(e)+'\n')
