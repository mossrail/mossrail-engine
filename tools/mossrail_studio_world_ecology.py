"""Deterministic authored biome placement, weather, wear and NPC schedule evidence."""

import hashlib
import re

_ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")


def _id(x):
    if not isinstance(x,str) or not _ID.fullmatch(x):
        raise ValueError("invalid ecology identifier")
    return x


def _int(x,lo=0,hi=1000):
    if type(x) is not int or not lo<=x<=hi:
        raise ValueError("invalid ecology integer")
    return x


def _rows(x,lo,hi):
    if not isinstance(x,list) or not lo<=len(x)<=hi:
        raise ValueError("invalid ecology array")
    return x


def _record(row,keys,optional=()):
    if not isinstance(row,dict) or not keys<=row.keys() or row.keys()-keys-set(optional):
        raise ValueError("invalid ecology object")
    return row


def _interval(x):
    a,b=_rows(x,2,2)
    return [_int(a),_int(b,a)]


def _draw(rows,seed,*keys):
    # Stable independent PRNG streams; rejection removes modulo bias.
    total=sum(r["weight"] for r in rows)
    limit=2**64-(2**64%total)
    for attempt in range(16):
        key="|".join((str(seed),*(str(v) for v in keys),str(attempt)))
        word=int.from_bytes(hashlib.sha256(key.encode("ascii")).digest()[:8],"big")
        if word<limit:
            roll=word%total
            break
    else:
        raise ValueError("ecology sampling retry budget exceeded")
    running=0
    for r in rows:
        if running<=roll<running+r["weight"]:
            return r,{"roll":roll,"total_weight":total,"selection_span":[running,running+r["weight"]],
                      "eligible":[{"id":v["id"],"weight":v["weight"]} for v in rows]}
        running+=r["weight"]
    raise RuntimeError("invalid ecology draw")


def _unique(rows):
    if len({r["id"] for r in rows})!=len(rows):
        raise ValueError("duplicate ecology identifier")
    return sorted(rows,key=lambda r:r["id"])


def generate(cells,rules,*,seed,ticks):
    """Return evidence from supplied climate coordinates, not native spawning.

    Weather holds for a biome's declared weather_period (default 60 ticks).
    Wear is an authored style index 0..1000, not cumulative material damage.
    NPC periods repeat; intervals are half-open and must cover a full period.
    """
    seed=_int(seed,0,2**32-1)
    ticks=[_int(t,0,10**9) for t in _rows(ticks,1,256)]
    if ticks!=sorted(set(ticks)):
        raise ValueError("tick sampling must be strictly ordered")
    _record(rules,{"biomes","npcs"})
    biomes=rules["biomes"]
    if not isinstance(biomes,dict) or not 1<=len(biomes)<=32:
        raise ValueError("invalid biome table")
    validated={}
    for name,row in biomes.items():
        name=_id(name)
        _record(row,{"props","weather","wear"},("weather_period",))
        props=[]
        for prop in _rows(row["props"],1,48):
            _record(prop,{"id","weight","elevation","moisture"})
            props.append({"id":_id(prop["id"]),"weight":_int(prop["weight"],1,1_000_000),
                          "elevation":_interval(prop["elevation"]),"moisture":_interval(prop["moisture"])})
        weather=[]
        for preset in _rows(row["weather"],1,16):
            _record(preset,{"id","weight","rain","fog"})
            weather.append({"id":_id(preset["id"]),"weight":_int(preset["weight"],1,1_000_000),
                            "rain":_int(preset["rain"]),"fog":_int(preset["fog"])})
        wear=_record(row["wear"],{"base","rain","moisture"})
        validated[name]={"props":_unique(props),"weather":_unique(weather),
                         "wear":{k:_int(v,0,1000) for k,v in wear.items()},
                         "weather_period":_int(row.get("weather_period",60),1,10000)}
    inventory={}
    for row in _rows(cells,1,4096):
        _record(row,{"id","biome","elevation","moisture"})
        name,biome=_id(row["id"]),_id(row["biome"])
        if name in inventory or biome not in validated:
            raise ValueError("duplicate cell or unknown biome")
        inventory[name]={"id":name,"biome":biome,"elevation":_int(row["elevation"]),
                         "moisture":_int(row["moisture"])}
    if len(cells)*len(ticks)>131072:
        raise ValueError("weather/wear sample budget exceeded")

    weather_cache={}
    climates={}
    for name in sorted({r["biome"] for r in inventory.values()}):
        rule=validated[name]
        climates[name]=[]
        for tick in ticks:
            epoch=tick//rule["weather_period"]
            key=(name,epoch)
            if key not in weather_cache:
                weather_cache[key]=_draw(rule["weather"],seed,"weather",name,epoch)
            preset,receipt=weather_cache[key]
            climates[name].append({"tick":tick,"epoch":epoch,"weather":preset["id"],
                                   "rain":preset["rain"],"fog":preset["fog"],"reason":receipt})

    placements=[]
    gaps=[]
    for name,col in sorted(inventory.items()):
        biome,elev,moisture=col["biome"],col["elevation"],col["moisture"]
        rule=validated[biome]
        eligible=[r for r in rule["props"] if r["elevation"][0]<=elev<=r["elevation"][1] and
                  r["moisture"][0]<=moisture<=r["moisture"][1]]
        if eligible:
            prop,receipt=_draw(eligible,seed,"placement",name,biome)
            reason={"cell_elevation":elev,"cell_moisture":moisture,
                    "matched_elevation":prop["elevation"],"matched_moisture":prop["moisture"],**receipt}
        else:
            prop=None
            reason={"cell_elevation":elev,"cell_moisture":moisture,"eligible":[],
                    "code":"MR_ECOLOGY_NO_ELIGIBLE_PROP"}
            gaps.append(name)
        wear=rule["wear"]
        adapted=[]
        moisture_term=moisture*wear["moisture"]//1000
        for climate in climates[biome]:
            rain_term=climate["rain"]*wear["rain"]//1000
            raw=wear["base"]+rain_term+moisture_term
            adapted.append({"tick":climate["tick"],"style_wear":min(1000,raw),"raw":raw,
                            "base":wear["base"],"rain_term":rain_term,"moisture_term":moisture_term,
                            "weather":climate["weather"]})
        placements.append({"cell":name,"biome":biome,"prop":None if prop is None else prop["id"],
                           "reason":reason,"wear":adapted})

    npc_reports=[]
    names=set()
    for npc in _rows(rules["npcs"],0,64):
        _record(npc,{"id","period","schedule"})
        name=_id(npc["id"])
        if name in names:
            raise ValueError("duplicate ecology NPC")
        names.add(name)
        period=_int(npc["period"],1,100000)
        schedule=[]
        last=0
        for row in _rows(npc["schedule"],1,64):
            _record(row,{"start","end","cell","activity"})
            start=_int(row["start"],last,last)
            end=_int(row["end"],start+1,period)
            cell,activity=_id(row["cell"]),_id(row["activity"])
            if cell not in inventory:
                raise ValueError("NPC schedule cell is missing")
            schedule.append({"start":start,"end":end,"cell":cell,"activity":activity,
                             "biome":inventory[cell]["biome"]})
            last=end
        if last!=period:
            raise ValueError("NPC schedule must cover full period without gaps")
        per_tick=[]
        for tick in ticks:
            phase=tick%period
            k=next(i for i,r in enumerate(schedule) if r["start"]<=phase<r["end"])
            row=schedule[k]
            per_tick.append({"tick":tick,"phase":phase,"schedule_index":k,
                             "cell":row["cell"],"activity":row["activity"],"biome":row["biome"]})
        first,last=ticks[0],ticks[-1]
        total_transitions=0
        next_by_index=[]
        for i,item in enumerate(schedule):
            prev=schedule[i-1]
            if (prev["cell"],prev["activity"])==(item["cell"],item["activity"]):
                continue
            start=item["start"]
            lower=(first-start)//period+1
            upper=(last-start)//period
            if upper>=lower:
                total_transitions+=upper-lower+1
                next_by_index.extend((cycle*period+start,i)
                                     for cycle in range(lower,min(upper+1,lower+64)))
        witnesses=[]
        for tick,i in sorted(next_by_index)[:64]:
            old,new=schedule[i-1],schedule[i]
            witnesses.append({"tick":tick,"from_cell":old["cell"],"to_cell":new["cell"],
                              "from_activity":old["activity"],"to_activity":new["activity"]})
        npc_reports.append({"id":name,"period":period,"schedule":schedule,"observations":per_tick,
                            "transition_count":total_transitions,"transition_witnesses":witnesses})
    return {"schema":"mossrail.studio-world-ecology/v1","ok":not gaps,"seed":seed,"ticks":ticks,
            "placements":placements,"unmatched_cells":gaps,"climates":climates,
            "npcs":sorted(npc_reports,key=lambda r:r["id"]),
            "scope":"declarative placement/weather/wear/schedule, not native simulation or physical climate"}
