import argparse,json,math,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_creative_rig3d import run,skin,axisq,solve,fk
from mossrail_anim3d_ik import norm,sub
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
rig=[{'id':'root','offset':[0,0,0]}, {'id':'elbow','parent':'root','offset':[1,0,0]},
     {'id':'tip','parent':'elbow','offset':[1,0,0]}]
verts=[[1,1,0],[1,0,1],[2,1,0]];rows=[{'root':.5,'elbow':.5},{'elbow':1},{'tip':1}]
pose={'elbow':axisq([1,0,0],math.pi)}
def error(a,b): return max(norm(sub(x,y)) for x,y in zip(a,b))
linear=skin(rig,pose,verts,rows,'linear');dq=skin(rig,pose,verts,rows)
assert abs(norm(sub(dq[0],[1,0,0]))-1)<1e-11 and norm(sub(linear[0],[1,0,0]))<1e-11
assert error(dq[1:],linear[1:])<1e-11
flipped=skin(rig,{'elbow':[-x for x in pose['elbow']]},verts,rows)
# At exactly 180 degrees the input float's small w preserves the chosen hemisphere.
assert error(dq,flipped)<1e-11
goal=[.9,1.3,.2]
res={name:solve(rig,{},['root','elbow','tip'],goal,name)[1] for name in ('ccd','fabrik')}
assert max(res.values())<1e-6,res
hinge=[*rig[:1],dict(rig[1],hinge={'axis':[0,0,1],'radians':[-.1,.1]},roll=.75),rig[2]]
constrained=solve(hinge,{},['root','elbow','tip'],[.5,0,0],'ccd')[1]
assert constrained>1.4 and abs(fk(hinge,{})['elbow'][1][0]-math.sin(.375))<1e-11
mapped=run({'bones':[dict(b,offset=[2,0,0]) if b.get('parent') else b for b in rig],
  'vertices':verts,'weights':rows,'retarget':{'source':rig,'rotations':pose,'map':{b['id']:b['id'] for b in rig}}})
assert abs(mapped['rotations']['elbow'][0])>1-1e-10 and abs(mapped['posed']['tip'][0][0]-4)<1e-10
with tempfile.TemporaryDirectory() as tmp:
    src,out,re=map(lambda n:Path(tmp)/n,('source.json','rig.json','reopen.json'))
    src.write_text(json.dumps({'bones':rig,'vertices':verts,'weights':rows,'rotations':pose,'triangles':[[0,1,2]],
        'paint':[{'center':verts[0],'bone':'elbow','radius':.25,'strength':.75}],'cap':2}))
    def cli(i,o): subprocess.run([sys.executable,str(ROOT/'tools/mossrail_creative_rig3d.py'),str(i),str(o)],check=True)
    cli(src,out);cli(out,re)
    saved=json.loads(out.read_text())
    assert saved['weights'][0]['elbow']>.6 and saved['weights'][1]==rows[1]
    assert max(abs(sum(r.values())-1) for r in saved['weights'])<1e-12
    assert out.read_bytes()==re.read_bytes() and saved['triangles']==[[0,1,2]]
    native={'version':1,'clip':{'version':1,'duration':2,'loop':False,
        'joints':[{'id':b['id'],**({'parent':b['parent']} if b.get('parent') else {}),'rest':{'translation':b['offset']}} for b in rig],
        'tracks':[{'joint':'elbow','rotation':{'keys':[[0,pose['elbow']]]}}]},
        'vertices':[{'position':v,'weights':[[k,w] for k,w in row.items()]} for v,row in zip(verts,rows)],
        'triangles':[[0,1,2]]}
    src.write_text(json.dumps(native))
    cp=subprocess.run([str(ROOT/'build/engine'),'pose3d','skin','--in',str(src),'--time','0'],capture_output=True,text=True)
    assert cp.returncode==0,cp.stderr
    oracle=error(json.loads(cp.stdout)['samples'][0]['vertices'],linear)
    assert oracle<1e-11,oracle
for row in ({},{'missing':1},{'root':-1}):
    try: skin(rig,pose,verts,[row,*rows[1:]])
    except ValueError: pass
    else: raise AssertionError('invalid weight accepted')
result={'section':135,'ik_residual':res,'limited_reach_residual':constrained,'native_linear_error':oracle,
        'twist_radius_linear':norm(sub(linear[0],[1,0,0])),'twist_radius_dq':norm(sub(dq[0],[1,0,0])),
        'lossless_authoring_roundtrip':True,'retarget_and_brush':True,'scope':'rigid CPU, own JSON exchange'}
a.evidence.write_text(json.dumps(result,indent=2)+'\n');print(result)
