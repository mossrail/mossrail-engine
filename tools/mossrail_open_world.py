"""Region partition, cached terrain LOD and revisioned sparse edits."""
from hashlib import sha256

from mossrail_document import encode,decode,fail
from mossrail_region_height import field
from mossrail_region_stream import stream
from mossrail_region_state import Journal
from mossrail_region_mesh import mesh

FIELDS={'schema','seed','region_cells','radius','budget','terrain','camera','edits','weather','day_ticks','season_ticks'}
SETTINGS={'sea_level','amplitude','road','river_z','lake','cave_ppm'}
KINDS={'clear','rain','snow','storm'}

def need(ok,msg,code='MR_OPEN_WORLD'):
    if not ok: fail(code,msg)
def integer(v,a,b):
    return type(v) is int and a<=v<=b
def coords(v,b=8000):
    return type(v) is list and len(v)==2 and all(integer(x,-b,b) for x in v)
def bounded_dict(v,fields):
    return type(v) is dict and v.keys()==fields

def validate(d):
    need(type(d) is dict and FIELDS<=d.keys()<=FIELDS|{'interactions'} and d['schema']=='mossrail.open-world/v1'
         and integer(d['seed'],0,2**32-1) and (type(d['region_cells']) is int and d['region_cells'] in (8,16))
         and integer(d['radius'],0,2) and integer(d['budget'],1,25)
         and type(d['camera']) is list and 1<=len(d['camera'])<=64 and all(map(coords,d['camera']))
         and integer(d['day_ticks'],2,3600) and integer(d['season_ticks'],1,3600),
         'Expected versioned world plan with bounded camera visits.')
    t=d['terrain']
    need(bounded_dict(t,SETTINGS) and integer(t['sea_level'],-1024,1024) and integer(t['amplitude'],1,512)
         and integer(t['river_z'],-8192,8192) and integer(t['cave_ppm'],0,1_000_000)
         and type(t['road']) is list and len(t['road'])<=64 and all(lambda_xy(x) for x in t['road'])
         and bounded_dict(t['lake'],{'x','z','radius'}) and all(integer(t['lake'][k],-8192,8192) for k in ('x','z'))
         and integer(t['lake']['radius'],0,256),'Invalid terrain settings.')
    groups={}
    need(type(d['edits']) is list and len(d['edits'])<=1024,'Expected bounded edit list.')
    for item in d['edits']:
        need(type(item) is dict and {'frame','x','z'}<item.keys()<={'frame','x','z','height','material'}
             and integer(item['frame'],0,len(d['camera'])-1),'Invalid scheduled edit.')
        group=groups.setdefault(item['frame'],[])
        need(len(group)<24,'At most 24 point edits per frame.')
        group.append({k:v for k,v in item.items() if k!='frame'})
    weather=d['weather']
    need(type(weather) is list and 1<=len(weather)<=32 and
         all(bounded_dict(w,{'tick','kind','intensity'}) and integer(w['tick'],0,10_000)
             and type(w['kind']) is str and w['kind'] in KINDS and integer(w['intensity'],0,1000) for w in weather)
         and weather[0]['tick']==0 and all(a['tick']<b['tick'] for a,b in zip(weather,weather[1:])),
         'Weather must start at zero and use increasing ticks.')
    irows=d.get('interactions',[])
    need(type(irows) is list and len(irows)<=len(d['camera']),'Invalid interactions array.')
    interactions={}
    for row in irows:
        need(bounded_dict(row,{'frame','pos','radius','strength'}) and integer(row['frame'],0,len(d['camera'])-1)
             and row['frame'] not in interactions and coords(row['pos']) and integer(row['radius'],1,128)
             and integer(row['strength'],0,1000),'Invalid vegetation interaction.')
        interactions[row['frame']]={k:v for k,v in row.items() if k!='frame'}
    budget=min(d['budget'],(2*d['radius']+1)**2)
    need(budget*len(d['camera'])*(d['region_cells']+1)**2<=100_000,
         'Terrain preview exceeds 100000 visible sample records.','MR_OPEN_WORLD_BUDGET')
    return groups,interactions

def lambda_xy(v):
    return coords(v,8192)

def run(workspace,plan,restore=None,format='json'):
    from mossrail_region_environment import environment,instances,placement
    doc=decode(workspace.read(plan,256*1024)[0]);edits,interactions=validate(doc)
    cells=doc['region_cells'];seed=doc['seed'];t=doc['terrain']
    base=sha256(encode({'seed':seed,'cells':cells,'terrain':{k:({j:t[k][j] for j in sorted(t[k])}
                       if type(t[k]) is dict else t[k]) for k in sorted(t)}})).hexdigest()
    journal=Journal(base,decode(workspace.read(restore,256*1024)[0]) if restore else None)
    def sample(x,z):
        v=field(seed,x,z,t)
        override=journal.get(x,z)
        if 'height' in override:
            delta=override['height']-v['height']
            v['height']=override['height']
            for row in v['layers']:
                row['min_y']+=delta;row['max_y']+=delta
            if v['cave'] is not None:
                v['cave']=[y+delta for y in v['cave']]
            v['water']=t['sea_level'] if v['height']<t['sea_level'] else None
        if 'material' in override:
            v['material']=override['material']
            v['layers'][-1]['material']=v['material']
        return {'x':x,'z':z,**v}
    def before(i):
        rows=edits.get(i,())
        dirty=set()
        if rows:
            journal.apply(rows)
        for p in rows:
            x,z=p['x'],p['z']
            rx,rz=x//cells,z//cells
            dirty.update((a,b) for a in ([rx-1,rx] if x%cells==0 else [rx])
                         for b in ([rz-1,rz] if z%cells==0 else [rz]))
        return sorted(dirty)
    def load(rx,rz,lod):
        ox,oz=rx*cells,rz*cells
        grid={(x,z):sample(x,z) for z in range(oz,oz+cells+1) for x in range(ox,ox+cells+1)}
        terrain=mesh(rx,rz,cells,lod,lambda x,z:grid[x,z])
        payload={'mesh':terrain,'samples':list(grid.values())}
        payload['_plants']=placement(seed,rx,rz,cells,lambda x,z:grid[x,z])
        return payload
    outcome=stream(doc['camera'],cells,doc['radius'],doc['budget'],load,before=before)
    if format=='checkpoint':
        return journal.dump()
    for i,frame in enumerate(outcome['frames']):
        env=environment(seed,i,doc['day_ticks'],doc['season_ticks'],doc['weather'])
        frame['environment']=env
        for entry in frame['active']:
            entry['instances']=instances(entry['payload']['_plants'],env,interactions.get(i))
    for frame in outcome['frames']:
        for entry in frame['active']:
            entry['payload'].pop('_plants',None)
    report={'schema':'mossrail.open-world-report/v1',**outcome,'checkpoint':journal.dump(),'world_sha256':base}
    need(len(encode(report))<=24*1024*1024,'Terrain preview exceeds 24 MiB.','MR_OPEN_WORLD_BUDGET')
    return report
