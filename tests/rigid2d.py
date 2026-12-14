"""Exercise the engine rigid-2d CLI with symmetric, continuous AABB fixtures."""
from math import isclose
import json
import pathlib
import subprocess
import sys
import tempfile

engine = pathlib.Path(sys.argv[1] if len(sys.argv)>1 else "build/engine").resolve()

def run(scene, ok=True, raw=False):
    with tempfile.TemporaryDirectory() as folder:
        filename=pathlib.Path(folder,"scene.json")
        filename.write_text(json.dumps(scene))
        p=subprocess.run([str(engine),"rigid-2d",str(filename)],capture_output=True,text=True,timeout=15)
    if not ok:
        assert p.returncode==2 and "rigid-2d:" in p.stderr and not p.stdout, p
        return
    assert p.returncode==0,p.stderr
    return p.stdout if raw else json.loads(p.stdout)["samples"]

def body(i,bx,**k):
    return {"id":i,"box":bx,**k}

def near(x,y,eps=1e-6):
    assert isclose(x,y,abs_tol=eps,rel_tol=0), (x,y)

def at(sample,id):
    return next(b for b in sample["bodies"] if b["id"]==id)

zero={"gravity":[0,0],"hz":60,"substeps":1}
fall=run({"bodies":[body(1,[0,0,4,4])],"ticks":60})[-1]
near(at(fall,1)["velocity"][1],980);near(at(fall,1)["box"][1],494.08333333333)
rest=run({"bodies":[body(1,[10,0,10,10]),body(5,[-50,100,200,5],mass=0)],"ticks":100})[-1]
near(at(rest,1)["box"][1],90);near(at(rest,1)["velocity"][1],0)
assert all(not rest["saturated"] and c["normal"]==[0,1] and c["normal_impulse"]>0 for c in rest["contacts"])
assert len(rest["contacts"])==1
thin=run({"bodies":[body(1,[0,0,5,5],velocity=[12000,0]),body(2,[30,-10,.2,40],mass=0)],"config":zero})[-1]
near(at(thin,1)["box"][0],25);near(at(thin,1)["velocity"][0],0)
assert thin["contacts"][0]["normal"]==[1,0] and thin["contacts"][0]["normal_impulse"]==12000
bounce=run({"bodies":[body(1,[0,0,5,5],velocity=[240,0],restitution=1),body(2,[7,-10,2,40],mass=0,restitution=1)],"config":zero})[-1]
near(at(bounce,1)["box"][0],0);near(at(bounce,1)["velocity"][0],-240)
frugal=run({"bodies":[body(1,[0,0,5,5],velocity=[24,0],restitution=1),body(2,[5,-10,2,40],mass=0,restitution=1)],"config":{**zero,"bounce_threshold":25}})[-1]
near(at(frugal,1)["velocity"][0],0)
weighted_scene={"bodies":[body(9,[10,0,4,4],mass=3,restitution=1),body(1,[0,0,4,4],velocity=[600,0],mass=1,restitution=1)],"config":zero}
weighted=run(weighted_scene)[-1]
near(at(weighted,1)["velocity"][0],-300);near(at(weighted,9)["velocity"][0],300)
assert [b["id"] for b in weighted["bodies"]]==[1,9]
assert run(weighted_scene,raw=True)==run({**weighted_scene,"bodies":list(reversed(weighted_scene["bodies"]))},raw=True)
mixed=run({"config":zero,"bodies":[body(1,[0,0,3,3],mass=2)],"ticks":3,"sample_every":1,
           "actions":[{"tick":1,"id":1,"impulse":[120,0]},{"tick":2,"id":1,"force":[0,120]}]})
for f in mixed: near(at(f,1)["velocity"][0],60)
near(at(mixed[0],1)["velocity"][1],0);near(at(mixed[1],1)["velocity"][1],1);near(at(mixed[2],1)["velocity"][1],1)
floor=body(2,[-100,10,300,5],mass=0,friction=1)
slide=run({"config":{"substeps":1},"ticks":10,"bodies":[body(1,[0,0,10,10],velocity=[100,0],friction=0),floor]})[-1]
stopped=run({"config":{"substeps":1},"ticks":10,"bodies":[body(1,[0,0,10,10],velocity=[100,0],friction=1),floor]})[-1]
near(at(slide,1)["velocity"][0],100);near(at(stopped,1)["velocity"][0],0)
near(at(stopped,1)["box"][1],0)
free=run({"config":zero,"bodies":[body(1,[0,0,5,5],velocity=[12000,0],layer=1,mask=2),
                                body(2,[30,-10,.2,40],mass=0,layer=2,mask=0)]})[-1]
near(at(free,1)["box"][0],200);assert free["contacts"]==[]
overlap=run({"config":zero,"bodies":[body(1,[0,0,5,5]),
                                   body(2,[4,-1,5,7],mass=0)]})[-1]
near(at(overlap,1)["box"][0],-1)
assert overlap["contacts"][0]["normal_impulse"]==0
limited=run({"config":{**zero,"max_impacts":1},
             "bodies":[body(1,[0,0,1,1],velocity=[1000,0],restitution=1),
                       body(2,[2,-2,.2,5],mass=0,restitution=1),body(3,[-1.2,-2,.2,5],mass=0,restitution=1)]})[-1]
assert limited["saturated"] and -1<=at(limited,1)["box"][0]<=1
corner=run({"config":zero,"bodies":[body(1,[0,0,4,4],velocity=[180,180]),body(2,[5,-10,4,40],mass=0),body(3,[-10,5,30,4],mass=0)]})[-1]
assert len(corner["contacts"])==2 and not corner["saturated"]
near(at(corner,1)["box"][0],1);near(at(corner,1)["box"][1],1)
near(at(corner,1)["velocity"][0],0);near(at(corner,1)["velocity"][1],0)

edge=run({"config":zero,"bodies":[body(1,[0,0,4,4],velocity=[60,60]),
                                  body(2,[5,-10,4,40],mass=0),body(3,[-10,5,30,4],mass=0)]})[-1]
assert len(edge["contacts"])==2 and not edge["saturated"]
assert at(edge,1)["velocity"]==[0,0]

pile=run({"bodies":[body(10,[-50,100,100,4],mass=0)]+
                    [body(i+1,[0,90-i*10,10,10]) for i in range(4)],"ticks":150,"sample_every":10})
assert not any(a["saturated"] for a in pile)
for i in range(4):
    near(at(pile[-1],i+1)["box"][1],90-i*10,.012)
    near(at(pile[-1],i+1)["velocity"][1],0,.33)

bad=[
 {"bodies":[body(1,[0,0,1,1]),body(1,[0,0,1,1])]},
 {"bodies":[body(0,[0,0,1,1])]},
 {"bodies":[body(1,[0,0,-1,1])]},
 {"bodies":[body(1,[0,0,1,1],mass=-1)]},
 {"bodies":[body(1,[0,0,1,1],friction=2)]},
 {"config":{"hz":0},"bodies":[]},
 {"config":{"substeps":9},"bodies":[]},
 {"ticks":0,"bodies":[]},
 {"bodies":[body(1,[0,0,1,1],mass=0)],"actions":[{"tick":1,"id":1,"force":[1,1]}]},
 {"bodies":[body(1,[0,0,1,1])],"actions":[{"tick":1,"id":1,"force":[1,1],"impulse":[1,1]}]},
]
for s in bad: run(s,ok=False)
print("rigid-2d: 14 physics fixtures and 10 invalid inputs pass")
