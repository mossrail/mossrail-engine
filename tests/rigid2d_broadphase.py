"""A/B sweeps against the same solver's brute-force path; no wall-time promises."""
import json
import pathlib
import random
import subprocess
import sys
import tempfile

engine=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else "build/engine").resolve()
base={"gravity":[0,0],"hz":60,"substeps":1}

def body(id,x,y,w=4,h=4,**fields):
    return {"id":id,"box":[x,y,w,h],**fields}

def run(scene, enabled):
    scene={**scene,"config":{**scene.get("config",{}),"broadphase":enabled},"measure_pairs":True}
    with tempfile.TemporaryDirectory() as folder:
        path=pathlib.Path(folder,"scene.json")
        path.write_text(json.dumps(scene))
        p=subprocess.run([str(engine),"rigid-2d",str(path)],text=True,capture_output=True,timeout=15)
    assert p.returncode==0,p.stderr
    result=json.loads(p.stdout)
    stats=result.pop("pair_stats")
    return result,stats

def compare(scene):
    a,sa=run(scene,True)
    b,sb=run(scene,False)
    # Exact numeric replay, not just near equality: all sampled positions,
    # velocities, normal impulses, order, saturation and frame numbers.
    assert a==b,(a,b)
    assert sa["sweep_passes"]==sb["sweep_passes"] and sa["possible_pairs"]==sb["possible_pairs"]
    assert sa["position_checks"]==sb["position_checks"]
    assert sa["narrow_checks"]<=sb["narrow_checks"]
    return a,sa,sb

sparse=[body(i+1,1000+i*20,(i%9)*32,velocity=[40,-25]) for i in range(96)]
sparse.extend([body(101,0,2,velocity=[12000,0]),body(102,30,0,.2,12,mass=0)])
a,sa,sb=compare({"bodies":sparse,"ticks":6,"sample_every":1,"config":base})
assert a["samples"][0]["contacts"] and a["samples"][0]["contacts"][0]["normal"]==[1,0]
assert sa["narrow_checks"]*20 < sb["narrow_checks"] and sa["dense_fallbacks"]==0
print("sparse (98 bodies): {}/{} narrow sweeps, {} positional checks in either".format(
    sa["narrow_checks"],sb["narrow_checks"],sa["position_checks"]))

vertical=[body(i+1,0,i*14,velocity=[200,0]) for i in range(40)]
_,sa,sb=compare({"bodies":vertical,"ticks":3,"sample_every":1,"config":base})
assert sa["x_slab_pairs"]==sb["narrow_checks"] and sa["narrow_checks"]==0
print("vertical separation (40 bodies): {} X-slab visits, {} narrow sweeps".format(sa["x_slab_pairs"],sa["narrow_checks"]))

dense=[body(i+1,i*6,0,velocity=[18000,0]) for i in range(40)]
_,sa,sb=compare({"bodies":dense,"ticks":3,"sample_every":1,"config":base})
assert sa["dense_fallbacks"]==sa["sweep_passes"] and sa["narrow_checks"]==sb["narrow_checks"]
print("dense moving envelopes (40 bodies): {} fallback passes; {}/{} narrow sweeps".format(
      sa["dense_fallbacks"],sa["narrow_checks"],sb["narrow_checks"]))

corner={
    "config":base,"ticks":5,"sample_every":1,
    "bodies":[body(1,0,0,velocity=[60,60]),body(2,5,-10,4,40,mass=0),
              body(3,-10,5,30,4,mass=0),body(4,-1,0,.2,2,mass=0,layer=2,mask=0)]
}
a,_,_=compare(corner)
assert a["samples"][0]["bodies"][0]["velocity"]==[0,0]
assert len(a["samples"][0]["contacts"])==2

for seed in range(24):
    r=random.Random(seed)
    bodies=[]
    for i in range(15):
        bodies.append(body(i+1,(i%5)*10,(i//5)*10,w=5,h=5,
            velocity=[r.randint(-1700,1700),r.randint(-1700,1700)],mass=r.choice([0,1,3]),
            restitution=r.choice([0,.5,1]),friction=r.choice([0,.3,.8]),
            mask=r.choice([1,2,3,3]),layer=r.choice([1,2])))
    bodies += [body(20,-15,55,100,2,mass=0), body(21,-13,-15,1,73,mass=0),
               body(22,60,-15,1,73,mass=0),body(23,-15,-15,100,1,mass=0)]
    r.shuffle(bodies)
    compare({"bodies":bodies,"config":{**base,"gravity":[0,r.randint(0,1800)],"substeps":2},
        "ticks":30,"sample_every":1})
print("broadphase: 28 paired scenarios; sampled state/contact output identical")
