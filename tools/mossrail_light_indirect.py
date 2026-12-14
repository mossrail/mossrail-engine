"""Local hemispheric AO, one ray-traced bounce and reflection."""
import math
from mossrail_light_geometry import cast,dot,add,sub,mul,unit,cross,reflect

EPS=1e-6

def indirect(sample,boxes,ambient,camera):
    point=sample['pos'];n=unit(sample['normal']);eye=camera['pos']
    origin=add(point,mul(n,8*EPS))
    t=unit(cross(n,[0,1,0] if abs(n[1])<.95 else [1,0,0]))
    bitangent=cross(n,t)
    light=ambient['strength']*(.15+.85*max(0.,math.cos((ambient['hour']-12)*math.tau/24)))
    def env(d):
        y=max(-1.,min(1.,d[1]))
        panorama=ambient.get('panorama')
        if panorama is not None:
            w,h=panorama['width'],panorama['height']
            u=(math.atan2(d[2],d[0])/math.tau+.5)%1
            v=math.acos(y)/math.pi
            a,b=u*w, v*(h-1)
            x0,y0=math.floor(a),math.floor(b)
            x1,y1=(x0+1)%w,min(y0+1,h-1)
            x0%=w
            sx,sy=a-math.floor(a),b-y0
            pixels=panorama['rgb']
            return mul([pixels[y0*w+x0][k]*(1-sx)*(1-sy)+pixels[y0*w+x1][k]*sx*(1-sy)+
                        pixels[y1*w+x0][k]*(1-sx)*sy+pixels[y1*w+x1][k]*sx*sy for k in range(3)],light)
        w=(y+1.)*.5
        return mul(add(mul(ambient['sky'],w),mul(ambient['ground'],1-w)),light)
    def bounce(hit):
        illum=env(hit['normal'])
        return add(hit['emissive'],[a*b*.65 for a,b in zip(hit['albedo'],illum)])
    directions=[n]+[unit(add(n,add(mul(t,math.cos(i*math.tau/6)),mul(bitangent,math.sin(i*math.tau/6)))))
                    for i in range(6)]
    hits=[cast(origin,d,8,boxes,sample['id']) for d in directions]
    values=[env(d) if h is None else mul(bounce(h),1/(1+h['t']*.25)) for d,h in zip(directions,hits)]
    diffuse=[sum(c)/len(directions) for c in zip(*values)]
    incoming=sub(point,eye)
    reflected=reflect(unit(incoming) if dot(incoming,incoming)>EPS**2 else mul(n,-1),n)
    trace=dot(reflected,n)>EPS
    r=cast(origin,reflected,128,boxes,sample['id']) if trace else None
    spec=env(reflected) if r is None else bounce(r)
    rough=sample['roughness']
    return {'rgb':diffuse,'ao':sum(h is None for h in hits)/len(directions),
            'reflection':add(mul(spec,1-rough),mul(diffuse,rough)),'reflection_hit':None if r is None else r['id'],
            'bounces':sum(h is not None for h in hits),
            'shadow_contact':min((h['t'] for h in hits if h is not None),default=None),'rays':len(directions)+int(trace)}
