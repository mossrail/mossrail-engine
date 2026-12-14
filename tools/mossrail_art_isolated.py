"""§158: propose isolated-color repairs without changing protected details."""
import argparse,collections,json
from pathlib import Path
import numpy as np
from mossrail_art_clusters import read,cluster
from mossrail_creative_color import delta
from mossrail_art_grid import need,sha,png,rawzip

def proposals(im,settings,protect=None):
    h,w=im.shape[:2]
    lim=settings.get('max_area',1); threshold=settings.get('min_oklab_distance',10)
    need(type(lim) is int and 1<=lim<=4 and 0<=threshold<=100,'invalid repair threshold')
    r=settings.get('region') or [0,0,w,h]; x,y,sx,sy=r
    info,ids=cluster(im,4,r)
    if protect is None:protect=np.zeros((h,w),bool)
    need(protect.shape==(h,w),'protection mask shape mismatch')
    operations=[];protected=0
    for group in info['clusters']:
        i=group['id']
        if group['area']>lim:continue
        bx,by,bw,bh=group['bbox']
        yy,xx=np.nonzero(ids[by-y:by-y+bh,bx-x:bx-x+bw]==i)
        coords=[(int(u)+bx,int(v)+by) for v,u in zip(yy,xx)]
        if any(protect[j,k] for k,j in coords):protected+=len(coords);continue
        neighbors=dict()
        for u,v in coords:
            for j in range(v-1,v+2):
                for k in range(u-1,u+2):
                    if x<=k<x+sx and y<=j<y+sy and ids[j-y,k-x]!=i:
                        neighbors[(k,j)]=tuple(map(int,im[j,k]))
        if len(neighbors)<7 or any(c[3]!=255 for c in neighbors.values()) or group['rgba'][3]!=255:continue
        replacement,n=collections.Counter(neighbors.values()).most_common(1)[0]
        if n/len(neighbors)<.75:continue
        original=tuple(group['rgba'])
        diff=float(np.sqrt(delta(original[:3],replacement[:3],'oklab')))
        if diff<threshold:continue
        for u,v in coords:operations.append({'at':[u,v],'before':list(original),'after':list(replacement),'oklab_distance_x100':round(diff,3)})
    return operations,protected

def execute(im,ops,reverse=False):
    out=im.copy();h,w=im.shape[:2];seen=set()
    need(isinstance(ops,list) and len(ops)<=10000,'invalid patch size')
    for row in ops:
        x,y=row['at']; pair=tuple(row[k] for k in ('before','after'))
        need(type(x) is int and type(y) is int and 0<=x<w and 0<=y<h and (x,y) not in seen,'invalid or duplicate patch address')
        need(all(type(p) is list and len(p)==4 and all(type(v) is int and 0<=v<=255 for v in p) for p in pair) and pair[0][3]==pair[1][3]==255,'patch must preserve opaque coverage')
        a,b=pair[::-1] if reverse else pair
        need(out[y,x].tolist()==a,'pixel failed patch precondition')
        out[y,x]=b;seen.add((x,y))
    return out
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('verb',choices=['propose','apply','undo']);p.add_argument('source',type=Path)
    p.add_argument('job',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    try:
        need(a.job.stat().st_size<=2_000_000,'job size budget')
        cfg=json.loads(a.job.read_text());src,im=read(a.source);h=sha(im.tobytes());asset=cfg['asset']
        need(isinstance(asset,str) and 0<len(asset)<=64,'invalid stable asset ID')
        if a.verb=='propose':
            need(sha(src)==cfg['expect'],'source revision mismatch')
            mask=None
            if 'protection' in cfg:
                attachment=cfg['protection'];file=Path(attachment['path'])
                need(not file.is_absolute() and '..' not in file.parts,'protection must be relative to the job')
                b,image=read(a.job.resolve().parent/file);need(sha(b)==attachment['sha256'],'protection pin differs')
                v=image[:,:,0];need(np.all(image[:,:,3]==255) and np.all(image[:,:,1]==v) and np.all(image[:,:,2]==v) and np.all((v==0)|(v==255)),'invalid protection mask')
                mask=v>0
            ops,n=proposals(im,cfg,mask)
            out=execute(im,ops)
            r={'operation':'art.158','asset':asset,'before_source':sha(src),'before_pixels':h,'after_pixels':sha(out.tobytes()),'protected_pixels_skipped':n,
               'operations':ops,'status':'proposed','intentional_details_protection':cfg.get('protection',{}).get('sha256')}
        else:
            need(cfg['operation']=='art.158','incorrect patch kind')
            reverse=a.verb=='undo'
            need(h==cfg['after_pixels' if reverse else 'before_pixels'],'raster failed patch precondition')
            if not reverse:need(sha(src)==cfg['before_source'],'source bytes differ')
            out=execute(im,cfg['operations'],reverse)
            need(sha(out.tobytes())==cfg['before_pixels' if reverse else 'after_pixels'],'patch differs from reviewed revision')
            r={**cfg,'status':a.verb}
        files={'patch.json':json.dumps(r,ensure_ascii=False,indent=2).encode(),'preview.png':png(out)}
        if a.verb!='propose':files.update({'result.png':png(out),'precondition-source.png':src})
        rawzip(a.output,files);print(json.dumps({'status':r['status'],'changed_pixels':len(r['operations'])}))
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Isolated Pixels: '+str(e)+'\n')
if __name__=='__main__':main()
