"""§171: native-resolution marker contrast across pinned real backgrounds."""
import argparse,io,json
from pathlib import Path
from PIL import Image
from scipy.ndimage import binary_dilation,distance_transform_edt
import numpy as np
from mossrail_art_silhouette import luminance
from mossrail_art_clusters import read
from mossrail_art_grid import need,sha,rawzip
from mossrail_art_palette_registry import name

def review(asset,backgrounds,targets,minimum=1.8,minimum_gap=1):
    need(2<=len(backgrounds)<=8 and 1<=len(targets)<=48 and 1<=minimum<=21 and 0<=minimum_gap<=64,'invalid readability thresholds')
    h,w=asset.shape[:2];marks={};roles={}
    for r in targets:
        k=name(r['id']);role=name(r['role']);need(role in ('eye','weapon','hazard','pickup','other') and k not in marks,'unknown or repeated marker')
        x,y,W,H=r['region'];need(all(type(v) is int for v in r['region']) and 0<=x<x+W<=w and 0<=y<y+H<=h,'marker outside native raster')
        m=marks[k]=np.zeros((h,w),bool);roles[k]=role
        threshold=r.get('alpha_threshold',128);need(type(threshold) is int and 1<=threshold<=255,'invalid marker alpha threshold')
        m[y:y+H,x:x+W]=asset[y:y+H,x:x+W,3]>=threshold
        need(m.any(),'empty visible marker')
    gap={}
    for k,m in marks.items():
        other=np.zeros_like(m)
        for i,r in marks.items():
            if i!=k:other|=r
        distance=float(distance_transform_edt(~other)[m].min()) if other.any() else None
        gap[k]=distance
    witnesses=[];preview=Image.new('RGBA',(w*len(backgrounds),h))
    for i,bg in enumerate(backgrounds):
        need(bg.shape==asset.shape and np.all(bg[:,:,3]==255),'background is not opaque or does not share native raster')
        im=Image.alpha_composite(Image.fromarray(bg),Image.fromarray(asset))
        preview.paste(im,(i*w,0));display=luminance(np.asarray(im)[:,:,:3]);background=luminance(bg[:,:,:3])
        rows=[]
        for k,m in marks.items():
            ring=binary_dilation(m,iterations=1)&~m
            local=float(np.median(display[ring])) if ring.any() else 0.
            contrast=(np.maximum(display[m],local)+.05)/(np.minimum(display[m],local)+.05)
            backdrop=(np.maximum(display[m],background[m])+.05)/(np.minimum(display[m],background[m])+.05)
            q=float(np.quantile(contrast,.25));b=float(np.quantile(backdrop,.25));sep=gap[k]
            rows.append({'id':k,'role':roles[k],'visible_pixels':int(m.sum()),'local_contrast_p25':q,'backdrop_contrast_p25':b,
              'nearest_other_mark_px':sep,'status':'review' if q<minimum or (sep is not None and sep<minimum_gap) else 'passes-profile'})
        witnesses.append(rows)
    b=io.BytesIO();preview.save(b,format='PNG')
    return witnesses,b.getvalue()
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:
        d=json.loads(a.job.read_text());base=a.job.resolve().parent
        def read_pin(r):
            u=(base/r['path']).resolve();need(u.is_relative_to(base),'invalid source path')
            b,x=read(u);need(sha(b)==r['sha256'],'source pin mismatch');return x
        src=d['asset'];A=read_pin(src);need(A.shape[0]*A.shape[1]<=131072,'readability preview quota')
        bgs=[read_pin(x) for x in d['backgrounds']]
        report,view=review(A,bgs,d['targets'],d.get('minimum_contrast',1.8),d.get('minimum_gap_px',1))
        result={'operation':'art.171','asset':name(src['id']),'revision':src['sha256'],'native_size':list(A.shape[1::-1]),
                'backgrounds':[dict(sha256=b['sha256'],markers=r) for b,r in zip(d['backgrounds'],report)],
                'scope':'engine-side quantitative diagnostic, not proof of human recognition'}
        rawzip(a.out,{'report.json':json.dumps(result,indent=2).encode(),'preview-native.png':view})
        print(json.dumps({'backgrounds':len(bgs),'targets':len(d['targets'])}))
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Readability: '+str(e)+'\n')
if __name__=='__main__':main()
