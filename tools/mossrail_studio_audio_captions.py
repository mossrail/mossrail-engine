"""Localized time-coded captions from sample-aligned observed audio events."""

from html import escape
import re
import unicodedata

_ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}")
_LANG=re.compile(r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8}){0,3}")
_FIELDS={"id","key","start_sample","end_sample","kind","priority"}
_DIRECTIONS={"pt":{"left":"esquerda","right":"direita","center":"centro"},
             "en":{"left":"left","right":"right","center":"center"}}
_SYMBOLS={"left":"←","right":"→","center":"·"}
_SCHEMA="mossrail.studio-audio-captions/v1"


def _id(v):
    if not isinstance(v,str) or not _ID.fullmatch(v):
        raise ValueError("invalid caption identifier")
    return v


def _locale(value):
    if not isinstance(value,str) or not _LANG.fullmatch(value):
        raise ValueError("invalid caption locale")
    return value


def _int(v,a,b):
    if type(v) is not int or not a<=v<=b:
        raise ValueError("invalid sample-aligned caption integer")
    return v


def _text(value):
    if not isinstance(value,str) or not value.strip() or len(value)>480:
        raise ValueError("invalid caption text")
    if any(unicodedata.category(c) in ("Cc","Cs") and c not in "\r\n\t" for c in value):
        raise ValueError("caption text contains control characters")
    # WebVTT empty lines terminate a cue; preserve authored visible line breaks.
    lines=[" ".join(line.split()) for line in value.splitlines()]
    normalized="\n".join(line for line in lines if line)
    if not normalized:
        raise ValueError("empty caption text")
    return normalized


def _free(start,end,occupied):
    pos=start
    for a,b in sorted(occupied):
        if b<=pos:
            continue
        if a>=end:
            break
        if a>pos:
            yield pos,a
        pos=max(pos,b)
        if pos>=end:
            return
    if pos<end:
        yield pos,end


def compile_captions(events,locales,*,locale,rate,fallback=None,lanes=2):
    """Schedule dialogue first, then reserve its lane against ambient overlays.

    Non-dialogue cues may be shortened to their largest available contiguous
    interval; suppressed events are counted. Dialogue always keeps its exact
    sample interval, allocating up to 12 lanes if required, then failing loudly.
    """
    rate=_int(rate,8000,192000)
    lanes=_int(lanes,1,8)
    locale=_locale(locale)
    fallback=None if fallback is None else _locale(fallback)
    if not isinstance(locales,dict) or not 1<=len(locales)<=16:
        raise ValueError("caption catalog needs locales")
    catalogs={}
    for lang,values in locales.items():
        if not isinstance(values,dict) or len(values)>256:
            raise ValueError("invalid locale caption catalog")
        catalogs[_locale(lang)]={_id(key):_text(text) for key,text in values.items()}
    if locale not in catalogs or fallback is not None and fallback not in catalogs:
        raise ValueError("caption locale or fallback not found")
    if not isinstance(events,list) or not 1<=len(events)<=512:
        raise ValueError("caption track requires 1..512 observed events")
    seen=set()
    rows=[]
    for row in events:
        if (not isinstance(row,dict) or not _FIELDS<=row.keys() or
                row.keys()-_FIELDS-{"direction"}):
            raise ValueError("invalid caption event")
        ident,key=_id(row["id"]),_id(row["key"])
        if ident in seen or row["kind"] not in ("dialogue","sfx","ambience"):
            raise ValueError("duplicate event or unknown caption kind")
        seen.add(ident)
        start=_int(row["start_sample"],0,rate*3600)
        end=_int(row["end_sample"],start+1,rate*3600)
        priority=_int(row["priority"],0,100)
        direction=row.get("direction")
        if direction is not None and (not isinstance(direction,str) or direction not in _SYMBOLS):
            raise ValueError("unknown caption source direction")
        lang=locale if key in catalogs[locale] else fallback
        if lang is None or key not in catalogs[lang]:
            raise ValueError(f"missing caption translation: {key}")
        text=catalogs[lang][key]
        if direction is not None:
            localized=_DIRECTIONS.get(locale.split("-")[0].lower(),_SYMBOLS)[direction]
            text=f"({localized}) {text}"
        rows.append({"id":ident,"key":key,"start_sample":start,"end_sample":end,
                     "kind":row["kind"],"priority":priority,"direction":direction,
                     "text_locale":lang,"text":text})

    occupied=[[] for _ in range(lanes)]
    cues=[]
    suppressed=[]
    ordered=sorted(rows,key=lambda r:(r["start_sample"],-r["priority"],r["end_sample"],r["id"]))
    for row in ordered:
        if row["kind"]!="dialogue":
            continue
        a,b=row["start_sample"],row["end_sample"]
        lane=next((i for i,intervals in enumerate(occupied)
                   if not intervals or intervals[-1][1]<=a),None)
        if lane is None:
            if len(occupied)>=12:
                raise ValueError("too many overlapping critical dialogues; no dialogue suppressed")
            lane=len(occupied)
            occupied.append([])
        occupied[lane].append((a,b))
        cues.append({**row,"lane":lane,"truncated":False})
    primary_reserved=bool(cues and lanes>1)
    for row in sorted((r for r in rows if r["kind"]!="dialogue"),
                      key=lambda r:(-r["priority"],r["start_sample"],r["id"])):
        a,b=row["start_sample"],row["end_sample"]
        options=[(u,v,lane) for lane in range(1 if primary_reserved else 0,lanes)
                 for u,v in _free(a,b,occupied[lane])]
        if not options:
            suppressed.append({"id":row["id"],"kind":row["kind"],"reason":"occupied-by-priority-cues"})
            continue
        u,v,lane=min(options,key=lambda item:(item[0]-item[1],item[0],item[2]))
        occupied[lane].append((u,v))
        cues.append({**row,"lane":lane,"start_sample":u,"end_sample":v,
                     "original_start_sample":a,"original_end_sample":b,"truncated":(u,v)!=(a,b)})

    cues.sort(key=lambda r:(r["start_sample"],r["lane"],r["end_sample"],r["id"]))
    return {"schema":_SCHEMA,"sample_rate":rate,"locale":locale,"fallback":fallback,
            "requested_lanes":lanes,"used_lanes":max((r["lane"]+1 for r in cues),default=0),
            "cue_count":len(cues),"cues":cues,"suppressed":suppressed,
            "fallback_count":sum(r["text_locale"]!=locale for r in cues),
            "timing":"sample intervals exact, half-open; WebVTT runtime uses integer milliseconds"}


def _stamp(ms):
    h,ms=divmod(ms,3600000)
    m,ms=divmod(ms,60000)
    s,ms=divmod(ms,1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def to_webvtt(report):
    """Serialize exact cue order with enclosing millisecond bounds.

    If neighboring same-lane cues hit one fractional millisecond, their shared
    serialized boundary is rounded consistently. Fail closed if representation
    would require a zero-length cue; the sample-accurate report remains intact.
    """
    if not isinstance(report,dict) or report.get("schema")!=_SCHEMA:
        raise ValueError("invalid caption report")
    rate=_int(report["sample_rate"],8000,192000)
    rows=report.get("cues")
    if not isinstance(rows,list) or len(rows)>512:
        raise ValueError("invalid caption receipt cues")
    converted=[]
    for r in rows:
        lane=_int(r["lane"],0,11)
        a=_int(r["start_sample"],0,rate*3600)
        b=_int(r["end_sample"],a+1,rate*3600)
        converted.append({"start":a*1000//rate,"end":(b*1000+rate-1)//rate,
                          "a":a,"b":b,"lane":lane,"id":_id(r["id"]),"text":_text(r["text"])})
    converted.sort(key=lambda r:(r["a"],r["lane"],r["b"],r["id"]))
    prior={}
    seen=set()
    for r in converted:
        if r["id"] in seen:
            raise ValueError("duplicate caption receipt ID")
        seen.add(r["id"])
        old=prior.get(r["lane"])
        if old is not None:
            if old["b"]>r["a"]:
                raise ValueError("sample intervals overlap in the same lane")
            if old["end"]>r["start"]:
                old["end"]=r["start"]
        prior[r["lane"]]=r
    lines=["WEBVTT",""]
    for r in converted:
        if r["end"]<=r["start"]:
            raise ValueError("cue duration cannot be expressed in WebVTT milliseconds")
        lines.extend((r["id"],f"{_stamp(r['start'])} --> {_stamp(r['end'])} line:{95-r['lane']*7}%",
                      escape(r["text"],quote=False),""))
    return "\n".join(lines)+"\n"
