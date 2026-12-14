"""§157: connected color components, contour segments and neighborhood graph."""
import argparse,collections,io,json
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import label,find_objects,binary_fill_holes,generate_binary_structure
from mossrail_art_grid import need,png,rawzip,sha

def cluster(a,connectivity=4,region=None,max_pixels=131072):
    need(a.ndim==3 and a.shape[2]==4 and a.dtype==np.uint8,'expected RGBA')
    h0,w0=a.shape[:2];x,y,w,h=region or [0,0,w0,h0]
    need(all(type(q) is int for q in (x,y,w,h)) and w>0 and h>0 and 0<=x<=w0-w and 0<=y<=h0-h and w*h<=max_pixels,'region outside cluster budget')
    need(connectivity in (4,8),'connectivity must be 4 or 8')
    s=a[y:y+h,x:x+w]; rgba=s.reshape(-1,4)
    uniq,inv=np.unique(rgba,axis=0,return_inverse=True)
    relevant=np.flatnonzero(uniq[:,3]>0)
    need(len(relevant)<=256 and len(relevant)*w*h<=12_000_000,'palette or connected-component scan budget')
    inv=inv.reshape(h,w);out=np.zeros((h,w),np.int32)
    structure=generate_binary_structure(2,1 if connectivity==4 else 2)
    holes_structure=generate_binary_structure(2,2 if connectivity==4 else 1)
    rows=[]
    for k in relevant:
        plane,n=label(inv==k,structure=structure)
        base=len(rows)
        need(base+n<=4096,'cluster count budget exceeded')
        m=plane>0;out[m]=plane[m]+base
        for i,bb in enumerate(find_objects(plane),1):
            mask=plane[bb]==i
            sy,sx=bb
            filled=binary_fill_holes(mask,structure=holes_structure)
            _,holes=label(filled&~mask,structure=holes_structure)
            rows.append({'id':base+i,'rgba':uniq[k].tolist(),'area':int(mask.sum()),'holes':int(holes),
                 'bbox':[x+sx.start,y+sy.start,sx.stop-sx.start,sy.stop-sy.start],'perimeter':0,'boundary_edges':[]})
    edges=collections.Counter();corner=collections.Counter()
    padded=np.pad(out,1)
    for dy,dx,side in ((-1,0,'top'),(1,0,'bottom'),(0,-1,'left'),(0,1,'right')):
        other=padded[1+dy:1+dy+h,1+dx:1+dx+w]
        yy,xx=np.nonzero((out!=0)&(out!=other))
        for yy0,xx0 in zip(yy,xx):
            cid=int(out[yy0,xx0]);i0=int(xx0)+x;j0=int(yy0)+y
            d=rows[cid-1];d['perimeter']+=1
            d['boundary_edges'].append([i0,j0,side])
            dst=int(other[yy0,xx0])
            if 0<cid<dst:edges[(cid,dst)]+=1
    for dy,dx in ((-1,-1),(-1,1),(1,-1),(1,1)):
        other=padded[1+dy:1+dy+h,1+dx:1+dx+w]
        A=(out>0)&(out<other)
        for o,p in zip(out[A],other[A]):corner[(int(o),int(p))]+=1
    neighbors=[{'a':I,'b':J,'shared_edges':edges[(I,J)],'diagonal_contacts':corner[(I,J)]} for I,J in sorted(edges.keys()|corner.keys())]
    return {'region':[x,y,w,h],'connectivity':connectivity,'units':{'area':'native pixels','perimeter':'native edge segments'},
        'clusters':rows,'adjacency':neighbors},out

def read(source):
    need(source.stat().st_size<=24*1024*1024,'image byte budget exceeded');b=source.read_bytes()
    with Image.open(io.BytesIO(b)) as im:
        need(im.width*im.height<=2_000_000 and not im.is_animated,'unsupported raster')
        return b,np.array(im.convert('RGBA'))
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('job',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    try:
        q=json.loads(a.job.read_text());b,im=read(a.source);need(sha(b)==q['expect'] and isinstance(q['asset'],str) and 0<len(q['asset'])<=64,'stale asset revision')
        report,labels=cluster(im,q.get('connectivity',4),q.get('region'))
        color=np.stack([(labels*71)%251,(labels*113)%251,(labels*151)%251,np.where(labels>0,255,0)],2).astype(np.uint8)
        report.update(operation='art.157',asset=q['asset'],revision=sha(b),status='ok',preview_only=True)
        pjson=json.dumps(report,ensure_ascii=False,separators=(',',':')).encode()
        rawzip(a.output,{'report.json':pjson,'preview-clusters.png':png(color)})
        print(json.dumps({'clusters':len(report['clusters']),'adjacent_pairs':len(report['adjacency'])}))
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Clusters: '+str(e)+'\n')
if __name__=='__main__':main()
