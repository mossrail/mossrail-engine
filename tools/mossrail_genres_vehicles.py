"""Five fictional arcade vehicle starters with deterministic integer geometry."""
from copy import deepcopy


def _t(name, help_, extra, demo):
    return {"name":name,"help":[help_],
            "actions":["accelerate","brake","left","right","center","coast"]+extra,
            "demo":[{"action":a} for a in demo]}


TEMPLATES={
 "corrida":_t("Corrida de circuito","Atravesse os três portões na ordem.",[],["accelerate"]*12),
 "simuladores":_t("Simulador de aderência","No cascalho a aderência muda e a velocidade cai.",[],["accelerate"]*18),
 "kart":_t("Kart de coleta","Gaste o item do primeiro portão para dois ticks de boost.",
           ["boost"],["accelerate"]*4+["boost"]+["accelerate"]*6),
 "voo":_t("Voo de circuito arcade","Pegue velocidade antes de subir, passe na altura dos portões.",
          ["climb","dive","level"],["accelerate","climb"]+["accelerate"]*8),
 "combate-veicular":_t("Arena de para-choques","Marque os alvos fictícios em ordem e alcance a chegada.",
          ["tag"],["accelerate"]*4+["tag","accelerate","accelerate","tag"]+["accelerate"]*4),
}
GATES=(18,45,80)
TARGETS=(20,45)


def clamp(n,lo,hi):
    return max(lo,min(hi,n))


def start(slug,seed):
    if slug not in TEMPLATES or type(seed) is not int or not 0<=seed<2**64:
        raise ValueError("Invalid vehicle starter.")
    return {"slug":slug,"seed":seed,"status":"playing","tick":0,"x":0,"y":0,"speed":2 if slug=="voo" else 0,
            "heading":0,"altitude":0,"pitch":0,"vertical_speed":0,"stall":False,"surface":"track",
            "traction":1000,"checkpoint":0,"boost_ticks":0,"items":0,"targets_hit":0,"tag_uses":0,
            "event":"start"}


def step(slug,state,cmd):
    if (slug not in TEMPLATES or type(state) is not dict or state.get("slug")!=slug or state.get("status")!="playing"
            or type(cmd) is not dict or cmd.keys()!={"action"} or cmd["action"] not in TEMPLATES[slug]["actions"]):
        raise ValueError("Invalid vehicle action.")
    s=deepcopy(state); act=cmd["action"]; x=s["x"]; s["tick"]+=1;s["event"]="advanced"
    flying=slug=="voo";sim=slug=="simuladores"; gravel=sim and 20<=x<48
    s["surface"]="air" if flying else "gravel" if gravel else "track"
    s["traction"]=0 if flying else 450+(s["seed"]>>3)%100 if gravel else 1000
    if act in ("left","right"):
        s["heading"]=clamp(s["heading"]+(-1 if act=="left" else 1),-2,2)
    if act=="center":s["heading"]=0
    if act=="accelerate":s["speed"]+=1 if sim else 2
    if act=="brake":s["speed"]-=1 if gravel else 3
    if act=="coast" and not flying and s["tick"]%2==0:s["speed"]-=1
    if act=="boost":
        if s["items"]<1:raise ValueError("No stored boost.")
        s["items"]-=1;s["boost_ticks"]=2;s["event"]="boost-used"
    if act=="tag":
        s["tag_uses"]+=1;hit=s["targets_hit"]
        if hit<len(TARGETS) and abs(x-TARGETS[hit])<=4 and abs(s["y"])<=2:
            s["targets_hit"]+=1;s["event"]="target-marked"
        else:
            s["event"]="tag-missed"
    limit=10 if flying else 4 if gravel else 7 if sim else 8
    s["speed"]=clamp(s["speed"],0,limit); travel=s["speed"]
    if s["boost_ticks"]:
        travel+=4;s["boost_ticks"]-=1
    if flying:
        if act in ("climb","dive","level"):
            s["pitch"]={"climb":1,"dive":-1,"level":0}[act]
        s["stall"]=s["speed"]<3 and (s["pitch"]>0 or s["altitude"]>0)
        s["vertical_speed"]=-2 if s["stall"] else s["pitch"]*(s["speed"]//3)
        s["altitude"]=max(0,s["altitude"]+s["vertical_speed"])
        if s["stall"]:s["event"]="stall"
    if travel:
        sideways=s["heading"]
        if gravel and travel>=3 and sideways:sideways+=1 if sideways>0 else -1
        if flying and s["altitude"]>=2 and s["tick"]%4==0:sideways+=(s["seed"]>>1)%3-1
        s["y"]=clamp(s["y"]+sideways,-64,64)
    s["x"]+=travel;gate=s["checkpoint"]
    while gate<len(GATES) and x<GATES[gate]<=s["x"]:
        if abs(s["y"])>(10 if flying else 4 if sim else 6) or flying and not 2<=s["altitude"]<=32:
            s.update(status="lost",event="checkpoint-missed");break
        gate+=1;s["checkpoint"]=gate
        if slug=="kart" and gate==1:s["items"]+=1
        if s["event"]=="advanced":s["event"]="checkpoint"
    if s["status"]=="playing" and s["checkpoint"]==len(GATES):
        s["status"]="won" if slug!="combate-veicular" or s["targets_hit"]==len(TARGETS) else "lost"
        s["event"]="finished" if s["status"]=="won" else "targets-missing"
    if s["status"]=="playing" and s["tick"]>=64:s.update(status="lost",event="time-limit")
    return s
