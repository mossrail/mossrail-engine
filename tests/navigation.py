"""Deterministic CLI, shortest paths vs independent Dijkstra, optional Godot oracle."""
from pathlib import Path
import heapq, json, os, random, subprocess, sys, tempfile, shutil
engine = Path(sys.argv[1]).resolve()
mode = "--godot" in sys.argv[2:]
test_dir = Path(__file__).resolve().parent
rng = random.Random(6482)
cases = []
for diag in ("never", "no_corner_cut"):
    for grid,start,goal in [([".#","#."],[0,0],[1,1]),(["...."]*4,[0,0],[3,3]),
                            (["."],[0,0],[0,0]),(["#"],[0,0],[0,0]),
                            (["."],[-1,0],[0,0])]:
        cases.append(dict(grid=grid,start=start,goal=goal,diagonal=diag))
    for i in range(120):
        w,h=rng.randint(2,32),rng.randint(2,28)
        density=rng.uniform(.04,.5)
        g=[["#" if rng.random()<density else "." for x in range(w)] for y in range(h)]
        a,b=(rng.randrange(w),rng.randrange(h)),(rng.randrange(w),rng.randrange(h))
        g[a[1]][a[0]]=g[b[1]][b[0]]="."
        cases.append(dict(grid=["".join(r) for r in g],start=list(a),goal=list(b),diagonal=diag))
def oracle(case):
    g=case["grid"]
    start,goal=tuple(case["start"]),tuple(case["goal"])
    def free(x,y): return 0<=y<len(g) and 0<=x<len(g[0]) and g[y][x]=="."
    def cost(a,b):
        x,y=a; u,v=b
        dx,dy=abs(u-x),abs(v-y)
        if max(dx,dy)!=1 or not free(u,v): return 0
        if dx and dy:
            if case["diagonal"]=="never" or not free(u,y) or not free(x,v): return 0
            return 1414
        return 1000
    if not free(*start) or not free(*goal): return False,0,cost
    queue=[(0,start)]
    distances={start:0}
    while queue:
        d,p=heapq.heappop(queue)
        if distances[p]!=d: continue
        if p==goal: return True,d,cost
        for i in [-1,0,1]:
            for j in [-1,0,1]:
                q=(p[0]+i,p[1]+j)
                edge=cost(p,q)
                if edge and d+edge<distances.get(q,1<<30):
                    distances[q]=d+edge
                    heapq.heappush(queue,(d+edge,q))
    return False,0,cost
with tempfile.TemporaryDirectory() as td:
    path=Path(td)/"query.json"
    cmd=[str(engine),"navigation","path",str(path)]
    records=[]
    for case in cases:
        found,total,cost=oracle(case)
        for scenario in (case,case | {"tie_break":"prefer_goal"}):
            path.write_text(json.dumps(scenario))
            output=subprocess.check_output(cmd)
            assert output==subprocess.check_output(cmd),"non-deterministic"
            out=json.loads(output)
            assert (out["found"],out["cost"])==(found,total),(case,out)
            route=out["cells"]
            if found:
                assert route[0]==case["start"] and route[-1]==case["goal"]
                edges=[cost(p,q) for p,q in zip(route,route[1:])]
                assert all(edges) and sum(edges)==total
            else: assert not route
        records.append([found,total])
    for query in ({"grid":[".##","."],"start":[0,0],"goal":[0,0]},
                  {"grid":["x"],"start":[0,0],"goal":[0,0]},
                  {"grid":["."],"start":[3.4,0],"goal":[0,0]},
                  {"grid":["."],"start":[2**64-1,0],"goal":[0,0]},
                  {"grid":["."],"start":[0,0],"goal":[0,0],"tie_break":"typo"}):
        path.write_text(json.dumps(query))
        result=subprocess.run(cmd,capture_output=True)
        assert result.returncode==1 and json.loads(result.stderr)["code"]=="navigation_input"
    print(f"Navigation: {len(records)} Dijkstra checks and deterministic repeats, per strategy, 5 invalid inputs")
    if mode:
        godot=os.environ.get("GODOT") or shutil.which("godot") or shutil.which("godot4")
        assert godot, "Set GODOT to a Godot 4 executable"
        project=Path(td)/"godot"
        shutil.copytree(test_dir/"godot-nav",project)
        path.write_text(json.dumps(cases))
        p=subprocess.run([godot,"--headless","--path",str(project),"--script","oracle.gd","--",str(path)],check=True,capture_output=True,text=True,timeout=60)
        line=next((line for line in p.stdout.splitlines() if line.startswith("ORACLE:")),None)
        assert line is not None,(p.stdout,p.stderr)
        assert json.loads(line[7:])==records
        print(f"Godot AStarGrid2D: {len(records)}/{len(records)} same reachability and cost")
