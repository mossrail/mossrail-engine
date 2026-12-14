"""Bounded deterministic NPC simulation for authored, fictional gameplay grids."""
import re

from mossrail_document import Fault,decode,sha
from mossrail_npc_decision import choose
from mossrail_npc_needs import prepare,commit
from mossrail_npc_perception import observe
from mossrail_npc_steering import advance

SCHEMA="mossrail.npc-simulation/v1"
REPORT="mossrail.npc-simulation-report/v1"
FIELDS=frozenset(("schema","rows","ticks","vision","hearing","ttl","actors","stimuli","goal"))
ACTOR=frozenset(("id","at","group","leader","offset","patrol","relations","hunger","fatigue","mode","schedule"))
STIM=frozenset(("tick","id","at","noise","kind","active"))
ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}\Z")
MODES=frozenset(("hfsm","behavior-tree","utility","decision-tree"))


def need(condition,message):
    if not condition:
        raise Fault("MR_NPC_SIM_SCHEMA",message)


def integer(x,lo,hi):
    return type(x) is int and lo<=x<=hi


def ident(x):
    return type(x) is str and ID.fullmatch(x) is not None


def open_cell(rows,p):
    return (type(p) is list and len(p)==2 and integer(p[0],0,len(rows[0])-1)
            and integer(p[1],0,len(rows)-1) and rows[p[1]][p[0]]==".")


def parse(raw):
    try:
        q=decode(raw)
    except Fault:
        raise Fault("MR_NPC_SIM_SCHEMA","Expected strict UTF-8 simulation JSON.") from None
    need(type(q) is dict and set(q)==FIELDS and q["schema"]==SCHEMA,"Expected exact NPC simulation v1 document.")
    rows=q["rows"]
    need(type(rows) is list and 1<=len(rows)<=48 and type(rows[0]) is str and 1<=len(rows[0])<=48
         and all(type(r) is str and len(r)==len(rows[0]) and set(r)<={".","#"} for r in rows),
         "Expected a rectangular fictional grid using '.' and '#'.")
    need(integer(q["ticks"],1,120) and integer(q["vision"],0,32)
         and integer(q["hearing"],0,32) and integer(q["ttl"],0,32),"Invalid tick or perception limits.")
    need(type(q["actors"]) is list and 1<=len(q["actors"])<=8,"Expected one to eight simulated actors.")
    agents={}; placement=set()
    for a in q["actors"]:
        need(type(a) is dict and a.keys()==ACTOR and ident(a["id"]) and a["id"] not in agents
             and open_cell(rows,a["at"]) and tuple(a["at"]) not in placement
             and all(a[k] is None or ident(a[k]) for k in ("group","leader"))
             and type(a["offset"]) is list and len(a["offset"])==2 and all(integer(d,-16,16) for d in a["offset"])
             and type(a["patrol"]) is list and 1<=len(a["patrol"])<=16 and all(open_cell(rows,p) for p in a["patrol"])
             and type(a["relations"]) is dict and len(a["relations"])<=32
             and all(ident(k) and integer(v,-100,100) for k,v in a["relations"].items())
             and integer(a["hunger"],0,100) and integer(a["fatigue"],0,100)
             and type(a["mode"]) is str and a["mode"] in MODES and type(a["schedule"]) is list,
             "Invalid or duplicate actor, controls, or initial placement.")
        placement.add(tuple(a["at"]))
        agents[a["id"]]=a
    for a in q["actors"]:
        if a["leader"] is not None:
            leader=agents.get(a["leader"])
            need(leader is not None and leader["leader"] is None and leader["id"]!=a["id"]
                 and a["group"] is not None and leader["group"]==a["group"],"Invalid formation leader or group.")
    timeline={}
    need(type(q["stimuli"]) is list and len(q["stimuli"])<=256,"Expected at most 256 timed stimuli.")
    used=set()
    for s in q["stimuli"]:
        need(type(s) is dict and s.keys()==STIM and ident(s["id"]) and s["id"] not in agents
             and integer(s["tick"],0,q["ticks"]-1) and open_cell(rows,s["at"]) and integer(s["noise"],0,32)
             and type(s["kind"]) is str and s["kind"] in ("threat","ally","neutral","supply")
             and type(s["active"]) is bool and (s["tick"],s["id"]) not in used,
             "Invalid or duplicate timed stimulus.")
        used.add((s["tick"],s["id"]))
        timeline.setdefault(s["tick"],[]).append(s)
    goal=q["goal"]
    need(goal is None or (type(goal) is dict and goal.keys()=={"agent","at"} and ident(goal["agent"])
                          and goal["agent"] in agents and open_cell(rows,goal["at"])),"Invalid scenario goal.")
    return q,agents,timeline


def run(workspace,scenario):
    raw,_=workspace.read(scenario,128*1024)
    q,agents,timeline=parse(raw)
    ordered=sorted(agents,key=lambda id:(agents[id]["leader"] is not None,id))
    positions={k:a["at"] for k,a in agents.items()}
    patrols={k:0 for k in agents}
    memories={k:{} for k in agents}
    previous={k:None for k in agents}
    needs={k:None for k in agents}
    active={}
    traces=[]
    goal=q["goal"]
    reached=-1 if goal and positions[goal["agent"]]==goal["at"] else None
    for tick in range(q["ticks"]):
        for change in timeline.get(tick,[]):
            if change["active"]:
                active[change["id"]]={key:change[key] for key in ("id","at","noise","kind")}
            else:
                active.pop(change["id"],None)
        orders=[]
        consumed=set()
        for id in ordered:
            config=agents[id]; before=positions[id]
            evidence=observe(q["rows"],before,list(active.values()),memories[id],tick,
                             vision=q["vision"],hearing=q["hearing"],ttl=q["ttl"],relations=config["relations"])
            memories[id]=evidence["memory"]
            target=evidence["target"]; threat=evidence["threat"]
            seen=set(evidence["visible"])|set(evidence["heard"])
            supplies=[row for key,row in sorted(active.items()) if key in seen and row["kind"]=="supply"]
            remembered=sorted(memories[id].values(),key=lambda node:(-node["tick"],node["id"]))
            board={"threat":threat is not None,
                   "visible_target":target is not None and target["id"] in evidence["visible"] and target["kind"]!="supply",
                   "heard_target":target is not None and target["id"] in evidence["heard"] and target["kind"]!="supply",
                   "remembered_target":any(row["id"] not in seen for row in remembered),
                   "supply_positions":[row["at"] for row in supplies]}
            n=prepare({**config,"at":before},tick,needs[id],board)
            board.update(hunger=n["hunger"],fatigue=n["fatigue"],need_food=n["hunger"]>=65 and bool(supplies),
                         scheduled_rest=n["activity"]=="rest")
            decision=choose(board,previous[id],{"mode":config["mode"]});previous[id]=decision["state"]
            chosen=decision["intent"]
            if chosen in ("patrol","form") and n["activity"] in ("forage","rest") and not threat:
                chosen=n["activity"]
            if chosen=="rest":
                dest=before
            elif chosen=="forage" and n["supply_positions"]:
                dest=n["supply_positions"][0]
            elif chosen in ("chase","cover","flee") and (threat or target):
                dest=(threat or target)["at"]
            elif chosen=="search" and remembered:
                dest=remembered[0]["at"]
            elif config["leader"] is not None and chosen in ("patrol","form"):
                chosen="form"
                leader=positions[config["leader"]]
                dest=[leader[0]+config["offset"][0],leader[1]+config["offset"][1]]
                if not open_cell(q["rows"],dest):
                    dest=before
            else:
                chosen="patrol"
                patrol=config["patrol"]
                current=patrols[id]
                if before==patrol[current]:
                    current=(current+1)%len(patrol)
                    patrols[id]=current
                dest=patrol[current]
            movement=advance(q["rows"],before,chosen,dest,
                             occupied=[pos for other,pos in positions.items() if other!=id],
                             threat=threat["at"] if threat is not None else None)
            after=movement["next"];positions[id]=after
            supply=next((s for s in supplies if s["at"]==after),None)
            needs[id]=commit(n,chosen,after,supply["at"] if supply else None)
            if supply is not None and needs[id]["performed"]=="consume_supply":
                active.pop(supply["id"],None)
                consumed.add(supply["id"])
            orders.append({"id":id,"before":before,"after":after,"senses":evidence,"board":board,
                           "decision":{**decision,"selected_intent":chosen},"movement":movement,
                           "needs":needs[id],"goap":n["goap"]})
        if goal is not None and reached is None and positions[goal["agent"]]==goal["at"]:
            reached=tick
        traces.append({"tick":tick,"actors":orders,"consumed_supplies":sorted(consumed)})
    return {"schema":REPORT,"passed":goal is None or reached is not None,"scenario_sha256":sha(raw),
            "goal":{**goal,"reached":reached is not None,"first_tick":reached} if goal is not None else None,
            "frames":traces}
