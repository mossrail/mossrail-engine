"""Render commands for bounded technical vector, trail and texture shapes."""
from mossrail_document import Fault
from mossrail_render2d_atlas import name

def need(ok, msg):
    if not ok:
        raise Fault('MR_RENDER2D_PRIMITIVE', msg)

def integer(v, lo, hi):
    return type(v) is int and lo <= v <= hi

def arr(v, lo, hi):
    need(type(v) is list and lo <= len(v) <= hi, 'Invalid primitive list size.')
    return v

def point(v):
    need(all(integer(q,-16384,16384) for q in arr(v,2,2)), 'Expected bounded integer point.')
    return v.copy()

def color(v):
    need(all(integer(q,0,255) for q in arr(v,4,4)), 'Expected RGBA8.')
    return v.copy()

def shape(row, req, opt=''):
    a,b=set(req.split()),set(opt.split())
    need(type(row) is dict and a <= row.keys() <= a|b, 'Unexpected primitive fields.')

def time(v):
    need(integer(v,1,3600), 'Expected lifetime 1..3600 ticks.')
    return v

def sample(row, particle=False):
    shape(row, 'at tick life' if particle else 'at tick')
    need(integer(row['tick'],0,1_000_000), 'Invalid sample tick.')
    return point(row['at']),row['tick'],time(row['life']) if particle else None

def orientation(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])

def hit(a,b,c,d):
    return all(max(min(a[i],b[i]),min(c[i],d[i])) <= min(max(a[i],b[i]),max(c[i],d[i])) for i in range(2)) and orientation(a,b,c)*orientation(a,b,d)<=0 and orientation(c,d,a)*orientation(c,d,b)<=0

def polygon(p):
    n=len(p)
    need(len(set(map(tuple,p)))==n and sum(x*b-y*a for (x,y),(a,b) in zip(p,p[1:]+p[:1]))!=0, 'Polygon requires unique points and nonzero area.')
    for i,b in enumerate(p):
        a,c=p[i-1],p[(i+1)%n]
        need(orientation(a,b,c)!=0 or sum((x-y)*(z-y) for x,y,z in zip(a,b,c))<=0, 'Polygon cannot backtrack.')
        for j in range(i+2,n):
            if (j+1)%n!=i:
                need(not hit(b,c,p[j],p[(j+1)%n]), 'Nonadjacent polygon edges cannot intersect.')

def expand(obj,tick):
    need(type(obj) is dict and integer(tick,0,1_000_000), 'Invalid primitive or tick.')
    kind=obj.get('type')
    if kind=='polygon':
        shape(obj,'type points fill')
        p=[point(v) for v in arr(obj['points'],3,64)]
        polygon(p)
        return [{'type':'polygon','points':p,'rgba':color(obj['fill'])}]
    if kind in ('polyline','trail'):
        shape(obj,'type points rgba width'+(' window' if kind=='trail' else ''))
        width,rgba=obj['width'],color(obj['rgba'])
        need(integer(width,1,32), 'Width must be 1..32.')
        if kind=='polyline':
            p=[point(v) for v in arr(obj['points'],2,128)]
            spans=((a,b,rgba[3]) for a,b in zip(p,p[1:]))
        else:
            window=time(obj['window'])
            samples=[sample(v) for v in arr(obj['points'],0,128)]
            need(all(a[1]<=b[1] for a,b in zip(samples,samples[1:])), 'Trail samples must be chronological.')
            live=[(p,t) for p,t,_ in samples if 0<=tick-t<window]
            spans=((a,b,rgba[3]*(window-tick+t)//window) for (a,t),(b,_) in zip(live,live[1:]))
        return [{'type':'line','a':a,'b':b,'width':width,'rgba':rgba[:3]+[alpha]}
                for a,b,alpha in spans if a!=b and alpha]
    need(kind in ('decal','particles'), 'Unknown primitive shape.')
    shape(obj,'type sprite '+('at' if kind=='decal' else 'points'),'alpha flip_x flip_y')
    ref=obj['sprite']; alpha=obj.get('alpha',255); fx=obj.get('flip_x',False);fy=obj.get('flip_y',False)
    need(name(ref) and integer(alpha,0,255) and type(fx) is bool and type(fy) is bool, 'Invalid sprite or alpha/flip.')
    def cmd(p,a):
        return {'type':'sprite','sprite':ref,'at':p,'alpha':a,'flip_x':fx,'flip_y':fy}
    if kind=='decal':
        return [cmd(point(obj['at']),alpha)]
    spawn=[sample(row,True) for row in arr(obj['points'],0,128)]
    return [cmd(p,a) for p,t,life in spawn if 0<=tick-t<life and (a:=alpha*(life-tick+t)//life)]
