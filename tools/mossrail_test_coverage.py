"""Real GCC/gcov line and branch counters for the original timeline source unit."""
from hashlib import sha256
import gzip
import json
import os
from pathlib import Path
import subprocess

from mossrail_document import fail

GXX="/usr/bin/g++"
GCOV="/usr/bin/gcov"
UNIT="core/timeline.cpp"
HARNESS=r"""#include "core/timeline.hpp"
#include <cassert>
#include <stdexcept>
int main() {
    using namespace pixel::timeline;
    Clip single(2.,false,{{"x",{{0.,0.,Curve::linear},{2.,8.,Curve::step}}}},{{1.,"cue","payload"}});
    assert(single.sample(0.).values.at("x")==0. && single.sample(1.).values.at("x")==4.);
    assert(single.sample(6.).time==2. && single.sample(6.).values.at("x")==8.);
    assert(single.events(0.,2.).size()==1 && single.events(1.,2.).empty());
    Clip loop(2.,true,{{"y",{{0.,2.,Curve::easeIn},{2.,10.,Curve::step}}}},{{0.,"beat",""}});
    assert(loop.sample(2.).time==0. && loop.sample(3.).values.at("y")==3.);
    const auto events=loop.events(-1.,4.);
    assert(events.size()==3 && events[0].time==0. && events[1].time==2. && events[2].time==4.);
    bool badTime=false,badBudget=false,badOrder=false;
    try { (void)single.sample(-1.); } catch (const std::invalid_argument&) { badTime=true; }
    try { (void)loop.events(-1.,4.,1); } catch (const std::invalid_argument&) { badBudget=true; }
    try { Clip invalid(2.,false,{{"x",{{1.,2.,Curve::linear},{1.,3.,Curve::linear}}}}); }
    catch (const std::invalid_argument&) { badOrder=true; }
    assert(badTime && badBudget && badOrder);
}
"""


def require(ok,message):
    if not ok:
        fail("MR_TEST_COVERAGE",message)


def run(root,engine,temp):
    if not all(os.access(x,os.X_OK) for x in (GXX,GCOV,"/usr/bin/prlimit")):
        return {"status":"blocked","reason":"GCC/gcov/prlimit unavailable"}
    unit=root/UNIT
    source=unit.read_bytes()
    harness=temp/"probe.cpp"
    harness.write_text(HARNESS,encoding="ascii")
    def execute(stage,*args):
        cmd=["/usr/bin/prlimit","--cpu=30","--as=1610612736","--fsize=67108864","--core=0","--",*map(str,args)]
        result=subprocess.run(cmd,cwd=temp,env={"PATH":os.defpath,"LC_ALL":"C","TMPDIR":str(temp)},
                              stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                              timeout=42,check=False)
        require(result.returncode==0,f"Native coverage {stage} failed.")
    execute("unit compilation",GXX,"-O0","-g0","-std=c++20","--coverage","-I",root,"-isystem",root/"third_party",
            "-c",unit,"-o",temp/"timeline.o")
    execute("probe compilation",GXX,"-O0","-g0","-std=c++20","--coverage","-I",root,harness,
            temp/"timeline.o","-o",temp/"probe")
    execute("assertions",temp/"probe")
    require((temp/"timeline.gcda").stat().st_size>0,"Native runtime generated no coverage data.")
    execute("extraction",GCOV,"--json-format","--branch-probabilities","--branch-counts","timeline.gcno")
    with gzip.open(temp/"timeline.gcov.json.gz","rb") as stream:
        raw=stream.read(32*1024**2+1)
    require(0<len(raw)<=32*1024**2,"Invalid coverage report size.")
    data=json.loads(raw)
    rows=[f for f in data["files"] if Path(data.get("current_working_directory",temp),f["file"]).resolve()==unit]
    require(len(rows)==1 and type(rows[0]["lines"]) is list,"Coverage did not isolate the original source unit.")
    lines={}; branches=[]
    for row in rows[0]["lines"]:
        n,count=row["line_number"],row["count"]
        edges=row.get("branches",[])
        require(type(n) is int and n>=1 and type(count) is int and count>=0 and
                all(type(x.get("count")) is int and x["count"]>=0 for x in edges),
                "Invalid gcov execution counters.")
        lines[n]=lines.get(n,0)+count
        branches.extend(e["count"] for e in edges)
    a=sum(n>0 for n in lines.values()); b=sum(n>0 for n in branches)
    require(a>0 and b>0 and source==unit.read_bytes(),"Measured source or counters changed.")
    return {"status":"passed","source":UNIT,"source_sha256":sha256(source).hexdigest(),
            "scope":"one instrumented translation unit, not the prebuilt engine",
            "compiler":data["gcc_version"],"assertions_passed":True,"harness_sha256":sha256(HARNESS.encode()).hexdigest(),
            "lines":{"covered":a,"total":len(lines)},"branches":{"covered":b,"total":len(branches)},
            "uncovered_lines":sorted(n for n,c in lines.items() if c==0)}
