"""Procedural, typed and lazy MossGeometry evaluator, no script execution."""
import argparse
from collections import OrderedDict
from hashlib import sha256
import json
import math
from pathlib import Path
import random
import re
from mossrail_creative_rig3d import vec,check

V=100_000
OPS={
 'number':([], 'number'),'noise':([], 'field'),'curve':([], 'curve'),
 'surface':(['field'], 'mesh'),'ribbon':(['curve'], 'mesh'),
 'scatter':(['mesh','field'], 'points'),'instance':(['points','mesh'], 'mesh'),
 'translate':(['mesh'],'mesh'),'join':(['mesh','mesh'],'mesh'),
 'attribute':(['mesh','field'],'mesh'),'sphere':([], 'sdf'),
 'union':(['sdf','sdf'],'sdf'),'volume':(['sdf'],'volume')}
DEFS={'number':{'value'},'noise':{'scale','amplitude','seed'},'curve':{'positions','steps'},
      'surface':{'side','size'},'ribbon':{'width'},'scatter':{'count','seed'},
      'instance':set(),'translate':{'offset'},'join':set(),'attribute':{'name'},
      'sphere':{'center','radius'},'union':set(),'volume':{'side','size'}}
def canonical(s):return json.dumps(s,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def ident(s): return isinstance(s,str) and re.fullmatch('[A-Za-z_][A-Za-z0-9_.-]{0,63}',s)
def num(n,lo,hi):
    check(type(n) in (int,float) and lo<=n<=hi,'number out of range');return n
def integer(n,a,b):
    check(type(n) is int and a<=n<=b,'integer out of range');return n
def mesh(v,f,attributes=None):
    check(len(v)<=V and len(f)<=2*V,'mesh budget exceeded')
    return {'vertices':v,'triangles':f,'attributes':attributes or {}}
def fld(d,p):
    lo=[math.floor(x*d['scale']) for x in p]; u=[x*d['scale']-i for x,i in zip(p,lo)]
    t=[x*x*(3-2*x) for x in u]
    value=0
    for corner in range(8):
        s=[(corner>>i)&1 for i in range(3)]
        coords=[a+b for a,b in zip(lo,s)]
        h=int.from_bytes(sha256(canonical([d['seed'],coords])).digest()[:8],'big')/(2**64-1)
        value+=(2*h-1)*math.prod(x if b else 1-x for x,b in zip(t,s))
    return d['amplitude']*value
def sdf(d,p):
    if 'union' in d:return min(sdf(x,p) for x in d['union'])
    return math.dist(d['center'],p)-d['radius']
def ops(op,ins,p,seed):
    if op=='number':return num(p['value'],-1e6,1e6)
    if op=='noise':return {'scale':num(p['scale'],.001,100),'amplitude':num(p['amplitude'],0,100),'seed':seed^integer(p['seed'],0,2**32-1)}
    if op=='curve':
        a=p['positions'];n=integer(p['steps'],1,64)
        check(2<=len(a)<=128,'curve control quota');a=[vec(v,3) for v in a]
        out=[]
        for i,(b,c) in enumerate(zip(a,a[1:])):
            aa=a[max(0,i-1)];aa3=a[min(len(a)-1,i+2)]
            for j in range(n):
                t=j/n
                out.append([.5*(2*v+(-u+w)*t+(2*u-5*v+4*w-z)*t*t+(-u+3*v-3*w+z)*t*t*t) for u,v,w,z in zip(aa,b,c,aa3)])
        return out+[a[-1]]
    if op=='surface':
        n=integer(p['side'],2,180);s=num(p['size'],.001,1000);f=[]
        base=[[(i/(n-1)-.5)*s,(j/(n-1)-.5)*s,0] for j in range(n) for i in range(n)]
        for q in base:q[2]=fld(ins[0],q)
        for j in range(n-1):
            for i in range(n-1):
                a=j*n+i;f.extend(([a,a+1,a+n],[a+1,a+n+1,a+n]))
        return mesh(base,f)
    if op=='ribbon':
        w=num(p['width'],.001,20);a=ins[0];v=[];f=[]
        for i,q in enumerate(a):
            b,c=a[max(0,i-1)],a[min(len(a)-1,i+1)]
            x,y=c[0]-b[0],c[1]-b[1];l=math.hypot(x,y)
            check(l>1e-9,'ribbon tangent projects to zero')
            v.extend([[q[0]+s*y/l*w/2,q[1]-s*x/l*w/2,q[2]] for s in (-1,1)])
            if i:f.extend(([2*i-2,2*i-1,2*i],[2*i-1,2*i+1,2*i]))
        return mesh(v,f)
    if op=='scatter':
        m,field=ins;n=integer(p['count'],1,20000);r=random.Random(seed^integer(p['seed'],0,2**32-1))
        v=m['vertices'];faces=m['triangles']
        check(faces,'empty scatter surface')
        def area(t):
            a,b,c=(v[i] for i in t);u=[x-y for x,y in zip(b,a)];w=[x-y for x,y in zip(c,a)]
            return math.hypot(*(u[i-2]*w[i-1]-u[i-1]*w[i-2] for i in range(3)))*.5
        masses=[area(t) for t in faces];check(sum(masses)>1e-12,'degenerate scatter surface')
        out=[]
        for index in r.choices(range(len(faces)),weights=masses,k=n):
            a,b,c=[v[i] for i in faces[index]];x,y=r.random(),r.random()
            if x+y>1:x,y=1-x,1-y
            q=[j*(1-x-y)+k*x+l*y for j,k,l in zip(a,b,c)]
            out.append({'position':q,'scale':.25+abs(fld(field,q))})
        return out
    if op=='instance':
        pts,m=ins;n=len(pts);v=m['vertices'];f=m['triangles'];at=m['attributes']
        check(n*len(v)<=V and n*len(f)<=2*V,'instance expansion exceeds budget')
        return mesh([[x*s+y for x,y in zip(q,row['position'])] for row in pts for s in [row['scale']] for q in v],
                    [[j+i*len(v) for j in fce] for i in range(n) for fce in f],
                    {k:ls*n for k,ls in at.items()})
    if op=='translate':
        m=ins[0];o=vec(p['offset'],3)
        return mesh([[x+y for x,y in zip(v,o)] for v in m['vertices']],m['triangles'],m['attributes'])
    if op=='join':
        a,b=ins;n=len(a['vertices']);m=len(b['vertices'])
        check(n+m<=V and len(a['triangles'])+len(b['triangles'])<=2*V,'join exceeds mesh budget')
        at,bt=a['attributes'],b['attributes']
        return mesh(a['vertices']+b['vertices'],a['triangles']+[[j+n for j in f] for f in b['triangles']],
                    {k:at.get(k,[0]*n)+bt.get(k,[0]*m) for k in at.keys()|bt.keys()})
    if op=='attribute':
        m,f=ins;k=p['name'];check(ident(k) and len(m['attributes'])<16,'attribute limit')
        return mesh(m['vertices'],m['triangles'],dict(m['attributes'],**{k:[fld(f,v) for v in m['vertices']]}))
    if op=='sphere':return {'center':vec(p['center'],3),'radius':num(p['radius'],.001,1000)}
    if op=='union':
        # Flatten, with a bounded number of SDF primitives before sampling.
        parts=[p for q in ins for p in q.get('union',[q])]
        check(len(parts)<=16,'volume primitive budget exceeded');return {'union':parts}
    if op=='volume':
        n=integer(p['side'],2,40);span=num(p['size'],.01,1000);step=span/(n-1)
        data=[sdf(ins[0],[a*step-span/2 for a in (i,j,k)]) for k in range(n) for j in range(n) for i in range(n)]
        return {'dimensions':[n]*3,'origin':[-span/2]*3,'spacing':step,'values':data}
    raise ValueError('unknown operator')

class Evaluator:
    def __init__(self, budget=16*1024*1024):
        self.cache=OrderedDict();self.bytes=0;self.limit=budget
    def evaluate(self,doc):
        seed=integer(doc['seed'],0,2**32-1)
        defs=doc.get('subgraphs',{});check(isinstance(defs,dict) and len(defs)<=16,'invalid subgraphs')
        graphs={'@':{'nodes':doc['nodes'],'output':doc['output']},**defs}
        check(all(ident(k) and k not in OPS for k in defs),'invalid custom node name')
        check(sum(len(g['nodes']) for g in graphs.values())<=256,'graph quota exceeded')
        plans={}; in_progress=set()
        def validate(scope):
            if scope in plans:return plans[scope]
            check(scope not in in_progress,'custom-subgraph cycle');in_progress.add(scope)
            g=graphs[scope];nodes=g['nodes'];arguments=g.get('arguments',[])
            check(isinstance(nodes,dict) and len(nodes)<=128 and all(ident(k) for k in nodes)
                  and isinstance(arguments,list) and len(arguments)<=8 and
                  all(t in {'mesh','field','curve','points','sdf','volume','number'} for t in arguments),'invalid graph')
            local={};stack=set()
            def infer(k):
                if k in local:return local[k]
                check(k in nodes and k not in stack,'missing or cyclic node: '+str(k));stack.add(k)
                n=nodes[k];op=n['op'];inp=n.get('in',[])
                check(isinstance(inp,list) and len(inp)<=8 and all(ident(q) for q in inp),'invalid inputs')
                p=n.get('params',{})
                check(isinstance(p,dict),'invalid params')
                if op=='arg':
                    check(not inp and p.keys()=={'index'} and scope!='@','invalid argument node')
                    out=arguments[integer(p['index'],0,len(arguments)-1)]
                else:
                    check(op in OPS or op in defs,'unknown operator')
                    expect,out=OPS[op] if op in OPS else (graphs[op].get('arguments',[]),validate(op))
                    check([infer(x) for x in inp]==expect,'port type or arity mismatch')
                    check(p.keys()==(DEFS[op] if op in OPS else set()),'operator parameters mismatch')
                local[k]=out;stack.remove(k);return out
            for k in nodes:infer(k)
            result=infer(g['output']);plans[scope]=result;in_progress.remove(scope);return result
        for scope in graphs:validate(scope)
        salt=sha256(canonical(defs)).hexdigest()
        stats={'evaluations':0,'cache_hits':0}
        def graph(scope,arguments=()):
            g=graphs[scope];remember={}
            def go(k):
                if k in remember:return remember[k]
                n=g['nodes'][k];op=n['op'];p=n.get('params',{})
                if op=='arg':return arguments[p['index']]
                q=[go(j) for j in n.get('in',[])]
                key=sha256(canonical([seed,salt if op in defs else '',op,p,[x[0] for x in q]])).hexdigest()
                if key in self.cache:
                    self.cache.move_to_end(key);out=self.cache[key][0];stats['cache_hits']+=1
                else:
                    stats['evaluations']+=1
                    check(stats['evaluations']<=256,'expanded graph budget exceeded')
                    out=graph(op,q)[1] if op in defs else ops(op,[x[1] for x in q],p,seed)
                    size=len(canonical(out));check(size<=self.limit,'node output budget exceeded')
                    while self.bytes+size>self.limit:
                        self.bytes-=self.cache.popitem(last=False)[1][1]
                    self.cache[key]=(out,size);self.bytes+=size
                remember[k]=(key,out);return remember[k]
            return go(g['output'])
        _,out=graph('@')
        return {'type':plans['@'],'output':out,'sha256':sha256(canonical(out)).hexdigest(),**stats,'cache_bytes':self.bytes}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    try:
        check(a.input.stat().st_size<=2*1024*1024,'input size exceeded')
        data=canonical(Evaluator().evaluate(json.loads(a.input.read_text())))
        with a.output.open('xb') as out:out.write(data)
    except (KeyError,TypeError,ValueError,OverflowError,OSError) as e:p.exit(2,'MossGeometry: '+str(e)+'\n')
