"""MossVision raster, contextual, topology/UV and articulated pose review."""
import argparse,hashlib,json,math
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import binary_erosion
from mossrail_creative_hybrid import load_image,integer,scalar
from mossrail_creative_rig3d import check,vec
from mossrail_creative_sculpt import geometry,topology
from mossrail_creative_uv import overlap,tri_sign
from mossrail_creative_native import repair as repair_words

def digest(b):return hashlib.sha256(b).hexdigest()
def jsonbytes(q):return json.dumps(q,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def imhash(a):return digest(a.tobytes())
def mask(root,path,shape):
    im=load_image(root,path)
    check(im.shape==shape and np.all(im[:,:,3]==255) and np.all(im[:,:,0]==im[:,:,1]) and
          np.all(im[:,:,0]==im[:,:,2]) and np.all((im[:,:,0]==0)|(im[:,:,0]==255)),'invalid review mask')
    return im[:,:,0]>0
def describe(a,b):
    check(a.shape==b.shape,'native rectangles differ')
    delta=np.abs(a.astype(np.int16)-b.astype(np.int16));bad=(delta>0).any(2)
    ma=a[:,:,3]>0; mb=b[:,:,3]>0
    oldedge=ma^binary_erosion(ma);newedge=mb^binary_erosion(mb)
    p=lambda v,m:np.unique(v[m][:,:3],axis=0)
    c1,c2=(set(map(tuple,p(x,y))) for x,y in [(a,ma),(b,mb)])
    coords=np.argwhere(bad);union=ma|mb
    bounds=[int(coords[:,1].min()),int(coords[:,0].min()),int(coords[:,1].max()+1),int(coords[:,0].max()+1)] if len(coords) else None
    def ratio(m):
        r=np.argwhere(m)
        if not len(r):return None
        h,w=r.max(0)-r.min(0)+1
        return float(w/h)
    result={'changed':int(bad.sum()),'bbox':bounds,'alpha_changed':int((delta[:,:,3]>0).sum()),
        'palette':[len(c1),len(c2)],'new_colors':len(c2-c1),'removed_colors':len(c1-c2),
        'silhouette_iou':float((ma&mb).sum()/union.sum()) if union.any() else 1,
        'silhouette_edge_xor':int((oldedge^newedge).sum()),'bounding_aspect':[ratio(ma),ratio(mb)],
        'max_channel_error':int(delta.max())}
    return result, np.clip(delta.max(2)*4,0,255).astype(np.uint8)
def history(rows,before,after,proposal):
    check(isinstance(rows,list) and len(rows)<64,'history budget exceeded')
    prev=None;image=None
    for r in rows:
        check(isinstance(r,dict) and set(r)=={'before','after','parent','hash','proposal'},'invalid history row')
        item={k:v for k,v in r.items() if k!='hash'}
        check((r['parent']==prev and (image is None or r['before']==image)) and r['hash']==digest(jsonbytes(item)),'inconsistent review chain')
        prev=r['hash'];image=r['after']
    check(image is None or image==imhash(before),'repair base does not match last revision')
    entry={'before':imhash(before),'after':imhash(after),'parent':prev,'proposal':imhash(proposal)}
    return rows+[dict(entry,hash=digest(jsonbytes(entry)))]
def topology_diff(d):
    out=[]
    for name in ('before','candidate'):
        data=d[name];v,f=geometry({k:data[k] for k in ('vertices','triangles')})
        shape=topology(v,f);check(len(f)<=4096,'review UV quota')
        uv=np.asarray([[vec(q,2) for q in t] for t in data['uv']],dtype=float)
        check(uv.shape==(len(f),3,2),'require UV per triangle corner')
        allowed={tuple(sorted(x)) for x in data.get('allowed_overlaps',[])}
        check(all(len(x)==2 and all(type(i) is int and 0<=i<len(f) for i in x) for x in allowed),'invalid authorized UV pairs')
        signs=[tri_sign(t) for t in uv];span=np.ptp(v,axis=0)
        scale=np.linalg.norm(span)
        out.append(dict(shape,uv_collapsed=int(sum(abs(x)<1e-10 for x in signs)),uv_mirrored=int(sum(x<-1e-10 for x in signs)),
             illegal_overlaps=[m for m in overlap(uv,allowed) if not m['authorized']],relative_extent=(span/max(scale,1e-8)).tolist()))
    return {'before':out[0],'candidate':out[1],'extent_change':math.dist(out[0]['relative_extent'],out[1]['relative_extent'])}
def pose_diff(d):
    A,B=d['before'],d['candidate'];check(len(A)==len(B) and 2<=len(A)<=1200,'pose sample count')
    joints=A[0].keys();check(1<=len(joints)<=128,'bone quota')
    mats=[]
    order=sorted(joints)
    for f in (A,B):
        check(all(r.keys()==joints for r in f),'pose joints mismatch')
        mats.append(np.array([[vec(r[k],3) for k in order] for r in f]))
    a,b=mats;reports=[];dt=scalar(d['dt'],.001,2)
    bone_change={}
    for child,parent in d['parent'].items():
        check(child in joints and parent in joints and child!=parent,'invalid pose hierarchy')
        i,j=order.index(child),order.index(parent)
        base=np.linalg.norm(a[:,i]-a[:,j],axis=1);alt=np.linalg.norm(b[:,i]-b[:,j],axis=1)
        bone_change[child]=float(np.abs(base-alt).max())
    for c in d['contact']:
        k=c['bone'];i=order.index(k);start,end=c['ticks'];integer(start,0,len(a)-2);integer(end,start+1,len(a)-1)
        check(c['surface_axis'] in (0,1,2),'invalid ground axis')
        g=scalar(c['plane'],-1e6,1e6);axis=c['surface_axis'];remove=[j for j in range(3) if j!=axis]
        row={'bone':k,'ticks':[start,end]}
        for label,q in (('before',a),('candidate',b)):
            q=q[start:end+1,i];ground=q[:,axis]-g
            row[label]={'slip':float(np.linalg.norm(np.diff(q[:,remove],axis=0),axis=1).sum()),
                'max_step_speed':float(np.linalg.norm(np.diff(q[:,remove],axis=0),axis=1).max()/dt),
                'penetration':max(0,-float(ground.min())),'lift':max(0,float(ground.max()))}
        reports.append(row)
    err=np.linalg.norm(a-b,axis=2)
    return {'max_pose_drift':float(err.max()),'rms_pose_drift':float(np.sqrt(np.mean(err**2))),
            'bone_length_change':bone_change,'contacts':reports}

def run(d,root,out,native_lib=None):
    a,b=[load_image(root,d[k]) for k in ('before','candidate')]
    check(a.shape==b.shape and a.shape[0]*a.shape[1]<=1_500_000,'image mismatch or budget exceeded')
    allow,protect=[mask(root,d[k],a.shape) for k in ('mask','protect')]
    permitted=allow&~protect
    context=load_image(root,d['context']);check(context.shape==a.shape,'context coordinates do not match')
    words,_,backend=repair_words(a.view(np.uint32).ravel(),b.view(np.uint32).ravel(),
                                permitted.astype(np.uint32).ravel(),native_lib,4)
    corrected=words.view(np.uint8).reshape(a.shape)
    proposal,errors=describe(a,b); repaired,clean=describe(a,corrected)
    orig_hash=imhash(a[~permitted]);check(orig_hash==imhash(corrected[~permitted]),'unpermitted pixels changed')
    rows=history(d.get('history',[]),a,corrected,b)
    summary={'proposal':proposal,'repair':repaired,'protected':int(protect.sum()),
             'proposal_protected_changes':int(np.sum(protect&np.any(a!=b,axis=2))),
             'untouched_hash':orig_hash,'history':rows,'repair_backend':backend}
    if 'geometry' in d:summary['geometry']=topology_diff(d['geometry'])
    if 'poses' in d:summary['poses']=pose_diff(d['poses'])
    out.mkdir()
    im=Image.fromarray(context)
    timeline=Image.new('RGBA',(a.shape[1]*3,a.shape[0]))
    for i,q in enumerate((a,b,corrected)):timeline.paste(Image.alpha_composite(im,Image.fromarray(q)),(i*a.shape[1],0))
    Image.fromarray(corrected).save(out/'repair.png');Image.fromarray(errors).save(out/'proposal-error.png')
    Image.fromarray(clean).save(out/'repair-error.png');timeline.save(out/'context.png')
    (out/'report.json').write_bytes(jsonbytes(summary))
    return summary

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path);p.add_argument('output',type=Path);p.add_argument('--native-lib',type=Path);a=p.parse_args()
    try:
        check(a.input.stat().st_size<8*1024*1024,'review input exceeds budget')
        run(json.loads(a.input.read_text()),a.input.resolve().parent,a.output,a.native_lib.resolve() if a.native_lib else None)
    except (ValueError,KeyError,TypeError,OSError) as e:p.exit(2,'MossVision: '+str(e)+'\n')
