"""Sweep vs original all-pairs; byte-exact body/contact state and work counts."""
import json
import math
from pathlib import Path
import random
import subprocess
import sys
import tempfile

engine=Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as directory:
    p=Path(directory)/"scene.json"

    def run(scene, mode):
        full={**scene,"stats":True,"config":{**scene["config"],"broadphase":mode}}
        p.write_text(json.dumps(full))
        raw=subprocess.check_output([str(engine),"rigid-shape-2d",str(p)],text=True)
        obj=json.loads(raw)
        stats=obj.pop("stats")
        return json.dumps(obj,separators=(",",":")),stats

    def check(scene):
        sweep,a=run(scene,"sweep")
        brute,b=run(scene,"brute")
        assert sweep==brute
        assert a["narrowphase_tests"]==b["narrowphase_tests"]
        assert a["candidate_pair_tests"]<=b["candidate_pair_tests"]
        return a,b

    def body(i,x,y,angle,static,box):
        return {"id":i,"shape":{"type":"box","half":[3,1]} if box else {"type":"circle","radius":2},
                "center":[x,y],"angle":angle,"mass":0 if static else 1}

    for seed in range(28):
        r=random.Random(seed)
        n=30
        dense=seed%2==0
        span=6 if dense else 80
        bodies=[body(i,r.uniform(-span,span),r.uniform(-span,span),r.uniform(-math.pi,math.pi),
                     i%13==0,i%2==0) for i in range(n,0,-1)]
        for b in bodies:
            if not b["mass"]:continue
            b["velocity"]=[r.uniform(-27,27),r.uniform(-27,27)]
            b["angular_velocity"]=r.uniform(-13,13)
            if b["id"]%5==0:b["layer"]=4
            if b["id"]%3==0:b["mask"]=3
        scene={"config":{"gravity":[0,40],"substeps":2},"bodies":bodies,"ticks":12,"sample_every":1,
               "joints":[{"a":2,"b":3,"length":4,"anchor_a":[1,0]},{"a":4,"b":5,"length":5,"collide_connected":True}]}
        check(scene)
    # Touching at a large coordinate, coincident centers, long rotated OBBs,
    # and x-overlapping but sparse y are all conservative broadphase cases.
    edge={"config":{"gravity":[0,0]},"ticks":2,"bodies":[body(15,1e7-4,0,0,False,False),
          body(20,1e7,0,0,False,False),body(8,5,5,0,False,False),body(4,5,5,0,False,True),
          {**body(100,500,5,math.pi/4,True,True),"shape":{"type":"box","half":[700,.02]}},body(39,500,5,0,False,False)]}
    check(edge)
    sparse={"config":{"gravity":[0,0],"substeps":4},"ticks":1,
            "bodies":[body(i,(i//11)*30,(i%11)*30,0,i%3==0,i%2==0) for i in range(1,129)]}
    sparse["bodies"][2]["center"]=sparse["bodies"][1]["center"]
    a,b=check(sparse)
    assert b["candidate_pair_tests"]==32512
    assert a["candidate_pair_tests"]<=8 and a["narrowphase_tests"]>=1
    print(f"Sweep: 30 A/B scenes exact; sparse with 128 bodies: {a['candidate_pair_tests']} vs {b['candidate_pair_tests']} candidate tests")
