"""§174: visual salience proxy against declared interactive priorities."""
import argparse,io,json,math
from pathlib import Path
from PIL import Image,ImageDraw
import numpy as np
from mossrail_art_clusters import read
from mossrail_art_grid import need,sha,rawzip
from mossrail_art_silhouette import luminance
from mossrail_art_palette_registry import name

ROLES={'threat','objective','hud','interactive','scenery','support'}
def hierarchy(im,d):
    h,w=im.shape[:2];L=luminance(im[:,:,:3]);rows={}; violations=[]
    weights=d.get('weights',{'contrast':.56,'size':.10,'center':.10,'detail':.24})
    need(set(weights)=={'contrast','size','center','detail'} and all(type(v) in (int,float) and 0<=v<=1 for v in weights.values())
         and abs(sum(weights.values())-1)<1e-8,'invalid weights')
    for item in d['elements']:
        k=name(item['id']);role=item['role'];x,y,rw,rh=item['region']
        need(role in ROLES and k not in rows and all(type(v) is int for v in item['region']) and 0<=x<x+rw<=w and 0<=y<y+rh<=h,'bad visual role or rectangle')
        p=L[y:y+rh,x:x+rw];radius=d.get('ring',3);need(type(radius) is int and 1<=radius<=32,'invalid surrounding ring')
        i,j=max(0,x-radius),max(0,y-radius);u,v=min(w,x+rw+radius),min(h,y+rh+radius)
        surround=L[j:v,i:u]; ring=np.ones(surround.shape,bool);ring[y-j:y-j+rh,x-i:x-i+rw]=False
        need(ring.any(),'no surrounding context for comparison')
        floor=float(np.median(surround[ring]));visual=np.abs(p-floor)
        contrast=float(np.quantile(visual,.85))
        edge=sum(float(np.abs(np.diff(p,axis=z)).mean()) for z in (0,1) if p.shape[z]>1)/2
        detail=min(1.,edge*5)
        size=min(1,math.sqrt(rw*rh/(w*h))*2)
        center=1-math.hypot((x+rw/2-w/2)/w,(y+rh/2-h/2)/h)/math.sqrt(.5)
        measures={'contrast':contrast,'size':size,'center':center,'detail':detail}
        score=sum(v*weights[k] for k,v in measures.items())
        rows[k]=dict(measures,id=k,role=role,region=[x,y,rw,rh],score=score)
    for r in d.get('priority_pairs',[]):
        a,b=r['important'],r['subordinate'];m=r.get('min_margin',0.)
        need(a!=b and a in rows and b in rows and isinstance(m,(float,int)) and 0<=m<=1,'invalid editorial priority')
        need(rows[a]['role']!='scenery','priority must belong to meaningful gameplay/UI role')
        delta=rows[a]['score']-rows[b]['score']
        if delta<m:violations.append({'important':a,'subordinate':b,'measured_margin':delta,'min_margin':m})
    return {'operation':'art.174','elements':sorted(rows.values(),key=lambda x:(-x['score'],x['id'])),
            'priority_violations':violations,'scope':'salience proxy from annotated game roles, not gaze or recognition prediction'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('image',type=Path);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:
        d=json.loads(a.job.read_text());b,im=read(a.image);need(sha(b)==d['expect'] and 2<=len(d['elements'])<=64,'capture pin or element quota')
        r=hierarchy(im,d);r.update(asset=name(d['asset']),revision=sha(b))
        canvas=Image.fromarray(im);draw=ImageDraw.Draw(canvas)
        for el in r['elements']:
            x,y,w,h=el['region'];color=(81,221,180) if el['role']!='scenery' else (195,166,134)
            draw.rectangle((x,y,x+w-1,y+h-1),outline=color)
        s=io.BytesIO();canvas.save(s,format='PNG')
        rawzip(a.out,{'report.json':json.dumps(r,indent=2).encode(),'preview.png':s.getvalue()})
        print(json.dumps({'violations':len(r['priority_violations'])}))
    except (ValueError,KeyError,TypeError,OSError) as e:p.exit(2,'Art Hierarchy: '+str(e)+'\n')
if __name__=='__main__':main()
