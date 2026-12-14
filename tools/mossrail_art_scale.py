"""§165: compare sprite dimensions and anchors in shared world units."""
import argparse,json,math
from pathlib import Path
from PIL import Image,ImageDraw
import numpy as np
from mossrail_art_clusters import read
from mossrail_art_grid import need,sha,rawzip
from mossrail_art_palette_registry import name
import io

def numeric(x,a,b):return type(x) in (int,float) and math.isfinite(x) and a<=x<=b
def record(im,d):
    asset=name(d['id']);alpha=im[:,:,3]>=128
    yy,xx=np.where(alpha);need(len(xx)>0,'empty asset silhouette')
    delta=d['pixels_per_unit'];need(numeric(delta,.01,8192),'invalid pixels per world unit')
    W=im.shape[1];H=im.shape[0];p=d['pivot'];need(len(p)==2 and numeric(p[0],0,W) and numeric(p[1],0,H),'anchor outside image')
    # Geometry witnesses may mark the interior doorway clearance rather than its decorative surround.
    bounds=[int(xx.min()),int(yy.min()),int(xx.max()+1),int(yy.max()+1)];box=d.get('measure_box',bounds)
    x0,y0,x1,y1=box;need(all(type(q) is int for q in box) and 0<=x0<x1<=W and 0<=y0<y1<=H,'invalid measurement landmarks')
    physical=[(x1-x0)/delta,(y1-y0)/delta]
    reference=d['reference_height'];tol=d.get('world_height_tolerance',.05)
    need(numeric(reference,.001,1e5) and numeric(tol,0,1e3),'invalid reference dimension')
    ground=(y1-p[1])/delta
    return {'id':asset,'role':name(d['role']),'pixels_per_unit':delta,'silhouette_pixels':bounds,'pivot':p,
       'measured_pixels':box,'width_world':physical[0],'height_world':physical[1],'reference_height_world':reference,
       'ground_offset_world':ground,'height_deviation_world':physical[1]-reference,
       'status':'consistent' if abs(physical[1]-reference)<=tol and abs(ground)<=tol else 'review'}
def comp(rules,T):
    proof=[]
    for a in rules:
        door=T[a['clearance']];traveler=T[a['subject']]; margin=a.get('margin_world',0)
        need(numeric(margin,0,100),'invalid clearance margin')
        h=door['height_world']-traveler['height_world']-margin
        w=door['width_world']-traveler['width_world']-margin
        proof.append({'clearance':door['id'],'subject':traveler['id'],'height_remaining_world':h,'width_remaining_world':w,'fits':h>=-1e-8 and w>=-1e-8})
    return proof
def preview(rows,imgs,ppu):
    need(numeric(ppu,1,64),'invalid preview pixels per unit')
    panels=[]
    for row,img in zip(rows,imgs):
        scale=ppu/row['pixels_per_unit'];w,h=max(1,round(img.shape[1]*scale)),max(1,round(img.shape[0]*scale))
        need(w*h<=524288 and w<=2048 and h<=2048,'comparison preview budget')
        p=Image.fromarray(img).resize((w,h),Image.Resampling.NEAREST)
        panels.append((p,round(row['pivot'][1]*scale),row['id']))
    gu=max(x[1] for x in panels);below=max(p.height-py for p,py,_ in panels);high=gu+below+22
    width=sum(max(64,p.width)+14 for p,_,_ in panels);need(width*high<=4_000_000,'preview sheet exceeds budget')
    out=Image.new('RGBA',(width,high),(21,27,43,255));d=ImageDraw.Draw(out);d.line((0,gu,width,gu),fill=(62,197,152),width=1)
    off=0
    for im,py,k in panels:
        out.alpha_composite(im,(off+4,gu-py));d.text((off+4,gu+below+3),k,fill='white');off+=max(64,im.width)+14
    b=io.BytesIO();out.save(b,format='PNG');return b.getvalue()
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:
        d=json.loads(a.job.read_text());root=a.job.resolve().parent;rows=[];images=[]
        need(2<=len(d['assets'])<=24,'comparison asset budget')
        for r in d['assets']:
            s=(root/r['path']).resolve();need(s.is_relative_to(root),'asset is not in job workspace')
            raw,im=read(s);need(sha(raw)==r['sha256'],'source revision mismatch')
            rows.append(dict(record(im,r),source_sha256=sha(raw)));images.append(im)
        table={x['id']:x for x in rows};need(len(table)==len(rows),'duplicate asset ID')
        matches=comp(d.get('clearances',[]),table)
        report={'operation':'art.165','analysis_only':True,'units':'same project world unit','objects':rows,'clearances':matches,
           'preview_pixels_per_unit':d.get('preview_pixels_per_unit',24),'scope':'annotated projection-height proxy, not measured 3D geometry'}
        rawzip(a.out,{'report.json':json.dumps(report,indent=2).encode(),'preview.png':preview(rows,images,report['preview_pixels_per_unit'])})
        print(json.dumps({'assets':len(rows),'flagged':sum(r['status']=='review' for r in rows),'clearances':matches}))
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Scale: '+str(e)+'\n')
if __name__=='__main__':main()
