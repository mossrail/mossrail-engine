"""§168: versioned character identity, registered pose references and markers."""
import argparse,io,json
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from mossrail_art_clusters import read
from mossrail_art_palette_registry import canonical,rgba,name
from mossrail_art_grid import need,sha,rawzip

def image(root,r):
    p=(root/r['path']).resolve();need(p.is_relative_to(root),'identity asset must remain inside workspace')
    raw,a=read(p);need(sha(raw)==r['sha256'],'identity source pin differs');return a
def aligned(im,anchor,w,h,center):
    x,y=anchor
    need(type(x) is int and type(y) is int and 0<=x<=im.shape[1] and 0<=y<=im.shape[0],'invalid pose pivot')
    d=center[0]-x;e=center[1]-y
    n=np.zeros((h,w,4),np.uint8)
    xx,yy=max(0,d),max(0,e);X,Y=min(w,d+im.shape[1]),min(h,e+im.shape[0])
    need(X>xx and Y>yy,'aligned reference outside identity canvas')
    n[yy:Y,xx:X]=im[yy-e:Y-e,xx-d:X-d]
    need(np.count_nonzero(n[:,:,3]>=128)==np.count_nonzero(im[:,:,3]>=128),'alignment cuts silhouette, enlarge canvas')
    return n
def bounds(mask):
    y,x=np.nonzero(mask);need(len(x)>0,'empty silhouette')
    return len(x),int(x.max()-x.min()+1),int(y.max()-y.min()+1)
def count(a,r):
    x,y,w,h=r['rect']
    need(all(type(i) is int for i in r['rect']) and 0<=x<x+w<=a.shape[1] and 0<=y<y+h<=a.shape[0],'identity marker outside canvas')
    allowed=[rgba(v) for v in r['colors']]
    need(1<=len(allowed)<=32,'invalid marker colors')
    region=a[y:y+h,x:x+w]; hit=np.zeros((h,w),bool)
    tol=r.get('byte_tolerance',0)
    need(type(tol) is int and 0<=tol<=24,'invalid marker tolerance')
    for v in allowed:hit|=np.all(np.abs(region.astype(np.int16)-v)<=tol,axis=2)&(region[:,:,3]>0)
    return int(hit.sum())
def compare(a,b,markers,policy):
    m=a[:,:,3]>=128;n=b[:,:,3]>=128
    iou=float((m&n).sum()/max(1,(m|n).sum()))
    aa,aw,ah=bounds(m);ba,bw,bh=bounds(n)
    ratios=[ba/aa,bw/aw,bh/ah];low,hi=policy.get('proportion_ratio',[.7,1.35]);minimum=policy.get('min_iou',.55)
    need(0<=minimum<=1 and .1<=low<=1<=hi<=5,'invalid silhouette tolerance')
    rows=[]
    for r in markers:
        k=name(r['id']);need(r['kind'] in ('mark','accessory','identity-color'),'invalid marker role')
        old=count(a,r);now=count(b,r);limit=r.get('min_fraction',.65)
        need(0<limit<=1 and old>=r.get('min_reference_pixels',1),'reference does not demonstrate the declared identity marker')
        rows.append({'id':k,'kind':r['kind'],'reference_pixels':old,'candidate_pixels':now,'fraction':now/old,'lost':now/old<limit,'rect':r['rect']})
    return {'silhouette_iou':iou,'ratios_area_width_height':ratios,'markers':rows,
        'status':'review' if iou<minimum or any(v<low or v>hi for v in ratios) or any(r['lost'] for r in rows) else 'consistent-with-reference'}
def run(root,d,j):
    need(sha(canonical(d))==j['identity_revision'] and type(d['version']) is int and d['version']>=1,'stale identity card')
    w,h=d['canvas_size'];cx,cy=d['anchor']
    need(type(w) is int and type(h) is int and 16<=w<=512 and 16<=h<=512 and type(cx) is int and type(cy) is int and 0<=cx<=w and 0<=cy<=h,'invalid identity canvas')
    refs=d['references'][j['direction']][j['pose']]
    A=aligned(image(root,refs),refs['pivot'],w,h,[cx,cy]);candidate=j['candidate']
    B=aligned(image(root,candidate),candidate['pivot'],w,h,[cx,cy])
    r=compare(A,B,refs.get('markers',[]),d.get('policy',{}))
    r.update(operation='art.168',identity=name(d['id']),version=d['version'],direction=j['direction'],pose=j['pose'],
      reference_sha256=refs['sha256'],candidate_sha256=candidate['sha256'],identity_revision=j['identity_revision'])
    view=Image.new('RGBA',(w*2,h));view.paste(Image.fromarray(A),(0,0));view.paste(Image.fromarray(B),(w,0))
    dr=ImageDraw.Draw(view)
    for q in r['markers']:
        x,y,b,h0=q['rect'];dr.rectangle((w+x,y,w+x+b-1,y+h0-1),outline=(247,80,113) if q['lost'] else (70,248,190))
    out=io.BytesIO();view.save(out,format='PNG')
    return r,out.getvalue()
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('identity',type=Path);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:
        d=json.loads(a.identity.read_text());j=json.loads(a.job.read_text());r,b=run(a.job.resolve().parent,d,j)
        rawzip(a.out,{'report.json':json.dumps(r,indent=2).encode(),'preview.png':b});print(json.dumps({'status':r['status']}))
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Identity: '+str(e)+'\n')
