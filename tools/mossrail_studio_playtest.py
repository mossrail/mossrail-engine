"""Offline rule bots, seeded exploration, and bounded search in the native runtime."""
import argparse
from collections import Counter, deque
from io import BytesIO
from pathlib import Path
from random import Random
from statistics import median
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED
from mossrail_document import Workspace,Fault,decode,encode,sha
from mossrail_studio_art_bible import keys,integer
from mossrail_playtest_cohorts import aggregate

ROOT=Path(__file__).resolve().parents[1]
METHODS=('route','seeded','search','adversarial')
def need(v,msg):
    if not v:raise ValueError(msg)
def native(ws,d,events):
    with tempfile.TemporaryDirectory(prefix='mossrail-playtest-') as work:
        b=Path(work); path=b/'input.json'; output=b/'out'
        inp=encode({'events':events});path.write_bytes(inp)
        proc=subprocess.run([str(ws.engine),'--project',str(ws.path/d['project']),'--input',str(path),
                             '--frames',str(d['frames']),'--headless','1','--out',str(output)],
                            cwd=ws.path,stdin=subprocess.DEVNULL,capture_output=True,check=True,timeout=12)
        raw=(output/'telemetry.json').read_bytes()
        return inp,raw,decode(raw)
def shape(schedule,kind,seed,variant):
    if kind=='route':return schedule
    if kind=='adversarial':return [{'frame':0,'keys':['right']},{'frame':60,'keys':['down','right']},
                                   {'frame':130,'keys':['right']},{'frame':155,'keys':['left','right']}]
    if kind=='seeded':
        rng=Random(seed)
        actions=[[],['right'],['left'],['up'],['down'],['right','up'],['left','down'],['interact']]
        return [{'frame':t,'keys':actions[rng.randrange(len(actions))]} for t in range(0,180,10)]
    a,b=variant
    pivot=schedule[-2]['frame']; end=schedule[-1]['frame']
    return [{**v,'frame':v['frame']+(a if v['frame']==pivot else b if v['frame']==end else 0)} for v in schedule]
def metrics(doc,bin_px):
    frames=doc['frames'];cells=Counter(); events=Counter();states=set();blocked_streak=streak=0;goal=None
    first_interact=None;last=None
    for r in frames:
        pose=next(i for i in r['entities'] if i['id']=='player')
        p=tuple(pose['pivot'])
        state=(p[0]//bin_px,p[1]//bin_px,bool(r.get('dialogue')),bool(r['goal']))
        cells[state[:2]]+=1;states.add(state)
        names=[e['type'] for e in r['events']];events.update(names)
        if 'goal' in names and goal is None:goal=r['frame']
        if 'interact' in names and first_interact is None:first_interact=r['frame']
        streak=streak+1 if r['collisions'] and p==last else 0
        blocked_streak=max(blocked_streak,streak);last=p
    return {'engine_seed':doc['seed'],'fps':doc['fps'],'frames':len(frames),'first_goal_frame':goal,
            'first_interact_frame':first_interact,'observed_states':len(states),'end_pos':list(last),
            'events':dict(sorted(events.items())),'longest_blocked_streak_frames':blocked_streak,
            'heatmap':[[x,y,n] for (x,y),n in sorted(cells.items())]}
def run(ws,d):
    need(keys(d,('project','route_input','frames','bin_px','profiles','human')),
         'Expected project, input, profiles, and optional consented human batch.')
    need(integer(d['frames'],200,300) and integer(d['bin_px'],4,48),'Frames or heatmap bin size is outside budget.')
    proj=ws.read(d['project'],1024*1024)[0];route=ws.read(d['route_input'],128*1024)[0]
    base=decode(route)['events'];need(4<=len(base)<=32,'Route input requires 4..32 events.')
    for i,e in enumerate(base):
        need(keys(e,('frame','keys')) and integer(e['frame'],0,185) and (i==0 or base[i-1]['frame']<e['frame'])
             and type(e['keys']) is list and set(e['keys'])<=set(('left','right','up','down','interact','jump')),
             'Invalid ordered native input.')
    need(base[-3]['frame']+6<base[-2]['frame'] and base[-2]['frame']+6<base[-1]['frame']-6,
         'Route needs room for bounded timing mutations.')
    profiles=d['profiles']
    need(type(profiles) is dict and set(profiles)==set(METHODS),'Give each of the four bot profiles.')
    files={}; rows=[]; counters={m:Counter() for m in METHODS}
    def trial(m,seed,v=None,suffix=None):
        inp,raw,doc=native(ws,d,shape(base,m,seed,v));r=metrics(doc,d['bin_px'])
        slug=suffix or f'{m}-{len(rows):02d}'
        fn=f'sessions/{slug}'
        files[fn+'.input.json']=inp;files[fn+'.telemetry.json']=raw
        row={**r,'id':slug,'profile':m,'driver_seed':seed,'timing_variant':v,'input_sha256':sha(inp),'telemetry_sha256':sha(raw)}
        if suffix is None:
            rows.append(row);counters[m].update({(x,y):n for x,y,n in row['heatmap']})
        return row
    for m in METHODS:
        cfg=profiles[m]
        need(keys(cfg,('seeds','budget')) and type(cfg['seeds']) is list and 1<=len(cfg['seeds'])<=4
             and all(integer(s,0,2**31-1) for s in cfg['seeds']) and len(set(cfg['seeds']))==len(cfg['seeds'])
             and integer(cfg['budget'],1,8),'Invalid profile seeds or budget.')
        if m!='search':
            need(cfg['budget']==len(cfg['seeds']),'Profile budget must equal its explicit seed list.')
            for seed in cfg['seeds']:trial(m,seed)
            continue
        need(len(cfg['seeds'])==1,'Search expects a single tie-breaking seed.')
        seed=cfg['seeds'][0];rng=Random(seed);todo=deque([(0,0)]);seen={(0,0)};seen_states=set();unique=0
        while todo and unique<cfg['budget']:
            v=todo.popleft();r=trial(m,seed,v);unique+=1
            state=(tuple(r['end_pos']),r['first_goal_frame'],r['first_interact_frame'])
            if state in seen_states:continue
            seen_states.add(state)
            choices=[(6,0),(-6,0),(0,6),(0,-6)]
            rng.shuffle(choices)
            for x,y in choices:
                n=(v[0]+x,v[1]+y)
                if -6<=n[0]<=6 and -6<=n[1]<=6 and n not in seen:seen.add(n);todo.append(n)
    failures=[r for r in rows if r['first_goal_frame'] is None and r['profile'] in ('seeded','adversarial')]
    proof=None
    if failures:
        ref=next((f for f in failures if f['profile']=='seeded'),failures[0])
        ep=trial(ref['profile'],ref['driver_seed'],ref['timing_variant'],'failure-replay')
        need(ep['input_sha256']==ref['input_sha256'] and ep['telemetry_sha256']==ref['telemetry_sha256'],
             'Failure did not replay byte-for-byte.')
        proof={'reference':ref['id'],'replay':ep['id'],'driver_seed':ref['driver_seed'],'same_input':True,'same_telemetry':True}
    comps={}
    for m in METHODS:
        rr=[r for r in rows if r['profile']==m];ticks=[r['first_goal_frame'] for r in rr if r['first_goal_frame'] is not None]
        comps[m]={'runs':len(rr),'goals':len(ticks),'no_goal_by_horizon':len(rr)-len(ticks),
                  'median_goal_frame_if_reached':median(ticks) if ticks else None,
                  'heatmap':[[x,y,n] for (x,y),n in sorted(counters[m].items())]}
    h=d['human'];human={'available':False,'reason':'No explicitly consented human sessions supplied.'}
    if h is not None:
        need(keys(h,('explicit_consent','sessions')) and h['explicit_consent'] is True
             and type(h['sessions']) is list and 1<=len(h['sessions'])<=16,'Human inputs require explicit consent.')
        blobs=[ws.read(p,128*1024)[0] for p in h['sessions']]
        need(len({sha(blob) for blob in blobs})==len(blobs),'Refusing identical human session files.')
        ss=[decode(blob) for blob in blobs]
        human={'available':True,'aggregate':aggregate(ss)}
    all_cells=[(x,y) for m in METHODS for x,y,_ in comps[m]['heatmap']]
    min_x=min(x for x,_ in all_cells);min_y=min(y for _,y in all_cells)
    pw=(max(x for x,_ in all_cells)-min_x+1)*8+16
    ph=(max(y for _,y in all_cells)-min_y+1)*8+28
    svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{2*pw}" height="{2*ph}" viewBox="0 0 {2*pw} {2*ph}">',
         f'<rect width="{2*pw}" height="{2*ph}" fill="#121a29"/>']
    for i,m in enumerate(METHODS):
        a=(i%2)*pw;b=(i//2)*ph
        svg.append(f'<text x="{a+8}" y="{b+16}" font-family="monospace" font-size="12" fill="#eaf6fc">{m}</text>')
        for x,y,n in comps[m]['heatmap']:
            value=0.18+0.82*n/(200*comps[m]['runs'])
            svg.append(f'<rect x="{a+8+(x-min_x)*8}" y="{b+22+(y-min_y)*8}" width="7" height="7" fill="#44e2cb" opacity="{value:.3f}"><title>{n} frames ({x},{y})</title></rect>')
    files['occupancy.svg']=(''.join(svg)+'</svg>').encode()
    return {'schema':'mossrail.studio-playtest/v1' ,'project_sha256':sha(proj),'reference_route_sha256':sha(route),
            'world_bin_px':d['bin_px'],'profiles':comps,'sessions':rows,'failure_reproduction':proof,
            'human_observations':human,'interpretation':'Bot results measure difficulty/friction at the observed horizon; not subjective enjoyment.'},files
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',required=True);p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as ws:r,files=run(ws,decode(ws.read(a.job,128*1024)[0]))
        if not a.zip:sys.stdout.buffer.write(encode(r));return
        f=BytesIO()
        with ZipFile(f,'w',ZIP_DEFLATED) as z:
            for k,v in sorted({**files,'review.json':encode(r)}.items()):z.writestr(k,v)
        sys.stdout.buffer.write(f.getvalue())
    except (Fault,ValueError,KeyError,TypeError,OSError,subprocess.SubprocessError) as e:
        p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())
if __name__=='__main__':main()
