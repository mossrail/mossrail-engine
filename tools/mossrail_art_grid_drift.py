"""Art Intelligence §155: locate off-lattice edge residuals and local drift."""
import argparse,io,json
from pathlib import Path
import numpy as np
from PIL import Image
from mossrail_art_grid import edges,axis_fit,need,sha,png,rawzip

def i(x,a,b):return type(x) is int and a<=x<=b
def distance(k,phase,step):
    r=(k-phase)%step
    return np.minimum(r,step-r)
def scan(im,step,origin,window,threshold=.2,roi=None):
    need(im.ndim==3 and im.shape[2]==4 and im.shape[0]*im.shape[1]<=2_000_000,'invalid image')
    need(i(step,2,64) and len(origin)==2 and all(i(o,0,step-1) for o in origin),'invalid lattice')
    need(i(window,12,256) and .04<=threshold<=.8,'invalid detector threshold or window')
    h,w=im.shape[:2];g=edges(im);x0,y0,rw,rh=roi or [0,0,w,h]
    need(i(x0,0,w-1) and i(y0,0,h-1) and i(rw,1,w-x0) and i(rh,1,h-y0),'invalid region')
    region=np.zeros((h,w),bool);region[y0:y0+rh,x0:x0+rw]=True
    wanted=np.zeros((h,w),bool);count=[]
    for dim,a in enumerate(g):
        positions=np.arange(1,a.shape[1 if dim==0 else 0]+1)
        d=distance(positions,origin[dim],step)
        d=d[None,:] if dim==0 else d[:,None]
        region_edge=(region[:,1:]&region[:,:-1]) if dim==0 else (region[1:]&region[:-1])
        significant=(a>=threshold)&region_edge;bad=significant&(d>0)
        count.append({'off_grid_edges':int(bad.sum()),'valid_grid_edges':int((significant&~bad).sum()),
                      'mean_residual_source_px':float(np.sum(significant*d)/max(1,significant.sum()))})
        if dim==0:wanted[:,1:]|=bad
        else:wanted[1:]|=bad
    windows=[]
    stride=max(1,window//2)
    need(((rh+stride-1)//stride)*((rw+stride-1)//stride)<=4096,'window budget exceeded')
    for y in range(y0,y0+rh-window+1,stride):
        for x in range(x0,x0+rw-window+1,stride):
            bounds=[x,y,window,window]
            if not wanted[y:y+window,x:x+window].any():continue
            tile=im[y:y+window,x:x+window]
            a,b=edges(tile)
            details=[]
            for dim,(s,base) in enumerate(((a.sum(0),x),(b.sum(1),y))):
                r=axis_fit(s); k=np.arange(1,len(s)+1)+base
                # Use dominant residue at the supplied step even for short windows
                # where the alternative-period fit intentionally abstains.
                support=np.bincount(k%step,weights=s,minlength=step)
                local=int(support.argmax());ratio=float(support[local]/max(1e-12,np.sum(s)))
                change=local!=origin[dim] and ratio>=.55 and np.count_nonzero(s>.5)>=3
                alt=None
                if r is not None:
                    alt=dict(r,origin=(r['origin']+base)%r['step'])
                size=alt is not None and alt['step']!=step and alt['alignment']>=ratio+.10
                if change or size:details.append({'axis':'xy'[dim],'phase':local,'expected_phase':origin[dim],
                    'phase_changed':bool(change),'phase_support':round(ratio,4),'step_changed':bool(size),'alternative':alt})
            if details:windows.append({'region':bounds,'observations':details})
    return {'status':'violations' if wanted.any() else 'clear','units':'source pixels','grid':{'step':step,'origin':origin},
      'axes':count,'regions':windows,'mask_pixels':int(wanted.sum()),'threshold':threshold,'region':[x0,y0,rw,rh]},wanted

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('profile',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    try:
        cfg=json.loads(a.profile.read_text());need(a.source.stat().st_size<=24*1024*1024,'source exceeds byte budget')
        b=a.source.read_bytes();need(sha(b)==cfg['expect'],'stale image revision')
        need(isinstance(cfg['asset'],str) and 0<len(cfg['asset'])<=64,'invalid asset ID')
        with Image.open(io.BytesIO(b)) as f:
            need(f.width*f.height<=2_000_000 and not f.is_animated,'unsupported source')
            im=np.array(f.convert('RGBA'))
        res,mask=scan(im,cfg['step'],cfg['origin'],cfg['window'],cfg.get('threshold',.2),cfg.get('region'))
        vis=im.copy();vis[mask]=[255,40,106,255]
        res.update(operation='art.155',asset=cfg['asset'],revision=sha(b),mutates_original=False)
        rawzip(a.output,{'violations.png':png(mask.astype(np.uint8)*255),'preview.png':png(vis),
          'report.json':json.dumps(res,ensure_ascii=False,indent=2).encode()})
        print(json.dumps(res,ensure_ascii=False))
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Mossrail Grid Drift: '+str(e)+'\n')
if __name__=='__main__':main()
