"""§164: compare declared material regions under labeled lighting."""
import argparse,io,json
from pathlib import Path
import numpy as np
from PIL import Image
from mossrail_art_clusters import read
from mossrail_art_grid import need,png,rawzip,sha
from mossrail_art_colorimetry import oklab,decode
MATERIALS={'wood','stone','metal','water','skin'}
FEATURES=('luma_p10','luma_p50','luma_p90','edge_l1','lit_delta','shadow_delta','chroma_median')
def box(im,b):
    x,y,w,h=b
    need(all(type(i) is int for i in b) and 0<=x<x+w<=im.shape[1] and 0<=y<y+h<=im.shape[0] and w*h<=65536,'invalid material rectangle')
    a=im[y:y+h,x:x+w]
    need(np.count_nonzero(a[:,:,3]==255)>=8,'no solid material sample')
    return a

def signature(im,r):
    patch=box(im,r['box']);p=patch[:,:,:3].astype(float)/255
    l=np.where(p<=.04045,p/12.92,((p+.055)/1.055)**2.4)@[.2126,.7152,.0722]
    keep=patch[:,:,3]==255; values=l[keep];appearance=patch[:,:,:3][keep]
    # Appearance is weighted by frequency of actually present pixels.
    colors,n=np.unique(appearance,axis=0,return_counts=True)
    need(len(colors)<=4096,'too many unique material samples')
    chroma=np.array([np.linalg.norm(oklab(decode(q.astype(float)/255))[1:]) for q in colors]);order=np.argsort(chroma)
    med=float(chroma[order][np.searchsorted(np.cumsum(n[order]),(n.sum()+1)//2)])
    mean=float(np.median(values))
    features={}
    for key in ('lit','shadow'):
        q=box(im,r[key]);qx,qy,qw,qh=r[key];x,y,w,h=r['box']
        need(x<=qx and y<=qy and qx+qw<=x+w and qy+qh<=y+h,'light witnesses must be inside material')
        c=q[:,:,:3].astype(float)/255;c=np.where(c<=.04045,c/12.92,((c+.055)/1.055)**2.4)
        features[key+'_delta']=float(np.median((c@[.2126,.7152,.0722])[q[:,:,3]==255])-mean)
    edges=[]
    for key in [0,1]:
        d=np.abs(np.diff(l,axis=key));m=(keep[1:]&keep[:-1]) if key==0 else (keep[:,1:]&keep[:,:-1])
        if m.any():edges.append(float(np.mean(d[m])))
    return dict(zip(FEATURES[:3],map(float,np.quantile(values,[.1,.5,.9]))),edge_l1=float(np.mean(edges)) if edges else 0.,
                chroma_median=med,**features)
def panel(images,observations):
    tiles=[box(im,r['box']) for im,r in zip(images,observations)]
    out=np.zeros((max(a.shape[0] for a in tiles),sum(a.shape[1] for a in tiles)+len(tiles)-1,4),np.uint8)
    x=0
    for a in tiles:
        h,w=a.shape[:2];out[:h,x:x+w]=a;x+=w+1
    return out
def compare(ref,image,kind,limits):
    need(kind in MATERIALS and set(limits)==set(FEATURES) and all(type(v) in (int,float) and .001<=v<=1 for v in limits.values()),'invalid material thresholds')
    dif={k:abs(ref[k]-image[k]) for k in FEATURES}
    return {'material':kind,'status':'flagged' if any(dif[k]>limits[k] for k in FEATURES) else 'consistent-with-profile',
            'difference':dif,'violations':[k for k in FEATURES if dif[k]>limits[k]]}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:
        j=json.loads(a.job.read_text())
        mat=j['material']; need(mat in MATERIALS and len(j['observations']) in range(2,17),'invalid material or observation count')
        root=a.job.resolve().parent;images=[];sig=[];pins=[]
        for r in j['observations']:
            path=(root/r['path']).resolve();need(path.is_relative_to(root) and isinstance(r['id'],str) and 0<len(r['id'])<=64,'invalid observation')
            b,im=read(path);need(sha(b)==r['sha256'],'material image revision differs')
            images.append(im);sig.append(signature(im,r));pins.append({'id':r['id'],'sha256':sha(b)})
        response=[dict(compare(sig[0],d,mat,j['thresholds']),**p) for p,d in zip(pins[1:],sig[1:])]
        report={'operation':'art.164','material':mat,'reference':pins[0],'observations':pins,'measurements':sig,'comparisons':response,
                'units':{'luma':'relative linear sRGB luminance','chroma':'OKLab opponent-plane norm','edge':'mean neighboring luminance step'},
                'scope':'labeled opaque material regions, not automatic material recognition'}
        rawzip(a.out,{'report.json':json.dumps(report,indent=2).encode(),'preview.png':png(panel(images,j['observations']))})
        print(json.dumps({'results':[q['status'] for q in response]}))
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Materials: '+str(e)+'\n')
if __name__=='__main__':main()
