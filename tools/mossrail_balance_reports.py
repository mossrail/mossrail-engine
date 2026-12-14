"""Observed summaries, Pareto front and comparison exports."""
from collections import Counter
import csv
from fractions import Fraction
import io
import json
from mossrail_access_policy import identifier
from mossrail_document import Fault

MAX_RUNS = 4096
SUMMARY = ('wins','battles','wallet','crafted','spent','final_rank')
STATS = ('turns','ticks','goal_round','wallet','crafted','spent','final_rank')
FIELDS = set(SUMMARY) | {'turns','ticks','goal_round','loot'}
COLUMNS = (
    'observations','wins','battles','win_ppm','reached','reached_ppm','goal_round_unreached_count',
    'goal_round_p50','goal_round_p95','turns_p50','turns_p95','ticks_p50','ticks_p95',
    'wallet_p50','wallet_p95','wallet_sum','crafted_p50','crafted_p95','crafted_sum',
    'spent_p50','spent_p95','spent_sum','final_rank_p50','final_rank_p95')

def need(ok, message):
    if not ok:
        raise Fault('MR_BALANCE_REPORT', message)

def natural(value):
    return type(value) is int and 0 <= value <= 2**53-1

def ratio(n, d):
    return n * 1_000_000 // d if d else None

def distribution(values):
    order = sorted(values)
    n = len(order)
    return {'count':n, 'p50':order[(n*50+99)//100-1] if n else None,
            'p95':order[(n*95+99)//100-1] if n else None}

def summarize(observations):
    values = {key: [] for key in STATS}
    wins = battles = unreached = n = 0
    loot = Counter()
    for row in observations:
        n += 1
        need(n <= MAX_RUNS and type(row) is dict and row.keys() == FIELDS and
             all(natural(row[k]) for k in SUMMARY) and row['wins'] <= row['battles'],
             'Invalid observed simulation totals.')
        wins += row['wins']
        battles += row['battles']
        for k in ('turns','ticks'):
            series = row[k]
            need(type(series) is list and len(series) == row['battles'] <= 64 and all(natural(v) for v in series),
                 'Invalid duration observations.')
            values[k].extend(series)
        observed = row['goal_round']
        if observed is None:
            unreached += 1
        else:
            need(natural(observed) and observed <= row['battles'], 'Invalid achieved round.')
            values['goal_round'].append(observed)
        for k in SUMMARY[2:]:
            values[k].append(row[k])
        counts = row['loot']
        need(type(counts) is dict and len(counts) <= 32 and all(identifier(k) and natural(v) for k,v in counts.items()),
             'Invalid observed loot histogram.')
        loot.update(counts)
        need(len(loot) <= 32, 'Too many loot IDs.')
    reached = n-unreached
    out = {'observations':n,'wins':wins,'battles':battles,'win_ppm':ratio(wins,battles),
           'reached':reached,'reached_ppm':ratio(reached,n),'loot':dict(sorted(loot.items()))}
    out.update({k:distribution(v) for k,v in values.items()})
    out['goal_round']['unreached_count'] = unreached
    for k in SUMMARY[2:]:
        out[k]['sum'] = sum(values[k])
    return out

def checked_strategies(value):
    need(type(value) is dict and len(value) <= 8 and all(identifier(k) and type(v) is dict
         for k,v in value.items()), 'Expected bounded summaries keyed by strategy.')
    return sorted(value)

def pareto(strategies):
    metrics = {}
    names = checked_strategies(strategies)
    for name in names:
        s = strategies[name]
        if s['battles'] and s['observations'] and s['wallet']['p50'] is not None:
            metrics[name] = (Fraction(s['wins'],s['battles']), Fraction(s['reached'],s['observations']),s['wallet']['p50'])
    def dominates(a,b):
        return all(x>=y for x,y in zip(a,b)) and any(x>y for x,y in zip(a,b))
    dominated = {name:[other for other in metrics if dominates(metrics[other],m)] for name,m in metrics.items()}
    return {'criteria':['win_rate','goal_reach_rate','wallet_p50'],
            'front':[name for name,by in dominated.items() if not by], 'dominated_by':dominated,
            'insufficient_observations':[name for name in names if name not in metrics]}

def scalar(summary, key):
    for prefix in STATS:
        if key.startswith(prefix+'_'):
            return summary[prefix][key[len(prefix)+1:]]
    return summary[key]

def flat(s):
    return {k:scalar(s,k) for k in COLUMNS}

def compare(base, candidate):
    left, right = base['strategies'], candidate['strategies']
    names = checked_strategies(left)
    need(names == checked_strategies(right), 'Compare reports with the same strategy IDs.')
    rows = {}
    for name in names:
        a,b = flat(left[name]),flat(right[name])
        row = {k:b[k]-a[k] if a[k] is not None and b[k] is not None else None for k in COLUMNS}
        a,b=left[name]['loot'],right[name]['loot']
        row['loot']={k:b.get(k,0)-a.get(k,0) for k in sorted(a.keys()|b.keys())}
        rows[name]=row
    return {'strategies':rows}

def export_csv(report):
    result=io.StringIO(newline='')
    w=csv.writer(result,lineterminator='\r\n')
    w.writerow(('strategy','experiment',*COLUMNS,'loot'))
    groups=[('baseline',report['strategies'])]
    if report.get('candidate') is not None:
        groups.extend([('candidate',report['candidate']['strategies']),('delta',report['comparison']['strategies'])])
    for label, group in groups:
        for name in checked_strategies(group):
            safe="'"+name if name.startswith(('=','+','-','@','\t','\r','\n')) else name
            metrics=group[name]
            data=metrics if label=='delta' else flat(metrics)
            w.writerow([safe,label,*(data[k] for k in COLUMNS),
                        json.dumps(metrics['loot'],sort_keys=True,separators=(',',':'))])
    return result.getvalue()
