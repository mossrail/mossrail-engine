"""Headless CLI exercises rotational impulses, circle/OBB contacts and joints."""
import json
import math
import pathlib
import subprocess
import sys
import tempfile

engine=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else "build/engine").resolve()
zero={"gravity":[0,0]}
def run(bodies, ticks=1, config=zero, joints=(), actions=(), *, invalid=False, raw=False):
    scene={"config":config,"ticks":ticks,"sample_every":1,"bodies":bodies,"joints":joints,"actions":actions}
    with tempfile.TemporaryDirectory() as folder:
        p=pathlib.Path(folder,"scene.json")
        p.write_text(json.dumps(scene))
        result=subprocess.run([str(engine),"rigid-shape-2d",str(p)],text=True,capture_output=True,timeout=15)
    if invalid:
        assert result.returncode==2 and "rigid-shape-2d:" in result.stderr and not result.stdout,result
        return
    assert result.returncode==0,result.stderr
    return result.stdout if raw else json.loads(result.stdout)["samples"]
def body(i, center, *, radius=2,half=None,**values):
    shape={"type":"box","half":half} if half is not None else {"type":"circle","radius":radius}
    return {"id":i,"shape":shape,"center":center,**values}
def at(s,i):
    return next(b for b in s["bodies"] if b["id"]==i)
def close(a,b,tol=1e-7):
    assert math.isclose(a,b,abs_tol=tol,rel_tol=0),(a,b)

spin=run([body(1,[0,0],mass=2)],actions=[{"tick":1,"id":1,"angular_impulse":4}])[-1]
close(at(spin,1)["angular_velocity"],1)
close(at(spin,1)["angle"],1/60)
assert at(spin,1)["center"]==[0,0]
leverage=run([body(1,[0,0],mass=2)],actions=[{"tick":1,"id":1,"impulse":[0,8],"point":[2,0]}])[-1]
close(at(leverage,1)["velocity"][1],4)
close(at(leverage,1)["angular_velocity"],4)
obb=run([body(1,[0,0],half=[3,1],mass=3)],actions=[{"tick":1,"id":1,"angular_impulse":10}])[-1]
close(at(obb,1)["angular_velocity"],1)

circles=[body(1,[0,0],mass=1,velocity=[120,0],restitution=1),body(2,[6,0],mass=3,restitution=1)]
impact=run(circles,4)[-1]
close(at(impact,1)["velocity"][0],-60);close(at(impact,2)["velocity"][0],60)
close(at(impact,1)["angular_velocity"],0)
assert run(circles,4,raw=True)==run(circles[::-1],4,raw=True)

floor=body(2,[0,10],half=[150,2],mass=0,friction=1)
rolling=run([body(1,[0,6],velocity=[20,0],friction=1),floor],60,config={"gravity":[0,150]})[-1]
flat=run([body(1,[0,6],velocity=[20,0],friction=0),floor],60,config={"gravity":[0,150]})[-1]
close(at(flat,1)["velocity"][0],20)
close(at(flat,1)["angular_velocity"],0)
assert 12 < at(rolling,1)["velocity"][0] < 15 and 5 < at(rolling,1)["angular_velocity"] < 8
close(at(rolling,1)["center"][1],6,.02)
assert len(rolling["contacts"])==1
close(rolling["contacts"][0]["normal"][0],0)
close(rolling["contacts"][0]["normal"][1],1)

ramp=body(2,[0,8],half=[25,1],angle=math.pi/8,mass=0,friction=0,restitution=1)
basin=run([body(1,[0,-5],velocity=[0,120],restitution=1,friction=0),ramp],15)[-1]
assert at(basin,1)["velocity"][0]>80 and at(basin,1)["velocity"][1]<-80
close(math.hypot(*at(basin,1)["velocity"]),120,1e-4)
offset=run([body(1,[0,-2],radius=1,velocity=[80,0],friction=0),
            body(2,[9,0],half=[2,4],friction=0)],16)[-1]
assert at(offset,2)["angular_velocity"]>1 and at(offset,2)["angle"]>0
close(at(offset,1)["angular_velocity"],0,1e-5)
flatBox=run([body(1,[0,-5],half=[3,2],angle=.25),floor],130,config={"gravity":[0,150]})[-1]
assert abs(at(flatBox,1)["angle"])<.02
close(at(flatBox,1)["center"][1],6,.04)
assert len(flatBox["contacts"])==2

pin=body(1,[0,0],radius=1,mass=0)
bob=body(2,[30,0],radius=1)
wire={"a":1,"b":2,"length":30}
pendulum=run([pin,bob],160,config={"gravity":[0,98]},joints=[wire])
assert max(abs(math.hypot(*at(s,2)["center"])-30) for s in pendulum)<.08
assert max(at(s,2)["center"][1] for s in pendulum)>25
jointBox=body(2,[22,0],half=[4,3],velocity=[1,20])
offsetWire={**wire,"length":math.hypot(20,1),"anchor_b":[-2,1]}
swing=run([pin,jointBox],60,joints=[offsetWire])[-1]
assert abs(at(swing,2)["angle"])>.1
q=at(swing,2);a=q["angle"]
center=q["center"];anchor=[center[0]-2*math.cos(a)-math.sin(a),center[1]-2*math.sin(a)+math.cos(a)]
close(math.hypot(*anchor),offsetWire["length"],.06)
noCollision=run([body(1,[0,0],mass=0),body(2,[1,0])],1,joints=[{"a":1,"b":2,"length":1}])[-1]
assert noCollision["contacts"]==[]
withCollision=run([body(1,[0,0],mass=0),body(2,[1,0])],1,
                  joints=[{"a":1,"b":2,"length":1,"collide_connected":True}])[-1]
assert len(withCollision["contacts"])==1
# The circle overlaps the rect's bounds but not the Euclidean corner.
nearCorner=run([body(1,[2.8,2.8],radius=1),body(2,[0,0],half=[2,2],mass=0)])[-1]
assert nearCorner["contacts"]==[]
masked=run([body(1,[0,0],layer=1,mask=2),body(2,[1,0],mass=0,layer=2,mask=0)])[-1]
assert masked["contacts"]==[]
limited=run([pin,body(2,[34,0],radius=1)],1,joints=[{**wire,"max_force":3}],config={**zero,"substeps":1})[-1]
close(at(limited,2)["velocity"][0],-.05)

run([body(1,[0,0],radius=0)],invalid=True)
run([body(1,[0,0],half=[4,-1])],invalid=True)
run([body(1,[0,0],mass=-1)],invalid=True)
run([body(1,[0,0]),body(1,[0,0])],invalid=True)
run([body(1,[0,0]),body(2,[0,0])],joints=[{"a":1,"b":9,"length":1}],invalid=True)
run([body(1,[0,0]),body(2,[0,0])],joints=[{"a":1,"b":2,"length":0}],invalid=True)
run([body(1,[0,0],mass=0)],actions=[{"tick":1,"id":1,"angular_impulse":10}],invalid=True)
run([body(1,[0,0])],actions=[{"tick":1,"id":1,"angular_impulse":1,"impulse":[0,1]}],invalid=True)
run([body(1,[0,0])],config={**zero,"substeps":17},invalid=True)
print("rigid-shape-2d: 16 functional/replay checks and 9 invalid inputs pass")
