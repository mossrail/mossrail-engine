"""§175: compare composition and framing across known camera states."""
import argparse,io,json
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from mossrail_art_clusters import read
from mossrail_art_grid import need,rawzip,sha
from mossrail_art_palette_registry import name
from mossrail_art_silhouette import luminance

def measure(im,j):
    h,w=im.shape[:2];l=luminance(im[:,:,:3]);alpha=im[:,:,3].astype(float)/255
    # Relative visual mass: absolute difference from declared backdrop or robust median.
    neutral=j.get('background_luminance',float(np.median(l)));need(0<=neutral<=1,'invalid reference luminance')
    k=(np.abs(l-neutral)+.02)*alpha;t=float(k.sum());need(t>1e-8,'empty composition')
    Y,X=np.indices(k.shape)
    pos=[float(((U+.5)*k).sum()/t/d) for U,d in ((X,w),(Y,h))]
    mass=[float(k[yy:yy2,xx:xx2].sum()/t) for yy,yy2 in ((0,h//2),(h//2,h)) for xx,xx2 in ((0,w//2),(w//2,w))]
    zones=[];cuts=[]
    for r in j['focus']:
        id=name(r['id']);x,y,W,H=r['region']
        need(all(type(a) is int for a in r['region']) and W>0 and H>0 and abs(x)<=4*w and abs(y)<=4*h and W<=8*w and H<=8*h,'invalid annotated focus rectangle')
        x0,y0=max(0,min(w,x)),max(0,min(h,y));x1,y1=max(0,min(w,x+W)),max(0,min(h,y+H))
        n=max(0,x1-x0)*max(0,y1-y0);allowed=r.get('min_visible_fraction',1)
        need(0<=allowed<=1,'invalid visibility threshold')
        fraction=n/(W*H)
        m=float(k[y0:y1,x0:x1].sum()/t)
        zones.append({'id':id,'rect':r['region'],'visible_fraction':fraction,'mass_fraction':m,
                      'normalized_center':[(x+W*.5)/w,(y+H*.5)/h]})
        if fraction+1e-12<allowed:cuts.append(id)
    b=j.get('max_center_offset',.32);need(0<=b<=1,'invalid balance tolerance')
    dist=float(np.linalg.norm(np.asarray(pos)-.5))
    return {'size':[w,h],'aspect':w/h,'mass_center':pos,'mass_quadrants':mass,'center_offset':dist,
      'off_balance_for_profile':dist>b,'focus':zones,'cropped_focus':cuts,
      'status':'review' if cuts or dist>b else 'confirmed-under-profile'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:
        d=json.loads(a.job.read_text());root=a.job.resolve().parent; need(2<=len(d['views'])<=12,'camera-state quota')
        report={};files={}
        for v in d['views']:
            k=name(v['id']);f=(root/v['path']).resolve();need(k not in report and f.is_relative_to(root),'repeated or outside view')
            b,a0=read(f);need(sha(b)==v['sha256'],'view revision mismatch')
            q=measure(a0,v);report[k]=dict(q,state=v['state'],sha256=sha(b))
            im=Image.fromarray(a0);draw=ImageDraw.Draw(im)
            for r in q['focus']:
                x,y,w,h=r['rect'];draw.rectangle((x,y,x+w-1,y+h-1),outline=(234,78,110) if r['id'] in q['cropped_focus'] else (60,218,186))
            x,y=(int(c*s) for c,s in zip(q['mass_center'],q['size']));draw.ellipse((x-3,y-3,x+3,y+3),outline=(250,193,66))
            s=io.BytesIO();im.save(s,format='PNG');files[k+'.png']=s.getvalue()
        rec={'operation':'art.175','views':report,'units':'normalized mass and native focus rectangles',
             'scope':'framing and balance proxy against explicit creative thresholds; no subjective quality claim'}
        files['report.json']=json.dumps(rec,indent=2).encode();rawzip(a.out,files)
        print(json.dumps({'views':len(report),'review':sum(q['status']=='review' for q in report.values())}))
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Composition: '+str(e)+'\n')
if __name__=='__main__':main()
