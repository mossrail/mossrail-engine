"""§166: check declared projection axes and ground contacts against observations."""
import argparse,io,json,math
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from mossrail_creative_hybrid import Camera
from mossrail_art_clusters import read
from mossrail_art_grid import need,sha,rawzip

def vec(value,n):
    a=np.asarray(value,float)
    need(a.shape==(n,) and np.all(np.isfinite(a)) and np.max(np.abs(a))<=1e5,'invalid viewpoint coordinate')
    return a
def unit(x):
    n=float(np.linalg.norm(x));need(n>1e-10,'degenerate axis')
    return x/n
def project(camera,coords,size):
    coords=np.asarray(coords,float); kind=camera['model']
    need(kind in ('top-down','isometric','hybrid-orthographic','hybrid-perspective'),'unknown camera projection')
    need(coords.ndim==2 and coords.shape[1]==3 and len(coords)<=8192,'invalid projection set')
    if kind!='hybrid-perspective':
        towards=[0,0,1] if kind=='top-down' else camera['towards_eye']
        if kind=='isometric':
            v=unit(vec(towards,3));need(max(np.abs(v))-min(np.abs(v))<1e-4,'isometric camera requires balanced Foreshortening')
        c=Camera(dict(camera,towards_eye=towards),size)
        return c.project(coords)[:,:2]
    target=vec(camera['focus'],3);eye=vec(camera['eye'],3);up=unit(vec(camera.get('up',[0,0,1]),3))
    forward=unit(target-eye);right=unit(np.cross(forward,up));U=np.cross(right,forward)
    p=coords-eye; depth=p@forward;focal=camera['focal_px']
    need(type(focal) in (int,float) and 1<=focal<=8192 and np.all(depth>.005),'points outside perspective camera near plane')
    w,h=size
    return np.stack([w*.5+focal*(p@right)/depth,h*.5-focal*(p@U)/depth],axis=1)

def review(j):
    sz=j['size'];need(len(sz)==2 and all(type(v) is int and 16<=v<=2048 for v in sz) and sz[0]*sz[1]<=2_000_000,'preview dimensions outside budget')
    pts=j['points'];need(2<=len(pts)<=8192 and isinstance(pts,dict),'invalid points')
    labels=list(pts);world=np.array([vec(pts[k]['world'],3) for k in labels]);observed=np.array([vec(pts[k]['screen'],2) for k in labels])
    actual=project(j['camera'],world,sz);result=dict(zip(labels,actual));l2=np.linalg.norm(actual-observed,axis=1)
    tolerance=j.get('screen_tolerance_px',1);ang=j.get('edge_tolerance_degrees',5);zlimit=j.get('ground_tolerance_world',.05)
    need(0<=tolerance<=100 and 0<=ang<=90 and 0<=zlimit<=1e4,'invalid tolerances')
    point_rows=[]
    for k,v,error in zip(labels,actual,l2):
        point_rows.append({'id':k,'expected_screen':v.tolist(),'observed_screen':pts[k]['screen'],
          'residual_px':float(error),'violation':bool(error>tolerance)})
    edges=[];nedges=j.get('edges',[]);need(len(nedges)<=8192,'edge quota')
    for a,b in nedges:
        u=unit(result[b]-result[a]);v=unit(vec(pts[b]['screen'],2)-vec(pts[a]['screen'],2))
        kt=float(np.dot(u,v));degrees=math.degrees(math.acos(max(-1.,min(1.,kt))))
        edges.append({'points':[a,b],'deviation_degrees':degrees,'violation':degrees>ang})
    contacts=[];ground=j.get('ground_planes',{})
    for c in j.get('contacts',[]):
        k=c['point'];r=ground[c['plane']]
        base=vec(r['origin'],3);normal=unit(vec(r['normal'],3))
        gap=float(np.dot(vec(pts[k]['world'],3)-base,normal))
        contacts.append({'id':k,'plane':c['plane'],'world_residual':gap,'pixel_residual':float(l2[labels.index(k)]),
                         'violation':abs(gap)>zlimit or l2[labels.index(k)]>tolerance})
    return {'operation':'art.166','projection':j['camera']['model'],'points':point_rows,'edge_alignment':edges,
       'ground_contacts':contacts,'status':'review' if any(x['violation'] for x in [*point_rows,*edges,*contacts]) else 'consistent',
       'scope':'against declared landmarks and camera, not camera recovery from a single raster'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:
        j=json.loads(a.job.read_text());report=review(j)
        source=j.get('source')
        if source:
            base=a.job.resolve().parent;q=(base/source['path']).resolve();need(q.is_relative_to(base),'image must be local to job')
            raw,im=read(q);need(sha(raw)==source['sha256'] and tuple(j['size'])==im.shape[:2][::-1],'perspective source mismatch')
            show=Image.fromarray(im);report['asset']=source['id'];report['source_sha256']=sha(raw)
        else:show=Image.new('RGBA',tuple(j['size']),(21,31,47,255)); report['asset']=j.get('id','geometry-probe')
        draw=ImageDraw.Draw(show);points={r['id']:r for r in report['points']}
        for a0,b in j.get('edges',[]):
            draw.line([tuple(points[k]['expected_screen']) for k in (a0,b)],fill=(86,205,177),width=1)
        for r in report['points']:
            x,y=r['observed_screen'];u,v=r['expected_screen']
            color=(245,74,110) if r['violation'] else (242,201,101)
            draw.line((x,y,u,v),fill=color);draw.ellipse((x-1,y-1,x+1,y+1),fill=color)
        out=io.BytesIO();show.save(out,format='PNG')
        rawzip(a.out,{'report.json':json.dumps(report,indent=2).encode(),'preview.png':out.getvalue()})
        print(json.dumps({'status':report['status'],'points':len(report['points'])}))
    except (TypeError,KeyError,ValueError,OSError) as e:p.exit(2,'Art Perspective: '+str(e)+'\n')
if __name__=='__main__':main()
