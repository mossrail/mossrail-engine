import argparse,copy,json,math,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_creative_geometry import Evaluator
a=argparse.ArgumentParser();a.add_argument('--evidence',type=Path,required=True);args=a.parse_args()
nodes={}
def node(nid,op,ins=(),**p): nodes[nid]={'op':op,'in':list(ins),'params':p}
node('field','noise',scale=.6,amplitude=.8,seed=23)
node('ground','surface',['field'],side=15,size=12)
node('path','curve',positions=[[-3,-2,.1],[-1,0,.1],[3,2,.1]],steps=5)
node('ribbon','ribbon',['path'],width=.45)
node('plant','attribute',['ribbon','field'],name='materialNoise')
node('points','scatter',['ground','field'],count=132,seed=234)
node('trees','instance',['points','plant'])
node('raised','raise',['trees'])
node('scene','join',['ground','raised'])
node('sphereA','sphere',center=[0,0,0],radius=1)
node('sphereB','sphere',center=[1,0,0],radius=.55)
node('shapes','union',['sphereA','sphereB'])
node('volume','volume',['shapes'],side=17,size=4)
node('badIfRun','number',value=1e9)
defs={'raise':{'arguments':['mesh'],'nodes':{'source':{'op':'arg','params':{'index':0}},
             'res':{'op':'translate','in':['source'],'params':{'offset':[0,0,1]}}},'output':'res'}}
d={'seed':21,'nodes':nodes,'subgraphs':defs,'output':'scene'}
e=Evaluator();r=e.evaluate(d);m=r['output']
assert r['type']=='mesh' and len(m['vertices'])==3129 and len(m['triangles'])==3032
assert len(m['attributes']['materialNoise'])==len(m['vertices'])
assert r['evaluations']==10 and e.evaluate(d)['evaluations']==0
assert Evaluator().evaluate(d)['sha256']==r['sha256']
assert e.evaluate(dict(d,seed=22))['sha256']!=r['sha256']
volume=e.evaluate(dict(d,output='volume'))['output'];g=volume['values'];n=17
assert g[(8*n+8)*n+8]==-1 and g[(8*n+8)*n+12]==-.55 and min(g)>=-1
branch=copy.deepcopy(d);branch['nodes']['points']['params']['seed']=765
increment=e.evaluate(branch);assert increment['cache_hits']>=3 and increment['sha256']!=r['sha256']
cases=[
 ('cyclic',lambda q:q['nodes']['scene'].update({'in':['scene','raised']})),
 ('type',lambda q:q['nodes']['trees'].update({'in':['field','plant']})),
 ('expansion',lambda q:q['nodes']['points']['params'].update(count=10000)),
 ('subgraph',lambda q:q['subgraphs']['raise']['nodes']['res'].update(op='raise',params={}))]
for name,change in cases:
    b=copy.deepcopy(d);change(b)
    try: e.evaluate(b)
    except ValueError as ex:assert name in str(ex),(name,ex)
    else:raise AssertionError('invalid '+name)
with tempfile.TemporaryDirectory() as t:
    p=Path(t)/'g.json';p.write_text(json.dumps(d));o=Path(t)/'o.json'
    subprocess.run([sys.executable,str(ROOT/'tools/mossrail_creative_geometry.py'),str(p),str(o)],check=True)
    assert json.loads(o.read_text())['sha256']==r['sha256']
out={'section':137,'seed':21,'hash':r['sha256'],'vertices':len(m['vertices']),'triangles':len(m['triangles']),
     'volume_samples':len(g),'incremental_hits':increment['cache_hits'],'cold_eval_count':r['evaluations'],'rejections':len(cases)}
args.evidence.write_text(json.dumps(out,indent=2)+'\n');print(out)
