"""§160: diagnose periodic dithering and diffuse only within material IDs."""
import argparse,io,json,math
from pathlib import Path
import numpy as np
from PIL import Image
from mossrail_art_clusters import read
from mossrail_art_grid import need,sha,png,rawzip

BAYER=np.array([[0,8,2,10],[12,4,14,6],[3,11,1,9],[15,7,13,5]],float)
def metrics(a,active):
    v=np.dot(a[:,:,:3],[.2126,.7152,.0722])/255
    density=float(active.mean())
    hist=np.unique(a[active,:3],axis=0,return_counts=True)[1]
    ratio=float(hist.min()/hist.sum()) if len(hist)==2 else None
    # Oscillation is adjacency contrast; recurrence compares pairs at a lag.
    adj=[]
    for axis in [0,1]:
        A=np.take(v,range(v.shape[axis]-1),axis=axis);B=np.take(v,range(1,v.shape[axis]),axis=axis)
        q=np.take(active,range(v.shape[axis]-1),axis=axis)&np.take(active,range(1,v.shape[axis]),axis=axis)
        if q.any():adj.append(float(np.abs(A-B)[q].mean()))
    recurrence={}
    for k in [2,3,4,8]:
        terms=[]
        for axis in [0,1]:
            n=v.shape[axis]
            if n<=k:continue
            m=np.take(active,range(n-k),axis=axis)&np.take(active,range(k,n),axis=axis)
            if m.any():
                residual=(np.take(v,range(n-k),axis=axis)-np.take(v,range(k,n),axis=axis))
                terms.append(float(np.abs(residual)[m].mean()))
        if terms:recurrence[str(k)]=round(float(np.mean(terms)),6)
    texture=float(np.mean(adj)) if adj else 0.
    return {'active_density':density,'colors':len(hist),'two_color_minority_fraction':ratio,'neighbor_luma_noise':texture,
       'mean_luma_residual_at_lags':recurrence,'period_candidates':[int(k) for k,m in recurrence.items() if texture>.025 and m<texture*.25]}
def dither(src,mat,palettes,region,kind):
    h,w=src.shape[:2];x,y,rw,rh=region
    need(kind in ('bayer','diffusion') and mat.shape==(h,w) and 0<=x<x+rw<=w and 0<=y<y+rh<=h and rw*rh<=131072,'invalid dither job')
    pal={}
    for k,q in palettes.items():
        m=int(k);need(1<=m<=255 and 2<=len(q)<=32 and all(isinstance(v,list) and len(v)==3 and all(type(t) is int and 0<=t<=255 for t in v) for v in q),'invalid palette')
        need(m not in pal and len(set(map(tuple,q)))==len(q),'duplicate palette')
        pal[m]=np.array(q,dtype=float)
    active=np.zeros((h,w),bool);active[y:y+rh,x:x+rw]=True;active&=(src[:,:,3]==255)&np.isin(mat,list(pal))
    result=src.copy();err=np.zeros((h,w,3),np.float32)
    for j in range(y,y+rh):
        for i in range(x,x+rw):
            if not active[j,i]:continue
            p=pal[int(mat[j,i])]
            rgb=np.clip(src[j,i,:3].astype(float)+err[j,i],0,255)
            order=np.argsort(np.sum((p-rgb)**2,axis=1),kind='stable')
            if kind=='bayer':
                a,b=p[order[0]],p[order[1]]
                axis=b-a;t=float(np.dot(rgb-a,axis)/np.dot(axis,axis))
                v=b if t>(BAYER[j%4,i%4]+.5)/16 else a
            else:v=p[order[0]]
            result[j,i,:3]=v
            if kind=='diffusion':
                e=rgb-v
                for dx,dy,k in [(1,0,7),(-1,1,3),(0,1,5),(1,1,1)]:
                    u,v0=i+dx,j+dy
                    if 0<=u<w and 0<=v0<h and active[v0,u] and mat[v0,u]==mat[j,i]:err[v0,u]+=e*(k/16)
    return result,active
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('job',type=Path);p.add_argument('out',type=Path);p.add_argument('--apply',action='store_true');a=p.parse_args()
    try:
        q=json.loads(a.job.read_text());b,im=read(a.source)
        need(sha(b)==q['expect'] and isinstance(q['asset'],str) and 0<len(q['asset'])<=64,'invalid asset revision')
        mask=q['materials'];m=Path(mask['path']);need(not m.is_absolute() and '..' not in m.parts,'material map must be local')
        raw,ids=read(a.job.resolve().parent/m)
        need(sha(raw)==mask['sha256'] and ids.shape==im.shape and np.all(ids[:,:,:3]==ids[:,:,0,None]) and np.all(ids[:,:,3]==255),'material map mismatch')
        c,s=dither(im,ids[:,:,0],q['palettes'],q.get('region',[0,0,im.shape[1],im.shape[0]]),q['method'])
        need(np.array_equal(c[~s],im[~s]) and np.array_equal(c[:,:,3],im[:,:,3]),'edit leaked or modified alpha')
        after=png(c)
        r={'operation':'art.160','asset':q['asset'],'before_sha256':sha(b),'after_sha256':sha(after),
           'material_map_sha256':sha(raw),'method':q['method'],'source':metrics(im,s),'candidate':metrics(c,s),
           'changed_pixels':int(np.any(im!=c,2).sum()),'outside_unchanged':True,'status':'applied' if a.apply else 'proposed'}
        f={'report.json':json.dumps(r,indent=2).encode(),'candidate.png':after}
        if a.apply:f.update({'original.png':b,'result.png':after})
        rawzip(a.out,f);print(json.dumps(r))
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Dither: '+str(e)+'\n')
if __name__=='__main__':main()
