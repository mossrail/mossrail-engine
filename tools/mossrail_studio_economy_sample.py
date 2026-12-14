"""Bounded matched-seed sampling for a caller-owned deterministic simulator."""

from collections import Counter
from itertools import combinations
import re

_ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")
_STATUSES=("completed","unreached","censored")
_FIELDS={"status","tick","wallet_start","wallet_end","sources","sinks"}


def _integer(x,lo,hi):
    if type(x) is not int or not lo<=x<=hi:
        raise ValueError("invalid economy sample integer")
    return x


def _stats(values):
    v=sorted(values)
    n=len(v)
    if not n:
        return None
    return {"n":n,"min":v[0],"p10":v[(10*n+99)//100-1],"p50":v[(50*n+99)//100-1],
            "p90":v[(90*n+99)//100-1],"max":v[-1]}


def _receipt(result):
    if (not isinstance(result,dict) or not _FIELDS<=result.keys() or
            result.keys()-_FIELDS-{"xp"} or result["status"] not in _STATUSES):
        raise ValueError("invalid simulation outcome")
    r={k:_integer(result[k],0,10**12) for k in sorted(result.keys()-{"status"})}
    r["status"]=result["status"]
    if r["wallet_start"]+r["sources"]-r["sinks"]!=r["wallet_end"]:
        raise ValueError("simulation wallet does not reconcile with sources and sinks")
    return r


def _sum_by(values,key):
    return sum(r[key] for r in values)


def _strategy(rows):
    counts=Counter(r["status"] for r in rows)
    completed=[r for r in rows if r["status"]=="completed"]
    uncensored=[r for r in rows if r["status"]!="censored"]
    zeros=sum(r["wallet_end"]==0 for r in uncensored)
    flows={k:_sum_by(uncensored,k) for k in ("wallet_start","wallet_end","sources","sinks")}
    return {"sample_count":len(rows),"statuses":{k:counts[k] for k in _STATUSES},
            "completion_lower_ppm":counts["completed"]*1_000_000//len(rows),
            "completion_upper_ppm":((counts["completed"]+counts["censored"])*1_000_000+len(rows)-1)//len(rows),
            "completion_observed_ppm":None if not uncensored else len(completed)*1_000_000//len(uncensored),
            "completed_tick":_stats(r["tick"] for r in completed),
            "unreached_tick":_stats(r["tick"] for r in rows if r["status"]=="unreached"),
            "censored_tick":_stats(r["tick"] for r in rows if r["status"]=="censored"),
            "wallet_end_uncensored":_stats(r["wallet_end"] for r in uncensored),
            "xp_uncensored":_stats(r["xp"] for r in uncensored if "xp" in r),
            "wallet_zero_uncensored":zeros,
            "net_flow_uncensored":_stats(r["sources"]-r["sinks"] for r in uncensored),
            "aggregate_flows_uncensored":{**flows,"net":flows["sources"]-flows["sinks"],
                "source_to_sink_ppm":None if not flows["sinks"] else flows["sources"]*1_000_000//flows["sinks"]}}


def sample(sim, *, seeds, strategies):
    """Call sim(seed,strategy) once per pair; seed input order is preserved.

    Censored means stopping before a terminal outcome; unreached is a known
    terminal noncompletion under the modeled run. Wallet flows are nominal,
    not an estimate of price inflation. Failed receipts raise, never pad.
    """
    if not callable(sim):
        raise ValueError("simulation callback is required")
    if not isinstance(seeds,(list,tuple)) or not 1<=len(seeds)<=4096:
        raise ValueError("matched sampling requires 1..4096 seeds")
    seeds=tuple(_integer(s,0,2**32-1) for s in seeds)
    if len(set(seeds))!=len(seeds):
        raise ValueError("matched sampling requires distinct seeds")
    if (not isinstance(strategies,(list,tuple)) or not 1<=len(strategies)<=16 or
            any(not isinstance(s,str) or not _ID.fullmatch(s) for s in strategies) or
            len(set(strategies))!=len(strategies) or len(seeds)*len(strategies)>8192):
        raise ValueError("invalid or oversized strategy set")
    data={name:[] for name in strategies}
    for seed in seeds:
        for name in strategies:
            data[name].append(_receipt(sim(seed,name)))
    pairwise=[]
    for a,b in combinations(strategies,2):
        rows=list(zip(data[a],data[b]))
        known=[(l,r) for l,r in rows if l["status"]!="censored" and r["status"]!="censored"]
        both=[(l,r) for l,r in known if l["status"]==r["status"]=="completed"]
        wallet=[(l,r) for l,r in known if l["wallet_start"]==r["wallet_start"]]
        a_only=sum(l["status"]=="completed" and r["status"]=="unreached" for l,r in known)
        b_only=sum(r["status"]=="completed" and l["status"]=="unreached" for l,r in known)
        pairwise.append({"a":a,"b":b,"uncensored_pairs":len(known),
                         "pairs_with_censoring":len(rows)-len(known),
                         "both_completed":len(both),"a_only_completed":a_only,"b_only_completed":b_only,
                         "both_unreached":len(known)-len(both)-a_only-b_only,
                         "tick_delta_b_minus_a_both_completed":_stats(r["tick"]-l["tick"] for l,r in both),
                         "wallet_start_mismatches_uncensored":len(known)-len(wallet),
                         "wallet_delta_b_minus_a_matched_start":_stats(
                             r["wallet_end"]-l["wallet_end"] for l,r in wallet),
                         "net_flow_delta_b_minus_a_matched_start":_stats(
                             (r["sources"]-r["sinks"])-(l["sources"]-l["sinks"]) for l,r in wallet)})
    return {"schema":"mossrail.studio-economy-sample/v1","seed_count":len(seeds),
            "simulations":len(seeds)*len(strategies),"seeds":list(seeds),
            "strategies":{k:_strategy(v) for k,v in data.items()},"pairwise":pairwise,
            "scope":"descriptive matched outcomes; modeled wallet supply, no price-inflation or global optimum claim"}
