"""Compare canonical gameplay snapshots from two independent implementations."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

LIMIT_BYTES = 64 * 1024 * 1024
LIMIT_ROWS = 100_000

def unique(items):
    result = {}
    for name, value in items:
        if name in result:
            raise ValueError(f"duplicate key: {name}")
        result[name] = value
    return result

def parse(text):
    def invalid(value):
        raise ValueError(f"not valid JSON: {value}")
    return json.loads(text, object_pairs_hook=unique, parse_constant=invalid)

def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",",":"), allow_nan=False)

def within(path, size):
    with path.open("rb") as stream:
        data = stream.read(size+1)
    if len(data) > size:
        raise ValueError(f"byte limit exceeded in {path.name}")
    return data

def point(row, expr):
    if not isinstance(expr, str) or (expr and not expr.startswith("/")) or re.search(r"~(?![01])", expr):
        raise ValueError(f"invalid JSON pointer {expr!r}")
    for name in expr.split("/")[1:]:
        name=name.replace("~1","/").replace("~0","~")
        if isinstance(row, list):
            if not re.fullmatch(r"0|[1-9][0-9]*", name):
                raise ValueError(f"invalid array index in pointer {expr}")
            row=row[int(name)]
        elif isinstance(row,dict):
            row=row[name]
        else:
            raise ValueError(f"cannot descend to {expr}")
    return row

def read_rows(path, seq, mapping):
    raw=within(path,LIMIT_BYTES)
    rows=[]
    prev=-1
    for line_id,line in enumerate(raw.decode("utf-8").splitlines(),1):
        if line_id>LIMIT_ROWS:
            raise ValueError("trace row limit exceeded")
        try:
            row=parse(line)
            tick=point(row,seq)
            if type(tick) is not int or not 0<=tick<=9007199254740991 or tick<=prev:
                raise ValueError("expected unique increasing safe integer tick")
            rows.append((tick,{k:point(row,v) for k,v in mapping.items()}))
            prev=tick
        except (ValueError,KeyError,IndexError) as exc:
            raise ValueError(f"{path.name}:{line_id}: {exc}") from None
    if not rows:
        raise ValueError(f"empty trace {path.name}")
    return rows,hashlib.sha256(raw).hexdigest()

def gate(plan_path):
    raw_plan=within(plan_path,256*1024)
    plan=parse(raw_plan)
    if not isinstance(plan,dict) or type(plan.get("version")) is not int or plan["version"]!=1 or set(plan)!={"version","cases"}:
        raise ValueError("expected migration plan version 1")
    cases=plan["cases"]
    if not isinstance(cases,list) or not 1<=len(cases)<=64:
        raise ValueError("expected 1 to 64 cases")
    report={"version":1,"plan_sha256":hashlib.sha256(raw_plan).hexdigest(),"cases":[]}
    seen=set()
    for case in cases:
        if set(case)!={"id","baseline","candidate","fields","coverage"}:
            raise ValueError("invalid case fields")
        case_id=case["id"]
        if not isinstance(case_id,str) or not re.fullmatch(r"[a-z0-9_-]{1,64}",case_id) or case_id in seen:
            raise ValueError("invalid or repeated case id")
        seen.add(case_id)
        fields=case["fields"]
        if not isinstance(fields,dict) or not 1<=len(fields)<=32:
            raise ValueError("expected 1 to 32 projected fields")
        maps=[{},{}]
        for name,sides in fields.items():
            if not isinstance(sides,list) or len(sides)!=2:
                raise ValueError("each projection needs baseline and candidate pointers")
            for i in (0,1):
                maps[i][name]=sides[i]
        traces=[]
        for i,side in enumerate(("baseline","candidate")):
            spec=case[side]
            if set(spec)!={"path","tick"}:raise ValueError("each trace needs path and tick pointer")
            traces.append(read_rows(plan_path.parent/spec["path"],spec["tick"],maps[i]))
        a,b=(entry[0] for entry in traces)
        first=None
        matched=0
        for left,right in zip(a,b):
            if left[0]!=right[0]:
                first={"reason":"tick","baseline":left[0],"candidate":right[0]}
                break
            diffs=[name for name in fields if canonical(left[1][name])!=canonical(right[1][name])]
            if diffs:
                name=diffs[0]
                first={"reason":"value","tick":left[0],"field":name,"baseline":left[1][name],"candidate":right[1][name]}
                break
            matched+=1
        if first is None and len(a)!=len(b):
            first={"reason":"length","baseline":len(a),"candidate":len(b),"first_unpaired_tick":(a if len(a)>len(b) else b)[matched][0]}
        coverage=case["coverage"]
        if not isinstance(coverage,list) or not 1<=len(coverage)<=64:
            raise ValueError("each case needs 1 to 64 coverage conditions")
        stats=[]
        histogram={k:Counter(canonical(row[k]) for _,row in a) for k in {r["field"] for r in coverage}}
        for rule in coverage:
            if set(rule)!={"field","equals","min"} or rule["field"] not in fields or type(rule["min"]) is not int or rule["min"]<1:
                raise ValueError("invalid coverage condition")
            n=histogram[rule["field"]][canonical(rule["equals"])]
            stats.append({**rule,"count":n,"ok":n>=rule["min"]})
        report["cases"].append({"id":case_id,"ok":first is None and all(rule["ok"] for rule in stats),
            "first_difference":first,"matched_prefix_ticks":matched,"rows":[len(a),len(b)],
            "baseline_sha256":traces[0][1],"candidate_sha256":traces[1][1],"coverage":stats})
    report["ok"]=all(c["ok"] for c in report["cases"])
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan",type=Path)
    args=p.parse_args()
    try:
        result=gate(args.plan)
    except (OSError,TypeError,ValueError,IndexError,KeyError,AttributeError) as exc:
        print(json.dumps({"ok":False,"invalid_plan_or_input":str(exc)},ensure_ascii=False))
        return 2
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if result["ok"] else 1

if __name__=="__main__":
    sys.exit(main())
