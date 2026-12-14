"""Two-link positional ragdoll blending against an authored plane."""
from math import hypot
from mossrail_document import Fault
from mossrail_anim3d_blend import layer,qmul,qrot,unit,IDENTITY
from mossrail_anim3d_ik import solve

def need(ok):
    if not ok:
        raise Fault('MR_ANIM3D_RAGDOLL','Invalid sequential rigid ragdoll configuration or pose.')
def sub(a,b):
    return [x-y for x,y in zip(a,b)]
def add(a,v,f=1):
    return [x+y*f for x,y in zip(a,v)]

class Ragdoll:
    def __init__(self,config,joints):
        need(type(config) is dict and config.keys()=={'root','mid','end','ground_y','gravity','weight_ppm'})
        self.parent={j['id']:j.get('parent') for j in joints}
        a=self.chain=tuple(config[k] for k in ('root','mid','end'))
        need(all(type(v) is str for v in a) and len(set(a))==3 and
             a[0] in self.parent and self.parent.get(a[1])==a[0] and self.parent.get(a[2])==a[1])
        self.floor,self.gravity,self.weight=(config[k] for k in ('ground_y','gravity','weight_ppm'))
        need(type(self.floor) in (int,float) and abs(self.floor)<=1e6 and
             type(self.gravity) in (int,float) and 0<=self.gravity<=100 and
             type(self.weight) is int and 0<=self.weight<=1_000_000)
        self.joints=joints;self.last=None

    def apply(self,pose,tick):
        need(type(tick) is int and tick>=0 and (self.last is None or tick==self.last+1))
        cached={}
        def world(j,active):
            if j in cached: return cached[j]
            need(j in self.parent and j in pose and j not in active)
            parent=self.parent[j]
            p,q=([0,0,0],IDENTITY) if parent is None else world(parent,active|{j})
            t=pose[j]
            need(tuple(t['scale'])==(1,1,1))
            cached[j]=add(p,qrot(q,t['translation'])),unit(qmul(q,t['rotation']))
            return cached[j]
        r,m,e=self.chain
        root,mid,end=(world(j,set())[0] for j in self.chain)
        l1,l2=hypot(*sub(mid,root)),hypot(*sub(end,mid))
        need(min(l1,l2)>1e-8)
        begin=self.current if self.last is not None else [mid,end]
        prev=self.previous if self.last is not None else begin
        pts=[add(p,sub(p,q)) for p,q in zip(begin,prev)]
        for p in pts:
            p[1]-=self.gravity
        for _ in range(24):
            d=sub(pts[0],root);n=hypot(*d)
            pts[0]=add(root,d,l1/n) if n>1e-10 else list(mid)
            d=sub(pts[1],pts[0]);n=hypot(*d)
            if n<=1e-10:
                d=sub(end,mid);n=hypot(*d)
            shift=(n-l2)/(2*n)
            pts[0]=add(pts[0],d,shift)
            pts[1]=add(pts[1],d,-shift)
            for p in pts:
                p[1]=max(self.floor,p[1])
        solved,witness=solve(pose,self.joints,[{'kind':'two-bone','root':r,'mid':m,'end':e,'target':pts[1],'pole':pts[0]}])
        pose=layer(pose,solved,pose,self.weight/1_000_000,[r,m],'overlay')
        cached.clear()
        self.previous,self.current,self.last=begin,pts,tick
        return pose,{'tick':tick,'model':'position-based-two-link','weight_ppm':self.weight,
                     'chain':list(self.chain),'solver_points':[root,*pts],
                     'pose_points':[world(j,set())[0] for j in self.chain],'ground_y':self.floor,
                     'constraint_residuals':[abs(hypot(*sub(pts[0],root))-l1),abs(hypot(*sub(pts[1],pts[0]))-l2)],
                     'ik':witness[0]}
