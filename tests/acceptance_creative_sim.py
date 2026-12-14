import argparse,itertools,json,math,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_anim3d_stream import unpack
a=argparse.ArgumentParser();a.add_argument('--evidence',type=Path,required=True);n=a.parse_args()
points=[{'x':[i*.25,1.3-j*.25,.15],'inverse_mass':int(j!=0)} for j in range(3) for i in range(3)]
edges=[]
for j,i in itertools.product(range(3),repeat=2):
 k=j*3+i
 if i<2:edges.append([k,k+1])
 if j<2:edges.append([k,k+3])
 if i<2 and j<2:edges.append([k,k+4])
points += [{'x':[1.5,1.3-j*.16,0],'inverse_mass':int(j!=0)} for j in range(5)]
tet=[[0,0,0],[.27,0,0],[0,.27,0],[0,0,.27]]
points += [{'x':[a+2,b+.7,c],'v':[.3,0,i*.2]} for i,(a,b,c) in enumerate(tet)]
points += [{'x':[a+3,b+1.05,c],'v':[0,0,i*.25]} for i,(a,b,c) in enumerate(tet)]
points += [{'x':[4,.9,0]},{'x':[4.01,.91,0]}]
rigid=list(range(18,22));soft=list(range(14,18))
scene={'frames':48,'dt':1/60,'particles':points,'self_collision':True,'spheres':[{'center':[.26,.51,.15],'radius':.14}],
       'groups':[{'kind':'cloth','indices':list(range(9)),'links':edges,'compliance':.00002},
                 {'kind':'hair','indices':list(range(9,14))},
                 {'kind':'soft','indices':soft,'links':list(itertools.combinations(soft,2)),
                  'tetrahedra':[soft],'compliance':.000001},
                 {'kind':'rigid','indices':rigid},{'kind':'particles','indices':[22,23]}],
       'fluid':{'side':16,'vortex':.22,'puffs':[{'center':[.48,.47],'radius':.17,'values':{'liquid':1,'smoke':.2,'heat':1.5,'fuel':.8}}]}}
with tempfile.TemporaryDirectory() as t:
    p=Path(t)/'i.json';p.write_text(json.dumps(scene));outputs=[]
    for j in range(2):
        o=Path(t)/(str(j)+'.json')
        subprocess.run([sys.executable,str(ROOT/'tools/mossrail_creative_sim.py'),str(p),str(o)],check=True)
        outputs.append(o.read_bytes())
    assert outputs[0]==outputs[1]
    d=json.loads(outputs[0]);frames=unpack(d['stream'])
    assert unpack(d['stream'],32,7)==frames[32:39]
    assert d['contacts']>0
    for f in frames:
        v=f['positions']
        assert v[0]==points[0]['x'] and v[9]==points[9]['x']
        assert all(abs(math.dist(v[i],v[j])-math.dist(points[i]['x'],points[j]['x']))<1e-8 for i,j in itertools.combinations(rigid,2))
        assert f['plane_penetration']<1e-15 and f['sphere_penetration']<1e-3
        assert f['liquid_error']<1e-12 and f['max_divergence']<1e-10 and f['cfl']<=.65
        assert min(f['volume_errors'])<.12 and f['edge_error']<.035
    assert frames[-1]['burned']>1 and frames[-1]['speed']<20
    assert sum(map(sum,frames[-1]['medium']['fuel']))<sum(map(sum,frames[0]['medium']['fuel']))
e={'section':139,'frames':len(frames),'contacts':d['contacts'],'liquid_error':max(f['liquid_error'] for f in frames),
   'soft_volume_error':max(f['volume_errors'][0] for f in frames),'edge_error':max(f['edge_error'] for f in frames),
   'solid_penetration':max(f['sphere_penetration'] for f in frames),'fuel_consumed':frames[-1]['burned'],
   'cache_checksum_match':True,'rigid_shape_exact_to':1e-8,'scope':'CPU XPBD 3D; Eulerian periodic 2D media'}
n.evidence.write_text(json.dumps(e,indent=2)+'\n');print(e)
