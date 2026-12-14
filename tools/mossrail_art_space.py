"""§176: occupancy, protected negative space and clearance-aware route."""
import argparse,collections,json,math
from pathlib import Path
import numpy as np
from scipy.ndimage import distance_transform_edt,label
from mossrail_art_grid import need,sha,png,rawzip
from mossrail_art_clusters import read

def bounds(a,b):
    x,y,w,h=b;H,W=a.shape
    need(all(type(v) is int for v in b) and 0<=x<x+w<=W and 0<=y<y+h<=H,'reservation outside canvas');return np.s_[y:y+h,x:x+w]
def route(free,start,end):
    w=free.shape[1];h=free.shape[0]
    need(all(type(v) is int for v in (*start,*end)) and all(0<=x<w and 0<=y<h for x,y in (start,end)),'invalid route endpoints')
    a=tuple(start);b=tuple(end)
    if not free[a[1],a[0]] or not free[b[1],b[0]]:return []
    seen={a:None};q=collections.deque([a])
    while q:
        x,y=q.popleft()
        if (x,y)==b:
            path=[];p=b
            while p is not None:path.append(list(p));p=seen[p]
            return path[::-1]
        for u,v in [(x+1,y),(x-1,y),(x,y-1),(x,y+1)]:
            if 0<=u<w and 0<=v<h and free[v,u] and (u,v) not in seen:
                seen[u,v]=(x,y);q.append((u,v))
    return []
def evaluate(vis,solid,groups,d):
    need(vis.shape==solid.shape==groups.shape and vis.ndim==2 and vis.size<=262144,'invalid native occupancy budget')
    need(len(d['reservations'])<=64 and len(d['routes'])<=24,'space analysis quota')
    space=[];paths=[];overlap=vis&solid
    # Treat borders as solid for profile radius.
    D=distance_transform_edt(np.pad(~solid,1,constant_values=False))[1:-1,1:-1]
    for z in d['reservations']:
        s=bounds(vis,z['box']);m=vis[s];block=solid[s];limit=z.get('max_occupancy',0.)
        need(0<=limit<=1 and z['kind'] in ('ui','walk','negative'),'invalid reservation/profile')
        occupancy=float(m.mean()); _,islands=label(m)
        kind=z['kind']; report={'id':z['id'],'kind':kind,'occupied_fraction':occupancy,'visual_components':int(islands),
          'solid_cells':int(block.sum()),'violates':occupancy>limit or (kind=='walk' and bool(block.any()))}
        space.append(report)
    group_ids=[int(v) for v in np.unique(groups) if v>0];need(len(group_ids)<=24,'group quota')
    gaps=[]
    for i,a in enumerate(group_ids):
        dis=distance_transform_edt(groups!=a)
        for b in group_ids[i+1:]:gaps.append({'a':a,'b':b,'gap_center_px':float(dis[groups==b].min())})
    for row in d['routes']:
        radius=row.get('radius',0)
        need(type(radius) in (int,float) and 0<=radius<=64,'invalid clearance radius')
        r=route(D>radius,row['from'],row['to'])
        paths.append({'id':row['id'],'status':'open' if r else 'blocked','clearance_radius':radius,'length_4_connected':len(r),'path':r})
    return {'operation':'art.176','reservations':space,'routes':paths,'group_spacing':gaps,'overlap_visual_and_solid_px':int(overlap.sum()),
      'free_visual_fraction':float((~vis).mean()),'free_solid_fraction':float((~solid).mean()),'scope':'declared masks, fixed grid snapshot; no dynamic physical routing'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:
        j=json.loads(a.job.read_text());root=a.job.resolve().parent
        def mask(k,binary):
            r=j[k];f=(root/r['path']).resolve();need(f.is_relative_to(root),'mask outside workspace');b,im=read(f)
            need(sha(b)==r['sha256'] and np.all(im[:,:,0,None]==im[:,:,:3]) and np.all(im[:,:,3]==255),'mask pin or format differs')
            x=im[:,:,0]
            if binary:need(np.all((x==0)|(x==255)),'mask must be binary');return x>0
            return x
        vis,solid,groups=mask('visual',True),mask('collision',True),mask('groups',False)
        r=evaluate(vis,solid,groups,j);r['asset']=j['asset'];r['revisions']={k:j[k]['sha256'] for k in ('visual','collision','groups')}
        im=np.full((*vis.shape,4),[18,28,44,255],np.uint8);im[vis]=[114,122,149,255];im[solid]=[219,80,98,255]
        for q in r['routes']:
            for x,y in q['path']:im[y,x]=[43,231,152,255]
        rawzip(a.out,{'report.json':json.dumps(r,indent=2).encode(),'preview.png':png(im)})
        print(json.dumps({'blocked_paths':sum(q['status']=='blocked' for q in r['routes']),'reserved_violations':sum(k['violates'] for k in r['reservations'])}))
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Space: '+str(e)+'\n')
if __name__=='__main__':main()
