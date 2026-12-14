"""Seven bounded two-player starters; server state is reconstructed from inert history."""


def _t(name,help_,actions,demo):
    return {"name":name,"help":[help_],"actions":actions.split(),
            "demo":[{"actor":n,"action":a} for n,a in demo]}


COLORS=("red","green","blue")
TEMPLATES={
 "coop":_t("Cooperação","Segurem os interruptores juntos para cruzar.","switch release cross",
           [(1,"switch"),(2,"switch"),(2,"cross"),(1,"cross")]),
 "competitivo":_t("Competitivo","Três rodadas de pedra, papel e tesoura.","rock paper scissors",
           [(1,"rock"),(2,"scissors"),(2,"rock"),(1,"paper"),(1,"scissors"),(2,"paper")]),
 "arena":_t("Arena","Capture marcas no ponto de controle.","enter hold challenge yield",
           [(1,"enter"),(2,"challenge"),(2,"hold"),(2,"hold"),(2,"hold")]),
 "party":_t("Party","Memorize a sequência de cores e repita.","red green blue reset",[(1,c) for c in COLORS]),
 "moba":_t("MOBA","Avance tropas por uma rota até abrir o núcleo.","north south push siege core",
           [(1,"north"),(2,"south"),(1,"push"),(1,"push"),(1,"siege"),(1,"core"),(1,"core")]),
 "battle-royale":_t("Battle Royale","Recue enquanto o perímetro encolhe.","advance shelter gather wait",
           [(1,"shelter"),(2,"gather"),(1,"shelter"),(2,"wait"),(1,"wait")]),
 "multiplayer-persistente":_t("Multiplayer persistente","Deposite recursos das duas bolsas e construa.",
           "gather deposit build",[(1,"gather"),(2,"gather"),(1,"gather"),(2,"gather"),
                                   (2,"deposit"),(1,"deposit"),(1,"build")]),
}


def start(slug,seed):
    if slug not in TEMPLATES or type(seed) is not int or not 0<=seed<=0xffffffff:
        raise ValueError("Invalid template or seed.")
    s={"schema":"mossrail.genre-multi/v1","template":slug,"seed":seed,"status":"playing",
       "winner":None,"tick":0,"history":[],"players":[{"id":1},{"id":2}],"world":{}}
    for p in s["players"]:
        if slug=="coop":p.update(switch=False,crossed=False)
        elif slug=="competitivo":p.update(choice=None,score=0)
        elif slug=="arena":p["score"]=0
        elif slug=="party":p["progress"]=0
        elif slug=="moba":p.update(lane="north",waves={"north":0,"south":0},tower={"north":1,"south":1},core=2)
        elif slug=="battle-royale":p.update(radius=2,energy=3,supply=0)
        else:p.update(bag=0,contributed=0)
    s["world"]={
        "competitivo":{"round":0,"ties":0},"arena":{"holder":None},
        "party":{"sequence":list(COLORS[seed%3:]+COLORS[:seed%3])},
        "battle-royale":{"radius":2},"multiplayer-persistente":{"stock":0,"built":False},
    }.get(slug,{})
    return s


def _apply(s,c):
    slug=s["template"]
    if (type(c) is not dict or c.keys()!={"action","actor"} or type(c["actor"]) is not int or
        c["actor"] not in (1,2) or c["action"] not in TEMPLATES[slug]["actions"] or s["status"]!="playing"):
        raise ValueError("Invalid player command.")
    actor,a=c["actor"],c["action"];p,q=s["players"][actor-1],s["players"][2-actor];w=s["world"]
    s["tick"]+=1;s["history"].append(dict(c))
    def win(who):s.update(status="won",winner=who)
    if slug=="coop":
        if a=="switch":p["switch"]=True
        elif a=="release":p["switch"]=False
        elif p["switch"] and q["switch"]:
            p["crossed"]=True
            if q["crossed"]:win(0)
    elif slug=="competitivo":
        if p["choice"] is not None:raise ValueError("A choice is already committed.")
        p["choice"]=a
        if q["choice"] is not None:
            beats={"rock":"scissors","scissors":"paper","paper":"rock"}
            if a==q["choice"]:w["ties"]+=1
            else:(p if beats[a]==q["choice"] else q)["score"]+=1
            w["round"]+=1;w["last_round"]=[r["choice"] for r in s["players"]]
            p["choice"]=q["choice"]=None
            if w["round"]==3:
                if p["score"]==q["score"]:s["status"]="draw"
                else:win(p["id"] if p["score"]>q["score"] else q["id"])
    elif slug=="arena":
        if a=="enter" and w["holder"] is None:w["holder"]=actor
        elif a=="challenge" and w["holder"]==q["id"]:
            q["score"]=max(0,q["score"]-1);w["holder"]=actor
        elif a=="yield" and w["holder"]==actor:w["holder"]=None
        elif a=="hold" and w["holder"]==actor:
            p["score"]+=1
            if p["score"]==3:win(actor)
    elif slug=="party":
        if a==w["sequence"][p["progress"]]:
            p["progress"]+=1
            if p["progress"]==len(w["sequence"]):win(actor)
        else:p["progress"]=0
    elif slug=="moba":
        lane=p["lane"]
        if a in ("north","south"):p["lane"]=a
        elif a=="push":
            if q["waves"][lane]:q["waves"][lane]-=1
            else:p["waves"][lane]=min(2,p["waves"][lane]+1)
        elif a=="siege" and p["waves"][lane]==2:
            q["tower"][lane]=0;p["waves"][lane]=0
        elif a=="core" and not q["tower"][lane]:
            q["core"]-=1
            if not q["core"]:win(actor)
    elif slug=="battle-royale":
        if a=="advance":p["radius"]=min(3,p["radius"]+1)
        elif a=="shelter":p["radius"]=max(0,p["radius"]-1)
        elif a=="gather" and p["radius"]>=2 and not p["supply"]:p["supply"]=1
        w["radius"]=max(0,2-s["tick"]//2)
        for r in s["players"]:
            if r["radius"]>w["radius"]:
                if r["supply"]:r["supply"]-=1
                else:r["energy"]=max(0,r["energy"]-1)
        alive=[r["id"] for r in s["players"] if r["energy"]]
        if len(alive)==1:win(alive[0])
        elif not alive:s["status"]="draw"
    else:
        if a=="gather":p["bag"]=min(4,p["bag"]+1)
        elif a=="deposit":
            take=min(p["bag"],12-w["stock"]);p["bag"]-=take;p["contributed"]+=take;w["stock"]+=take
        elif w["stock"]>=4 and all(r["contributed"]>=1 for r in s["players"]):
            w["stock"]-=4;w["built"]=True;win(0)
    if s["tick"]>=96 and s["status"]=="playing":s["status"]="draw"


def step(slug,state,cmd):
    if type(state) is not dict or state.get("template")!=slug or type(state.get("history")) is not list or len(state["history"])>96:
        raise ValueError("Invalid local match snapshot.")
    s=start(slug,state.get("seed"))
    for action in state["history"]:_apply(s,action)
    def same(a,b):
        if type(a) is not type(b):return False
        if type(a) is dict:return a.keys()==b.keys() and all(same(v,b[k]) for k,v in a.items())
        if type(a) is list:return len(a)==len(b) and all(same(x,y) for x,y in zip(a,b))
        return a==b
    if not same(s,state):raise ValueError("Snapshot diverges from authoritative replay.")
    _apply(s,cmd)
    return s
