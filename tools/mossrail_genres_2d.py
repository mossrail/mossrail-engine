"""Seven playable 2D genre starter rules; no authored assets or UI dependencies."""
from copy import deepcopy

DIRS={"left":(-1,0),"right":(1,0),"up":(0,-1),"down":(0,1)}
ROUTE=((0,2),(1,2),(2,2),(3,2),(4,2),(5,2),(5,3),(5,4))
SLOTS={"west":(2,1),"bend":(4,1),"exit":(6,4)}
TOWERS={"bolt":(4,2,3),"burst":(6,2,4)}
WAVES=((4,5),(5,6,7),(7,8,9))
FLEETS=(((1,4),),((2,4),),((0,4),(1,6)))
PUZZLE_TARGETS={(4,2),(5,3)}


def _cmd(action,**kwargs):
    return {"action":action,**kwargs}


def _moves(*directions):
    return [_cmd("move",direction=d) for d in directions]


TEMPLATES={
    "metroidvania":{
        "name":"Estação Lacrada",
        "help":["Explore os compartimentos e colete o impulso e o salto.",
                "Cruze a porta magnética com impulso, passe o desnível com salto e abra a saída."],
        "actions":["move","collect","dash","jump","open"],
        "demo":[*_moves("right"),_cmd("collect"),*_moves("right"),_cmd("dash",direction="right"),
                _cmd("collect"),*_moves("right"),_cmd("jump",direction="right"),
                *_moves("right","right"),_cmd("open")],
    },
    "rpg":{
        "name":"Selo da Cripta",
        "help":["Aceite a missão e avance até a cripta. O protetor é fraco contra magia.",
                "Ataque, defenda, lance magia ou use poção em turno; leve o selo de volta ao guia."],
        "actions":["move","talk","attack","guard","cast","potion","search"],
        "demo":[_cmd("talk"),*_moves("right","right"),_cmd("cast"),_cmd("attack"),_cmd("search"),
                *_moves("left","left"),_cmd("talk")],
    },
    "shoot-em-up":{
        "name":"Corredor Orbital",
        "help":["Movimente-se entre três faixas; dispare antes de os invasores passarem.",
                "Os tiros viajam dois espaços por turno. Intercepte toda a frota para vencer."],
        "actions":["move","fire","wait"],
        "demo":[_cmd("fire"),_cmd("wait"),*_moves("right"),_cmd("fire"),
                *_moves("left","left"),_cmd("fire"),*_moves("right"),_cmd("fire")],
    },
    "beat-em-up":{
        "name":"Pátio da Virada",
        "help":["Aproxime-se até uma unidade. Jab prepara um chute mais forte.",
                "Vigie a indicação de ataque carregado. Esquivar evita a próxima resposta."],
        "actions":["advance","retreat","jab","kick","dodge"],
        "demo":[_cmd("advance"),_cmd("jab"),_cmd("kick"),
                _cmd("advance"),_cmd("jab"),_cmd("kick")],
    },
    "puzzle":{
        "name":"Caixas da Oficina",
        "help":["Empurre as duas caixas até as marcas. Você não pode puxar.",
                "Desfaça movimentos se uma caixa ficar presa."],
        "actions":["move","undo"],
        "demo":_moves("right","right","left","down","right","right"),
    },
    "tower-defense":{
        "name":"Passagem das Hortas",
        "help":["Construa posições na borda da rota antes de lançar uma onda.",
                "As torres usam alcance Manhattan; cada inimigo abatido financia a defesa seguinte."],
        "actions":["build","launch","tick"],
        "demo":[_cmd("build",slot="bend",tower="bolt"),_cmd("launch"),_cmd("tick",ticks=20),
                _cmd("build",slot="west",tower="bolt"),_cmd("launch"),_cmd("tick",ticks=20),
                _cmd("launch"),_cmd("tick",ticks=20)],
    },
    "visual-novel":{
        "name":"O Livro do Portão",
        "help":["Escute a arquivista antes de seguir o indício.",
                "Confiança e prova material mudam o desfecho do conselho."],
        "actions":["choose"],
        "demo":[_cmd("choose",choice="listen"),_cmd("choose",choice="archive"),_cmd("choose",choice="share")],
    },
}


def _need(ok,message):
    if not ok:
        raise ValueError(message)


def _new_fleet(state):
    state["ships"]=[{"lane":lane,"y":y} for lane,y in FLEETS[state["wave"]-1]]


def start(slug, seed):
    _need(type(slug) is str and slug in TEMPLATES,"Unknown 2D genre.")
    _need(type(seed) is int and 0<=seed<=0xffffffff,"Seed must be uint32.")
    s={"slug":slug,"seed":seed,"status":"playing","turn":0,"notice":""}
    if slug=="metroidvania":
        s.update(pos=0,abilities=[],gates={"magnetic":False,"ledge":False},rooms=9)
    elif slug=="rpg":
        s.update(pos=0,hp=12,mana=4,inventory={"potion":0,"seal":0},
                 quest="available",enemy_hp=8,found_potion=False,seal_taken=False)
    elif slug=="shoot-em-up":
        s.update(lane=1,hp=3,wave=1,ships=[],shots=[],hits=0,escaped=0)
        _new_fleet(s)
    elif slug=="beat-em-up":
        s.update(pos=0,hp=8,combo=0,knockouts=0,foe={"pos":2,"hp":5,"windup":False})
    elif slug=="puzzle":
        s.update(width=7,height=5,player=[1,2],crates=[[2,2],[3,3]],
                 targets=[list(p) for p in sorted(PUZZLE_TARGETS)],undo=[])
    elif slug=="tower-defense":
        s.update(credits=7,base_hp=5,wave=0,clock=0,phase="ready",towers={},
                 enemies=[],queue=[],kills=0,escaped=0,route=[list(p) for p in ROUTE],
                 slots={k:list(v) for k,v in SLOTS.items()})
    else:
        s.update(node="arrival",trust=0,evidence=False,ending=None,choices=["listen","rush"])
    return s


def _shape(cmd,*fields):
    _need(cmd.keys()=={"action",*fields},"Unexpected action arguments.")


def _direction(cmd, axes=("left","right")):
    _shape(cmd,"direction")
    direction=cmd["direction"]
    _need(type(direction) is str and direction in axes,"Invalid direction.")
    return DIRS[direction]


def _metroid(s,c,a):
    p=s["pos"]
    if a=="collect":
        _shape(c)
        ability={1:"dash",4:"jump"}.get(p)
        _need(ability and ability not in s["abilities"],"No new ability at this position.")
        s["abilities"].append(ability)
    elif a=="open":
        _shape(c)
        _need(p==8 and all(s["gates"].values()),"Exit still locked.")
        s["status"]="won"
    else:
        dx,_=_direction(c)
        if a=="dash":
            _need("dash" in s["abilities"],"Dash is not unlocked.")
        if a=="jump":
            _need("jump" in s["abilities"],"Jump is not unlocked.")
        q=p
        for _ in range(2 if a=="dash" else 1):
            n=q+dx
            if not 0<=n<s["rooms"]: break
            edge={q,n}
            locked="magnetic" if edge=={2,3} else "ledge" if edge=={5,6} else None
            if locked and not s["gates"][locked]:
                if a!={"magnetic":"dash","ledge":"jump"}[locked]:
                    s["notice"]="Route blocked by an ability gate."
                    break
                s["gates"][locked]=True
            q=n
        s["pos"]=q


def _rpg(s,c,a):
    fighting=s["pos"]==2 and s["enemy_hp"]>0
    if a=="move":
        _need(not fighting,"An enemy blocks this corridor.")
        dx,_=_direction(c)
        s["pos"]=max(0,min(2,s["pos"]+dx))
        if s["pos"]==1 and not s["found_potion"]:
            s["found_potion"]=True
            s["inventory"]["potion"]+=1
        return
    _shape(c)
    if a=="talk":
        _need(s["pos"]==0,"The guide is in town.")
        if s["quest"]=="available":
            s["quest"]="active"
        elif s["inventory"]["seal"]>0:
            s["inventory"]["seal"]-=1
            s["quest"]="returned"
            s["status"]="won"
        else :
            s["notice"]="Find the seal in the crypt."
        return
    if a=="search":
        _need(s["pos"]==2 and not fighting and not s["seal_taken"],"Seal is inaccessible or already taken.")
        s["inventory"]["seal"]+=1
        s["seal_taken"]=True
        return
    if a=="potion":
        _need(s["inventory"]["potion"]>0,"No potion remains.")
        s["inventory"]["potion"]-=1
        s["hp"]=min(12,s["hp"]+5)
    else:
        _need(fighting,"There is no enemy in range.")
        if a=="cast":
            _need(s["mana"]>=2,"Insufficient mana.")
            s["mana"]-=2
            s["enemy_hp"]=max(0,s["enemy_hp"]-5)
        elif a=="attack":
            s["enemy_hp"]=max(0,s["enemy_hp"]-3)
    if fighting and s["enemy_hp"]:
        s["hp"]=max(0,s["hp"]-(1 if a=="guard" else 2+(s["seed"]&1)))
        if not s["hp"]: s["status"]="lost"


def _shmup(s,c,a):
    if a=="move":
        dx,_=_direction(c)
        s["lane"]=max(0,min(2,s["lane"]+dx))
    else:
        _shape(c)
        if a=="fire": s["shots"].append({"lane":s["lane"],"y":0})
    for ship in s["ships"]: ship["old"]=ship["y"]; ship["y"]-=1
    for shot in sorted(s["shots"],key=lambda item:-item["y"]):
        old=shot["y"]
        shot["y"]+=2
        candidates=[j for j,ship in enumerate(s["ships"]) if ship["lane"]==shot["lane"]
                    and ship["old"]>=old and ship["y"]<=shot["y"]]
        if candidates:
            index=min(candidates,key=lambda j:s["ships"][j]["old"])
            s["ships"].pop(index)
            s["hits"]+=1
            shot["y"]=12
    s["shots"]=[shot for shot in s["shots"] if shot["y"]<10]
    for ship in s["ships"]:
        ship.pop("old",None)
        if ship["y"]<=0:
            s["escaped"]+=1
            if ship["lane"]==s["lane"]: s["hp"]=max(0,s["hp"]-1)
    s["ships"]=[ship for ship in s["ships"] if ship["y"]>0]
    if not s["hp"]: s["status"]="lost"
    elif not s["ships"]:
        if s["wave"]==len(FLEETS):
            s["status"]="won" if not s["escaped"] else "lost"
        else:
            s["wave"]+=1
            _new_fleet(s)


def _beat(s,c,a):
    _shape(c)
    foe=s["foe"]
    if a=="advance": s["pos"]=min(5,s["pos"]+1)
    if a=="retreat": s["pos"]=max(0,s["pos"]-1)
    reach=abs(s["pos"]-foe["pos"])<=1
    if a in ("jab","kick") and reach:
        damage=2 if a=="jab" else 2+(2 if s["combo"] else 0)
        foe["hp"]=max(0,foe["hp"]-damage)
        s["combo"]=min(3,s["combo"]+1) if a=="jab" else 0
    elif a!="dodge":
        s["combo"]=0
    if not foe["hp"]:
        s["knockouts"]+=1
        s["combo"]=0
        if s["knockouts"]==2:
            s["status"]="won"
        else:
            s["foe"]={"pos":4,"hp":6,"windup":False}
        return
    if foe["windup"]:
        if reach and a!="dodge":
            s["hp"]=max(0,s["hp"]-(1+(s["seed"]&1)))
        foe["windup"]=False
    elif reach:
        foe["windup"]=True
    else:
        foe["pos"]+=1 if foe["pos"]<s["pos"] else -1
    if not s["hp"]: s["status"]="lost"


def _sokoban(s,c,a):
    if a=="undo":
        _shape(c)
        _need(bool(s["undo"]),"No puzzle move to undo.")
        snapshot=s["undo"].pop()
        s["player"],s["crates"]=snapshot["player"],snapshot["crates"]
        return
    dx,dy=_direction(c,tuple(DIRS))
    p=s["player"]
    q=[p[0]+dx,p[1]+dy]
    def floor(v):
        return 0<v[0]<s["width"]-1 and 0<v[1]<s["height"]-1
    if not floor(q):
        s["notice"]="Wall."
        return
    box=s["crates"].index(q) if q in s["crates"] else None
    if box is not None:
        r=[q[0]+dx,q[1]+dy]
        if not floor(r) or r in s["crates"]:
            s["notice"]="Crate cannot move."
            return
    s["undo"]=(s["undo"]+[{"player":p[:],"crates":[b[:] for b in s["crates"]]}])[-32:]
    if box is not None: s["crates"][box]=r
    s["player"]=q
    if {tuple(b) for b in s["crates"]}==PUZZLE_TARGETS:
        s["status"]="won"


def _defense_step(s):
    s["clock"]+=1
    if s["queue"] and s["clock"]%2==1:
        s["enemies"].append({"hp":s["queue"].pop(0),"tile":-1,"born":s["clock"]})
    for enemy in s["enemies"]: enemy["tile"]+=1
    survivors=[]
    for enemy in s["enemies"]:
        if enemy["tile"]>=len(ROUTE):
            s["escaped"]+=1
            s["base_hp"]=max(0,s["base_hp"]-1)
        else: survivors.append(enemy)
    s["enemies"]=survivors
    for slot,tower in sorted(s["towers"].items()):
        x,y=SLOTS[slot]
        _,reach,damage=TOWERS[tower]
        candidates=[e for e in s["enemies"] if e["hp"]>0 and
                    abs(x-ROUTE[e["tile"]][0])+abs(y-ROUTE[e["tile"]][1])<=reach]
        if not candidates: continue
        target=max(candidates,key=lambda e:(e["tile"],-e["born"]))
        target["hp"]-=damage
        if tower=="burst":
            for neighbor in candidates:
                if neighbor is not target and abs(neighbor["tile"]-target["tile"])<=1:
                    neighbor["hp"]-=1
    dead=sum(e["hp"]<=0 for e in s["enemies"])
    s["kills"]+=dead
    s["credits"]+=2*dead
    s["enemies"]=[e for e in s["enemies"] if e["hp"]>0]
    if not s["base_hp"]: s["status"]="lost"
    elif not s["enemies"] and not s["queue"]:
        s["phase"]="ready"
        if s["wave"]==len(WAVES): s["status"]="won"


def _defense(s,c,a):
    if a=="build":
        _shape(c,"slot","tower")
        slot,tower=c["slot"],c["tower"]
        _need(type(slot) is str and slot in SLOTS and slot not in s["towers"] and
              type(tower) is str and tower in TOWERS and s["phase"]=="ready","Invalid or occupied placement.")
        price=TOWERS[tower][0]
        _need(s["credits"]>=price,"Not enough credits.")
        s["credits"]-=price
        s["towers"][slot]=tower
    elif a=="launch":
        _shape(c)
        _need(s["phase"]=="ready","An enemy wave is already active.")
        s["queue"]=list(WAVES[s["wave"]])
        s["wave"]+=1
        s["phase"]="wave"
        s["clock"]=0
    else:
        _shape(c,"ticks")
        ticks=c["ticks"]
        _need(type(ticks) is int and 1<=ticks<=64 and s["phase"]=="wave","Launch a wave before ticking.")
        for _ in range(ticks):
            _defense_step(s)
            if s["phase"]!="wave" or s["status"]!="playing": break


def _novel(s,c,a):
    _shape(c,"choice")
    option=c["choice"]
    _need(type(option) is str and option in s["choices"],"Choice is unavailable.")
    if s["node"]=="arrival":
        if option=="listen": s["trust"]+=1
        s["node"]="investigation"
        s["choices"]=["archive","market"]
    elif s["node"]=="investigation":
        if option=="archive":
            if s["trust"]>0: s["evidence"]=True
            else: s["notice"]="The archive stayed closed without an introduction."
        else: s["notice"]="You heard rumors, but found no record."
        s["node"]="council"
        s["choices"]=["share","accuse","leave"]
    else:
        won=option=="share" and s["evidence"] and s["trust"]>0
        s["ending"]="common-record" if won else {"share":"unproven","accuse":"broken-trust","leave":"departure"}[option]
        s["status"]="won" if won else "lost"
        s["choices"]=[]


_HANDLERS={"metroidvania":_metroid,"rpg":_rpg,"shoot-em-up":_shmup,
           "beat-em-up":_beat,"puzzle":_sokoban,"tower-defense":_defense,"visual-novel":_novel}


def step(slug,state,cmd):
    _need(type(slug) is str and slug in _HANDLERS,"Unknown 2D genre.")
    _need(type(state) is dict and state.get("slug")==slug and state.get("status")=="playing" and
          type(state.get("turn")) is int and 0<=state["turn"]<10000,"State is not playable.")
    _need(type(cmd) is dict and type(cmd.get("action")) is str and
          cmd["action"] in TEMPLATES[slug]["actions"],"Unknown action.")
    try:
        result=deepcopy(state)
        result["turn"]+=1
        result["notice"]=""
        _HANDLERS[slug](result,cmd,cmd["action"])
        return result
    except (KeyError,TypeError,IndexError,AttributeError):
        raise ValueError("Malformed genre state or command.") from None
