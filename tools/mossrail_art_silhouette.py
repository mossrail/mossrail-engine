"""§170: silhouette discrimination and pure native-resolution background probes."""
import argparse,io,json
from pathlib import Path
from PIL import Image
import numpy as np
from scipy.ndimage import binary_erosion,distance_transform_edt
from mossrail_art_clusters import read
from mossrail_art_grid import need,png,rawzip,sha
from mossrail_art_palette_registry import name,rgba
from mossrail_art_identity import aligned

def luminance(color):
    o=color.astype(float)/255
    linear=np.where(o<=.04045,o/12.92,((o+.055)/1.055)**2.4)
    return linear@[.2126,.7152,.0722]

def profile(im,threshold):
    mask=im[:,:,3]>=threshold;edge=mask&~binary_erosion(mask)
    y,x=np.where(mask);need(len(x)>0,'silhouette absent')
    box=[int(x.min()),int(y.min()),int(x.max()+1),int(y.max()+1)]
    width=box[2]-box[0];height=box[3]-box[1]
    return {'bbox':box,'width':width,'height':height,'opaque_pixels':len(x),
           'occupancy':len(x)/(width*height),'outline_pixels':int(edge.sum())},mask,edge

def measure(A,B,backgrounds,threshold=128,limit=.14):
    need(A.shape==B.shape and type(threshold) is int and 1<=threshold<=255 and 0<=limit<=1,'invalid panel options')
    a,m,p=profile(A,threshold);b,n,q=profile(B,threshold)
    iou=float((m&n).sum()/(m|n).sum())
    distance=float((distance_transform_edt(~p)[q].mean()+distance_transform_edt(~q)[p].mean())/2)
    h,w=m.shape;out=Image.new('RGBA',(2*w,(1+len(backgrounds))*h),(26,34,50,255))
    for i,edges in enumerate((p,q)):
        arr=np.zeros((h,w,4),np.uint8);arr[edges]=[255,248,240,255];out.alpha_composite(Image.fromarray(arr),(i*w,0))
    back=[]
    for j,bg in enumerate(backgrounds):
        v=rgba(bg) if isinstance(bg,str) else None
        if v is not None:
            need(v[3]==255,'background must be opaque');plate=Image.new('RGBA',(w,h),v)
        else:
            need(bg.shape==A.shape and np.all(bg[:,:,3]==255),'background must be opaque and match native geometry');plate=Image.fromarray(bg)
        L=luminance(np.asarray(plate)[:,:,:3])
        record=[]
        for k,(im,edges) in enumerate(((A,p),(B,q))):
            tile=Image.alpha_composite(plate,Image.fromarray(im));lum=luminance(np.asarray(tile)[:,:,:3])
            d=(np.maximum(lum[edges],L[edges])+.05)/(np.minimum(lum[edges],L[edges])+.05)
            record.append({'median_outline_contrast':float(np.median(d)),'below_2_to_1_fraction':float((d<2).mean())})
            out.paste(tile,(k*w,(j+1)*h))
        back.append(record)
    buffer=io.BytesIO();out.save(buffer,format='PNG')
    report={'left':a,'right':b,'intersection_over_union':iou,'dissimilarity':1-iou,'chamfer_outline_px':distance,
            'verdict':'silhouette-distinct-at-profile' if 1-iou>=limit else 'too-similar-at-profile',
            'background_checks':back,'comparison_threshold':limit,'coordinates':'native pixels, aligned by supplied pivot'}
    return report,png(m.astype(np.uint8)*255),png(n.astype(np.uint8)*255),buffer.getvalue()
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:
        job=json.loads(a.job.read_text());root=a.job.resolve().parent
        w,h=job['size'];need(type(w) is int and type(h) is int and 2<=w<=512 and 2<=h<=512,'invalid panel dimensions')
        anchor=job['anchor'];need(len(anchor)==2 and all(type(x) is int and 0<=x<=n for x,n in zip(anchor,[w,h])),'invalid panel pivot')
        def opened(r):
            p=(root/r['path']).resolve();need(p.is_relative_to(root),'image outside asset folder');b,im=read(p)
            need(sha(b)==r['sha256'],'source pin differs');return im
        left,right=job['left'],job['right']
        A,B=[aligned(opened(r),r['pivot'],w,h,anchor) for r in (left,right)]
        bg=job['backgrounds'];need(2<=len(bg)<=8,'background comparisons quota')
        backgrounds=[opened(r) if isinstance(r,dict) else r for r in bg]
        r,m,n,preview=measure(A,B,backgrounds,job.get('threshold',128),job.get('min_dissimilarity',.14))
        r.update(operation='art.170',left_asset=name(left['id']),right_asset=name(right['id']),left_revision=left['sha256'],
                 right_revision=right['sha256'],scope='shape and local contrast only; not a human identification test')
        rawzip(a.out,{'report.json':json.dumps(r,indent=2).encode(),'left-mask.png':m,'right-mask.png':n,'preview.png':preview})
        print(json.dumps({'verdict':r['verdict'],'iou':r['intersection_over_union']}))
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Silhouette: '+str(e)+'\n')
if __name__=='__main__':main()
