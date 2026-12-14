#!/usr/bin/env python3
"""Bounded, deterministic turn-based combat state reducer for fictional games."""
import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import stat
import sys


ID = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,63}\Z")


class CombatError(ValueError):
    def __init__(self, code, location, message):
        super().__init__(message)
        self.data = {"code": code, "location": location, "message": message}


def fail(code, where, why):
    raise CombatError(code, where, why)


def check(obj, required, where, optional=()):
    if not isinstance(obj, dict) or not set(required) <= obj.keys() <= set(required)|set(optional):
        fail("CR_SCHEMA", where, "Missing or unknown fields.")
    return obj


def num(value, low, high, where):
    if type(value) is not int or not low <= value <= high:
        fail("CR_SCHEMA", where, f"Expected integer in {low}–{high}.")
    return value


def name(value, where):
    if not isinstance(value, str) or not ID.fullmatch(value):
        fail("CR_SCHEMA", where, "Expected an ASCII identifier of 1–64 characters.")
    return value


def seq(value, low, high, where):
    if not isinstance(value,list) or not low<=len(value)<=high:
        fail("CR_SCHEMA", where, f"Expected {low}–{high} array items.")
    return value


@dataclass(frozen=True)
class Effect:
    name: str
    duration: int
    strength: int


@dataclass(frozen=True)
class Ability:
    id: str
    kind: str
    power: int
    target: str
    cooldown: int
    effects: tuple


@dataclass(frozen=True)
class Fighter:
    id: str
    team: str
    hp: int
    armor: int
    abilities: tuple


@dataclass(frozen=True)
class Encounter:
    fighters: tuple
    abilities: tuple


def effect(raw, where):
    check(raw, ("name","duration"), where, ("strength",))
    typ=raw["name"]
    if typ not in ("poison","stun"):
        fail("CR_SCHEMA",where+".name","Expected poison or stun.")
    return Effect(typ,num(raw["duration"],1,20,where+".duration"),
                  num(raw.get("strength",1),1,1 if typ=="stun" else 1000,where+".strength"))


def compile_encounter(raw):
    check(raw,("version","fighters","abilities"),"encounter")
    num(raw["version"],1,1,"encounter.version")
    abilities={}
    for i,row in enumerate(seq(raw["abilities"],1,128,"encounter.abilities")):
        where=f"encounter.abilities[{i}]"
        check(row,("id","kind","power","target","cooldown","effects"),where)
        aid=name(row["id"],where+".id")
        if aid in abilities:
            fail("CR_DUPLICATE_ID",where+".id","Duplicate ability ID.")
        kind,target=row["kind"],row["target"]
        if kind not in ("damage","heal") or target not in ("enemy","ally","self") or (kind=="damage")!=(target=="enemy"):
            fail("CR_SCHEMA",where,"Damage needs an enemy; healing needs ally or self.")
        effects=tuple(sorted((effect(e,where+".effects") for e in seq(row["effects"],0,2,where+".effects")),
                             key=lambda x:x.name))
        if len({e.name for e in effects})!=len(effects) or (kind=="heal" and effects):
            fail("CR_SCHEMA",where+".effects","Distinct hostile effects only on damage abilities.")
        abilities[aid]=Ability(aid,kind,num(row["power"],1,10000,where+".power"),target,
                              num(row["cooldown"],0,20,where+".cooldown"),effects)
    fighters=[]
    ids=set()
    for i,row in enumerate(seq(raw["fighters"],2,32,"encounter.fighters")):
        where=f"encounter.fighters[{i}]"
        check(row,("id","team","max_hp","armor","abilities"),where)
        fid=name(row["id"],where+".id")
        if fid in ids:
            fail("CR_DUPLICATE_ID",where+".id","Duplicate fighter ID.")
        ids.add(fid)
        known=tuple(name(a,where+".abilities") for a in seq(row["abilities"],1,128,where+".abilities"))
        if len(set(known))!=len(known) or any(a not in abilities for a in known):
            fail("CR_SCHEMA",where+".abilities","Abilities must be unique IDs from this encounter.")
        fighters.append(Fighter(fid,name(row["team"],where+".team"),num(row["max_hp"],1,10000,where+".max_hp"),
                                num(row["armor"],0,10000,where+".armor"),tuple(sorted(known))))
    if len({f.team for f in fighters})<2:
        fail("CR_SCHEMA","encounter.fighters","At least two teams are required.")
    return Encounter(tuple(fighters),tuple(abilities[k] for k in sorted(abilities)))


def bootstrap(encounter):
    return {"version":1,"turn":0,"active":encounter.fighters[0].id,"stunned":False,
            "fighters":{f.id:{"hp":f.hp,"cooldowns":{},"effects":{}} for f in encounter.fighters}}


def own_state(encounter, state):
    check(state,("version","turn","active","stunned","fighters"),"state")
    num(state["version"],1,1,"state.version")
    num(state["turn"],0,1000000000,"state.turn")
    if type(state["stunned"]) is not bool:
        fail("CR_SCHEMA","state.stunned","Expected Boolean stun marker.")
    if state["active"] is not None:
        name(state["active"],"state.active")
    if not isinstance(state["fighters"],dict) or state["fighters"].keys()!={f.id for f in encounter.fighters}:
        fail("CR_SCHEMA","state.fighters","Expected the entire encounter roster.")
    abilities={a.id:a for a in encounter.abilities}
    owned={}
    for f in encounter.fighters:
        where="state.fighters."+f.id
        src=check(state["fighters"][f.id],("hp","cooldowns","effects"),where)
        hp=num(src["hp"],0,f.hp,where+".hp")
        cds=src["cooldowns"];effects=src["effects"]
        if (not isinstance(cds,dict) or not cds.keys()<=set(f.abilities) or not isinstance(effects,dict) or
            not effects.keys()<={"poison","stun"} or (hp==0 and (cds or effects))):
            fail("CR_SCHEMA",where,"Invalid cooldown or status maps.")
        cds={aid:num(v,1,abilities[aid].cooldown+1,where+".cooldowns."+aid) for aid,v in sorted(cds.items())}
        if any(not abilities[aid].cooldown for aid in cds):
            fail("CR_SCHEMA",where+".cooldowns","Zero-cooldown abilities cannot have a cooldown timer.")
        cleaned={}
        for typ,values in sorted(effects.items()):
            check(values,("duration","strength"),where+".effects."+typ)
            e=effect({"name":typ,**values},where+".effects."+typ)
            cleaned[typ]={"duration":e.duration,"strength":e.strength}
        owned[f.id]={"hp":hp,"cooldowns":cds,"effects":cleaned}
    active=state["active"]
    living={f.team for f in encounter.fighters if owned[f.id]["hp"]}
    if (len(living)<=1 and (active is not None or state["stunned"])) or (
        len(living)>1 and (active not in owned or not owned[active]["hp"])):
        fail("CR_SCHEMA","state.active","Active fighter does not match surviving teams.")
    return OwnedState({**state,"fighters":owned},living)


@dataclass
class OwnedState:
    value: dict
    teams: set


def reduce(encounter, source, command):
    owned=own_state(encounter,source)
    state=owned.value
    actor_id=state["active"]
    if actor_id is None:
        fail("CR_FINISHED","state.active","Encounter has already finished.")
    if state["turn"]>=1000000000:
        fail("CR_LIMIT","state.turn","Encounter reached its turn budget.")
    check(command,("op","expected_turn"),"command",("ability","target"))
    if num(command["expected_turn"],0,1000000000,"command.expected_turn")!=state["turn"]:
        fail("CR_STALE_TURN","command.expected_turn","The turn changed; refresh encounter state.")
    tab={f.id:f for f in encounter.fighters}
    roster=list(tab)
    actor=tab[actor_id]
    units=state["fighters"]
    events=[]
    op=command["op"]

    def hurt(fid, amount, cause):
        row=units[fid]
        lost=min(row["hp"],amount)
        row["hp"]-=lost
        events.append({"type":"damage","target":fid,"amount":lost,"cause":cause})
        if row["hp"]==0:
            row["cooldowns"].clear();row["effects"].clear()
            if not any(other.team==tab[fid].team and units[other.id]["hp"] for other in encounter.fighters):
                owned.teams.discard(tab[fid].team)
            events.append({"type":"defeated","fighter":fid})

    if op=="pass":
        check(command,("op","expected_turn"),"command")
        events.append({"type":"pass","fighter":actor_id,"stunned":state["stunned"]})
    elif op=="use":
        check(command,("op","expected_turn","ability","target"),"command")
        if state["stunned"]:
            fail("CR_STUNNED","state.active","Stunned fighter must pass.")
        aid=name(command["ability"],"command.ability")
        target=name(command["target"],"command.target")
        ability=next((a for a in encounter.abilities if a.id==aid),None)
        if ability is None or aid not in actor.abilities:
            fail("CR_ABILITY","command.ability","Ability is not equipped by this fighter.")
        if aid in units[actor_id]["cooldowns"]:
            fail("CR_COOLDOWN","command.ability","Ability is cooling down.")
        if target not in tab or not units[target]["hp"] or (
            ability.target=="self" and target!=actor_id) or (
            ability.target=="ally" and tab[target].team!=actor.team) or (
            ability.target=="enemy" and tab[target].team==actor.team):
            fail("CR_TARGET","command.target","Expected a living target of the declared team relation.")
        events.append({"type":"ability","actor":actor_id,"target":target,"ability":aid})
        destination=units[target]
        if ability.kind=="damage":
            hurt(target,max(1,ability.power-tab[target].armor),"ability")
            if destination["hp"]:
                for e in ability.effects:
                    previous=destination["effects"].get(e.name)
                    applied={"duration":e.duration,"strength":e.strength}
                    # Keep a stronger active poison, refresh only when incoming
                    # potency is comparable. Never combine max(duration,strength).
                    if previous and (previous["strength"],previous["duration"]) >= (e.strength,e.duration):
                        continue
                    destination["effects"][e.name]=applied
                    events.append({"type":"effect","target":target,"effect":e.name,**applied})
        else:
            gained=min(tab[target].hp-destination["hp"],ability.power)
            destination["hp"]+=gained
            events.append({"type":"heal","target":target,"amount":gained})
        if ability.cooldown:
            units[actor_id]["cooldowns"][aid]=ability.cooldown+1
    else:
        fail("CR_SCHEMA","command.op","Expected use or pass.")

    state["turn"]+=1
    state["active"]=None
    state["stunned"]=False
    i=roster.index(actor_id)
    for offset in range(1,len(roster)+1):
        if len(owned.teams)<=1:
            break
        fid=roster[(i+offset)%len(roster)]
        row=units[fid]
        if not row["hp"]:
            continue
        row["cooldowns"]={k:v-1 for k,v in row["cooldowns"].items() if v>1}
        poison=row["effects"].get("poison")
        if poison:
            hurt(fid,poison["strength"],"poison")
            if not row["hp"]:
                continue
        state["active"]=fid
        state["stunned"]="stun" in row["effects"]
        row["effects"]={k:{"duration":v["duration"]-1,"strength":v["strength"]}
                        for k,v in row["effects"].items() if v["duration"]>1}
        break
    winner=next(iter(owned.teams)) if len(owned.teams)==1 else None
    if state["active"] is None:
        events.append({"type":"finished","winner":winner})
    return {"version":1,"state":state,"events":events,"winner":winner}


def execute(op, data):
    if op=="start":
        check(data,("encounter",),"request")
        return {"version":1,"state":bootstrap(compile_encounter(data["encounter"]))}
    if op=="step":
        check(data,("encounter","state","command"),"request")
        return reduce(compile_encounter(data["encounter"]),data["state"],data["command"])
    fail("CR_SCHEMA","operation","Expected start or step.")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("op",choices=["start","step"])
    p.add_argument("request",type=Path)
    args=p.parse_args()
    try:
        limit=256*1024
        # Local CLI accepts regular files, not FIFOs or device streams.
        fd=os.open(args.request,os.O_RDONLY|getattr(os,"O_NONBLOCK",0))
        with os.fdopen(fd,"rb") as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                fail("CR_IO","request","Expected a regular request file.")
            data=f.read(limit+1)
        if len(data)>limit:
            fail("CR_LIMIT","request","Request exceeds 256 KiB.")
        def pairs(items):
            seen={}
            for k,v in items:
                if k in seen:
                    fail("CR_JSON","request","Duplicate JSON member.")
                seen[k]=v
            return seen
        def invalid(_):
            fail("CR_JSON","request","Invalid JSON constant.")
        response=execute(args.op,json.loads(data.decode("utf-8"),object_pairs_hook=pairs,parse_constant=invalid))
    except (CombatError, OSError, ValueError, RecursionError) as exc:
        diagnostic=exc.data if isinstance(exc,CombatError) else {
            "code":"CR_IO" if isinstance(exc,OSError) else "CR_JSON","location":"request","message":"Cannot read UTF-8 JSON request."}
        print(json.dumps({"version":1,"diagnostics":[diagnostic]}),file=sys.stderr)
        return 2
    print(json.dumps(response,separators=(",",":"),sort_keys=True))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
