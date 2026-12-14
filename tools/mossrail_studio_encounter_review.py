"""Reconcile fantasy encounter observations and compare controlled tested profiles."""

from collections import Counter, defaultdict
import hashlib
import json
import re

_ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")
_HASH=re.compile(r"[0-9a-f]{64}")
_GUARDS={"block":(8,4),"parry":(12,2),"dodge":(16,3)}
_RESOURCES=("energy","mana","stamina")


def _id(value):
    if not isinstance(value,str) or not _ID.fullmatch(value):
        raise ValueError("invalid encounter identifier")
    return value


def _int(v,lo=0,hi=10**9):
    if type(v) is not int or not lo<=v<=hi:
        raise ValueError("invalid encounter integer")
    return v


def _rows(value,limit):
    if not isinstance(value,list) or len(value)>limit:
        raise ValueError("encounter array outside limits")
    return value


def _pin(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(",",":"),ensure_ascii=True,
                                    allow_nan=False).encode("ascii")).hexdigest()


def _phases(rows,ticks):
    if rows is None:
        return [("encounter",0,ticks)]
    out=[]
    used=set()
    end=0
    for r in _rows(rows,16):
        if not isinstance(r,dict) or r.keys()!={"id","start","end"}:
            raise ValueError("invalid phase")
        label=_id(r["id"])
        if label in used:
            raise ValueError("duplicate phase")
        start=_int(r["start"],end,ticks-1)
        end=_int(r["end"],start+1,ticks)
        out.append((label,start,end))
        used.add(label)
    if not out:
        raise ValueError("empty encounter phases")
    return out


def _threats(rows):
    out=[]
    for r in _rows(rows,64):
        if (not isinstance(r,dict) or not {"id","ability"}<=r.keys() or
                r.keys()-{"id","ability","source","phase","lead_ticks","counter_kinds"}):
            raise ValueError("invalid threat declaration")
        kind=r.get("counter_kinds",list(_GUARDS))
        if not isinstance(kind,list) or any(not isinstance(k,str) or k not in _GUARDS for k in kind):
            raise ValueError("unknown counter kind")
        out.append({"id":_id(r["id"]),"ability":_id(r["ability"]),
                    "source":_id(r["source"]) if "source" in r else None,
                    "phase":_id(r["phase"]) if "phase" in r else None,
                    "lead":_int(r["lead_ticks"],0,3600) if "lead_ticks" in r else None,
                    "counters":set(kind)})
    if len({r["id"] for r in out})!=len(out):
        raise ValueError("duplicate threat declaration")
    return out


def _observe(row,actor,hz,threats):
    scenario, report=row["scenario"],row["report"]
    if scenario.get("schema")!="mossrail.arena/v1" or report.get("schema")!="mossrail.arena-report/v1":
        raise ValueError("expected arena scenario and report v1")
    raw_sha=report.get("source_sha256")
    if not isinstance(raw_sha,str) or not _HASH.fullmatch(raw_sha):
        raise ValueError("arena receipt missing source pin")
    if "source_sha256" in row and row["source_sha256"]!=raw_sha:
        raise ValueError("arena source pin mismatch")
    ticks=_int(scenario["ticks"],1,3600)
    phases=_phases(row.get("phases"),ticks)
    bounds={name:(a,b) for name,a,b in phases}
    if any(t["phase"] not in bounds and t["phase"] is not None for t in threats):
        raise ValueError("threat references unknown phase")
    timeline=_rows(report["timeline"],3600)
    events=_rows(report["events"],4096)
    if len(timeline)!=ticks:
        raise ValueError("arena timeline length mismatch")
    rules=dict((r["id"],r) for r in _rows(scenario["abilities"],128))
    initial=dict((r["id"],r) for r in _rows(scenario["actors"],128))
    if actor not in initial or set(initial)!=set(report["actors"]):
        raise ValueError("review actor or arena actor set mismatch")
    pools={key:{r:_int(v[r]) for r in ("life","shield",*_RESOURCES)} for key,v in initial.items()}
    events_by_tick=Counter()
    pending={}
    guard={}
    dealt,received,heal=Counter(),Counter(),Counter()
    phase_damage=defaultdict(Counter)
    impacts=[]
    casts=[]
    no_release=[]
    hit_ticks=[]
    previous=0
    for i,e in enumerate(events):
        kind,source=e["type"],e["source"]
        tick=_int(e["tick"],previous,ticks-1)
        previous=tick
        events_by_tick[tick]+=1
        if source not in pools:
            raise ValueError("arena event actor mismatch")
        target=e.get("target")
        ability=e.get("ability")
        if target is not None and target not in pools:
            raise ValueError("arena event target mismatch")
        key=(source,ability)
        if kind=="cast":
            if ability not in rules:
                raise ValueError("arena cast ability mismatch")
            # An accepted replacement proves the older pending cast no longer
            # exists. Native stagger cancellation has no standalone event.
            for old in tuple(k for k in pending if k[0]==source):
                cast=pending.pop(old)
                no_release.append({"source":source,"ability":old[1],"cast_tick":cast[0],
                                   "superseded_tick":tick})
            pending[key]=(tick,i)
            rule=rules[ability]
            cost=rule["cost"]
            resource=rule["resource"]
            if resource in _RESOURCES:
                pools[source][resource]-=_int(cost)
        elif kind=="guard":
            mode=e["status"]
            cost,duration=_GUARDS[mode]
            guard[source]=(mode,tick,tick+duration,i)
            pools[source]["stamina"]-=cost
        elif kind=="release" or kind=="miss" and e.get("reason")=="range-or-team":
            if key not in pending:
                raise ValueError("arena release without corresponding cast")
            cast=pending.pop(key)
            if kind=="release":
                casts.append({"source":source,"ability":ability,"target":target,"cast_tick":cast[0],
                              "release_tick":tick,"lead_ticks":tick-cast[0],"event_index":i})
            else:
                no_release.append({"source":source,"ability":ability,"cast_tick":cast[0],"miss_tick":tick})
        elif kind=="heal":
            h=_int(e["healed"])
            pools[target]["life"]+=h
            heal[target]+=h
        elif kind=="impact":
            life,shield=_int(e["life_damage"]),_int(e["shield_damage"])
            pools[target]["life"]-=life
            pools[target]["shield"]-=shield
            if source==actor:
                dealt.update(life=life,shield=shield)
            if target==actor:
                received.update(life=life,shield=shield)
                prot=guard.get(actor)
                justified=(prot is not None and prot[1]<=tick<prot[2] and e.get("status")==prot[0])
                impacts.append({"source":source,"ability":ability,"tick":tick,
                                "life":life,"shield":shield,"status":e.get("status"),
                                "counter":({"kind":prot[0],"tick":prot[1],"until":prot[2],
                                            "event_index":prot[3]} if justified else None),
                                "event_index":i})
                if life or shield:
                    hit_ticks.append(tick)
            for name,a,b in phases:
                if a<=tick<b:
                    if target==actor:
                        phase_damage[name].update(life_received=life,shield_received=shield)
                    if source==actor:
                        phase_damage[name].update(life_dealt=life,shield_dealt=shield)
        if min(pools[source].values())<0 or target is not None and min(pools[target].values())<0:
            raise ValueError("arena receipt depletes an unavailable resource or pool")
    for i,t in enumerate(timeline):
        if t.get("tick")!=i or t.get("events")!=events_by_tick[i]:
            raise ValueError("arena timeline event counts mismatch")
    if any(pools[k]!= {n:report["actors"][k][n] for n in v} for k,v in pools.items()):
        raise ValueError("arena resource/life/shield conservation failed")
    outcomes=[]
    for t in threats:
        inside=lambda x: t["phase"] is None or bounds[t["phase"]][0]<=x<bounds[t["phase"]][1]
        match=lambda e:e["ability"]==t["ability"] and (t["source"] is None or t["source"]==e["source"])
        shots=[e for e in casts if e["source"]!=actor and e["target"]==actor and match(e) and inside(e["release_tick"])]
        hits=[e for e in impacts if match(e) and inside(e["tick"])]
        counters=[e for e in hits if e["counter"] and e["counter"]["kind"] in t["counters"]]
        outcomes.append({"id":t["id"],"phase":t["phase"],"telegraphs":shots,"impacts":hits,
                         "proven_counters":len(counters),"damaging_impacts":sum(e["life"]+e["shield"]>0 for e in hits),
                         "minimum_observed_lead_ticks":min((e["lead_ticks"] for e in shots),default=None),
                         "lead_requirement_met":None if t["lead"] is None or not shots else
                            all(e["lead_ticks"]>=t["lead"] for e in shots)})
    enemies=[k for k,v in initial.items() if v["team"]!=initial[actor]["team"]]
    won=bool(enemies and pools[actor]["life"] and all(not pools[k]["life"] for k in enemies))
    control={k:v for k,v in scenario.items() if k!="commands"}
    control["commands"]=[c for c in scenario["commands"] if c["actor"]!=actor]
    ours=pools[actor]
    return {"source_sha256":raw_sha,"controlled_scenario_sha256":_pin({"scenario":control,"phases":phases}),
            "source_pin_matched":"source_sha256" in row,"damage_out":{"life":dealt["life"],"shield":dealt["shield"]},
            "damage_in":{"life":received["life"],"shield":received["shield"]},
            "life_damage_dealt_per_second":dealt["life"]*hz/ticks,
            "life_damage_received_per_second":received["life"]*hz/ticks,
            "timing_ticks":ticks,"first_damage_tick":min(hit_ticks,default=None),
            "last_damage_tick":max(hit_ticks,default=None),"actor_healed":heal[actor],
            "final_actor":ours,"resource_spent":{k:initial[actor][k]-ours[k] for k in _RESOURCES},
            "phases":[{"id":n,"start":a,"end":b,**dict(phase_damage[n])} for n,a,b in phases],
            "cast_without_release":len(no_release)+len(pending),"won":won,"threats":outcomes}


def review(runs, *, actor, threats=None, tick_hz=60):
    """Compare controlled observations only; absence of counter evidence is not impossibility."""
    actor=_id(actor)
    hz=_int(tick_hz,1,1000)
    threats=_threats([] if threats is None else threats)
    cohorts=defaultdict(dict)
    outputs=[]
    for row in _rows(runs,128):
        if (not isinstance(row,dict) or not {"strategy","difficulty","seed","scenario","report"}<=row.keys() or
                row.keys()-{"strategy","difficulty","seed","scenario","report","source_sha256","phases"}):
            raise ValueError("invalid encounter observation")
        strategy,difficulty=_id(row["strategy"]),_id(row["difficulty"])
        seed=_int(row["seed"],0,2**32-1)
        if row["scenario"].get("seed")!=seed:
            raise ValueError("arena cohort seed differs from scenario")
        result=_observe(row,actor,hz,threats)
        cohort=(difficulty,seed,result["controlled_scenario_sha256"])
        if strategy in cohorts[cohort]:
            raise ValueError("duplicate strategy within controlled cohort")
        cohorts[cohort][strategy]=result
        outputs.append({"strategy":strategy,"difficulty":difficulty,"seed":seed,**result})
    if not outputs:
        raise ValueError("encounter review requires observations")
    strategies=sorted({r["strategy"] for r in outputs})
    compare=[]
    objective=lambda r:(int(r["won"]),r["final_actor"]["life"],r["final_actor"]["shield"],
                        r["damage_out"]["life"],-r["damage_in"]["life"],
                        *(-r["resource_spent"][k] for k in _RESOURCES))
    for a in strategies:
        for b in strategies:
            if a==b:
                continue
            pairs=[(key,v[a],v[b]) for key,v in sorted(cohorts.items()) if a in v and b in v]
            if not pairs:
                continue
            axes=[(x,y) for _,ra,rb in pairs for x,y in zip(objective(ra),objective(rb))]
            if all(x>=y for x,y in axes) and any(x>y for x,y in axes):
                compare.append({"dominant":a,"dominated":b,"matched_cohorts":len(pairs),
                                "difficulty_levels":sorted({k[0] for k,_,_ in pairs})})
    return {"schema":"mossrail.studio-encounter-review/v1","actor":actor,"tick_hz":hz,
            "runs":outputs,"dominance":compare,
            "ok":not any(t["lead_requirement_met"] is False for r in outputs for t in r["threats"]),
            "control_scope":"per pair: same difficulty, seed, phase bounds and exact scenario minus reviewed actor commands",
            "limit":"finite authored profiles only; absence of observed counterplay does not prove unavoidable damage"}
