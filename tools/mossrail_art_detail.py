"""§172: local edge density, entropy and high-frequency detail budget."""
import argparse,collections,io,json
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import binary_erosion
from mossrail_art_silhouette import luminance
from mossrail_art_clusters import read
from mossrail_art_grid import need,sha,rawzip,png

def measure(im,roi,threshold=.06):
    x,y,w,h=roi
    need(all(type(v) is int for v in roi) and w>=4 and h>=4 and 0<=x<x+w<=im.shape[1] and 0<=y<y+h<=im.shape[0] and w*h<=131072,'invalid detail region')
    a=im[y:y+h,x:x+w]
    L=luminance(a[:,:,:3]);m=a[:,:,3]>=128
    need(np.count_nonzero(m)>=4,'empty detail sample')
    edges=0;total=0
    for k in (0,1):
        active=m[1:]&m[:-1] if k==0 else m[:,1:]&m[:,:-1]
        delta=np.abs(np.diff(L,axis=k));edges+=int(np.sum((delta>threshold)&active));total+=int(active.sum())
    n=np.histogram(L[m],bins=16,range=(0,1))[0];p=n[n>0]/n.sum()
    entropy=float(np.sum(-p*np.log2(p)))
    # Fill transparent pixels with the sample median so cutout edges are not treated as detail.
    filled=np.where(m,L,np.median(L[m]));centered=filled-filled.mean()
    power=np.abs(np.fft.rfft2(centered))**2
    freq=np.sqrt(np.fft.fftfreq(h)[:,None]**2+np.fft.rfftfreq(w)[None,:]**2)
    # Restore energy represented by conjugate columns omitted in the RFFT.
    power[:,1:]*=2
    if w%2==0:power[:,-1]*=.5
    fraction=float(power[freq>=.25].sum()/max(1e-12,power.sum()))
    return {'edge_density':edges/max(1,total),'luma_entropy_bits16':entropy,'high_frequency_energy_fraction':fraction,'edge_pairs':total}

def simplify(im,selection,protect,settings):
    mask=selection&~protect
    eligible=binary_erosion(mask,structure=np.ones((3,3),bool))
    opaque=im[:,:,3]==255
    eligible&=binary_erosion(opaque,structure=np.ones((3,3),bool))
    out=im.copy();ops=[]
    for y,x in zip(*np.nonzero(eligible)):
        p=tuple(map(int,im[y,x]));n=im[y-1:y+2,x-1:x+2].reshape(-1,4)
        hist=collections.Counter(tuple(map(int,v)) for i,v in enumerate(n) if i!=4)
        dominant,t=max(hist.items(),key=lambda q:(q[1],q[0]))
        if dominant!=p and t>=settings.get('min_neighbors',6):
            out[y,x]=dominant;ops.append({'xy':[int(x),int(y)],'before':p,'after':dominant})
    return out,ops
def compare(im,out,boxes,threshold):
    rows=[]
    for b in boxes:
        first=measure(im,b['region'],threshold);last=measure(out,b['region'],threshold)
        rows.append({'id':b['id'],'region':b['region'],'before':first,'after':last})
    return rows
def protect_mask(a,shape):
    need(a.shape==shape and np.all(a[:,:,3]==255) and np.all(a[:,:,:3]==a[:,:,0,None]) and
         np.all((a[:,:,0]==0)|(a[:,:,0]==255)),'invalid binary mark mask')
    return a[:,:,0]>0
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('out',type=Path);p.add_argument('--apply',action='store_true');a=p.parse_args()
    try:
        r=json.loads(a.job.read_text());root=a.job.resolve().parent
        def entry(ref):
            p=(root/ref['path']).resolve();need(p.is_relative_to(root),'file outside workspace')
            b,im=read(p);need(sha(b)==ref['sha256'],'asset revision mismatch');return b,im
        raw,im=entry(r['asset']);need(im.shape[0]*im.shape[1]<=131072 and 1<=len(r['regions'])<=30,'detail job budget')
        protect=protect_mask(entry(r['protect'])[1],im.shape);sel=protect_mask(entry(r['selection'])[1],im.shape)
        neighbors=r.get('min_neighbors',6);th=r.get('edge_threshold',.06)
        need(type(neighbors) is int and 5<=neighbors<=8 and .01<=th<=.4,'invalid detail threshold')
        out,ops=simplify(im,sel,protect,r)
        need(np.array_equal(im[protect|~sel],out[protect|~sel]),'focus or outside region modified')
        checks=compare(im,out,r['regions'],th)
        if 'background' in r:
            b=entry(r['background'])[1];need(b.shape==im.shape and np.all(b[:,:,3]==255),'background does not share opaque project plane')
        else:b=np.full_like(im,[24,31,46,255])
        W,H=im.shape[1::-1];view=Image.new('RGBA',(W*2,H));B=Image.fromarray(b)
        for i,x in enumerate((im,out)):view.paste(Image.alpha_composite(B,Image.fromarray(x)),(i*W,0))
        v=io.BytesIO();view.save(v,format='PNG')
        result=png(out);report={'operation':'art.172','asset':r['asset']['id'],'source_sha256':sha(raw),'proposal_sha256':sha(result),'applied':a.apply,
            'protected_pixels':int(protect.sum()),'operations':ops,'regions':checks,'scope':'explicit masks and neighborhood majority; no automatic judgment of art intent'}
        files={'report.json':json.dumps(report,indent=2).encode(),'preview-context.png':v.getvalue(),'candidate.png':result}
        if a.apply:files.update({'original.png':raw,'result.png':result})
        rawzip(a.out,files);print(json.dumps({'pixels_simplified':len(ops),'protected_pixels':int(protect.sum())}))
    except (ValueError,KeyError,TypeError,OSError) as e:p.exit(2,'Art Detail: '+str(e)+'\n')
if __name__=='__main__':main()
