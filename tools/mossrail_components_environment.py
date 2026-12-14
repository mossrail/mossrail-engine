"""Reusable bounded simulation of world-state, perception and spawn."""
from mossrail_components_common import require,key

STANCES=('ally','neutral','hostile')
WEATHER=('clear','rain','fog','snow')
def fields(a,*ks):require(type(a) is dict and a.keys()==set(ks),'Unexpected environment fields.')
def ident(v):require(key(v),'Invalid component identifier.');return v
def n(v,lo,hi):require(type(v) is int and lo<=v<=hi,'Environment integer outside bounds.');return v
def faction_inspect(s,a,c):
    fields(a,'faction');k=ident(a['faction']);v=s['reputation'].get(k,0)
    s['last']={'faction':k,'reputation':v,'stance':s['relations'].get(k,'ally' if v>=250 else 'hostile' if v<=-250 else 'neutral'),'tick':c.tick};return s
def adjust(s,a,c):
    fields(a,'faction','delta');k=ident(a['faction']);r=s['reputation']
    require(k in r or len(r)<32,'Faction limit.');r[k]=max(-1000,min(1000,r.get(k,0)+n(a['delta'],-1000,1000)))
    return faction_inspect(s,{'faction':k},c)
def relation(s,a,c):
    fields(a,'faction','stance');k=ident(a['faction']);require(a['stance'] in STANCES and (k in s['relations'] or len(s['relations'])<32),'Invalid stance or faction limit.')
    s['relations'][k]=a['stance'];return faction_inspect(s,{'faction':k},c)
def stealth_config(s,a,c):
    fields(a,'sight','hearing','threshold');s.update(sight=n(a['sight'],0,10000),hearing=n(a['hearing'],0,10000),threshold=n(a['threshold'],1,1000))
    s['detected']=s['awareness']>=s['threshold'];return s
def observe(s,a,c):
    fields(a,'distance','visibility','noise','blocked');d=n(a['distance'],0,10000)
    v,h=n(a['visibility'],0,1000),n(a['noise'],0,1000);require(type(a['blocked']) is bool,'Expected blocked boolean.')
    def attenuate(x,r):return x*(r-d)//r if d<r else 0
    seen=0 if a['blocked'] else attenuate(v,s['sight']);heard=attenuate(h,s['hearing'])
    s['awareness']=max(0,min(1000,s['awareness']+max(seen,heard)//4-25));s['detected']=s['awareness']>=s['threshold']
    s['last']={'visual':seen,'audible':heard,'tick':c.tick};return s
def spawn_config(s,a,c):
    fields(a,'limit','delay','kind','sites');cap=n(a['limit'],1,32);delay=n(a['delay'],0,10000)
    require(len(s['active'])<=cap and type(a['sites']) is list and 1<=len(a['sites'])<=32,'Invalid spawn capacity/sites.')
    sites=[]
    for site in a['sites']:
        require(type(site) is list and len(site)==3,'Spawn site needs XYZ coordinates.')
        p=[n(x,-1000000,1000000) for x in site];require(p not in sites,'Duplicate spawn site.');sites.append(p)
    s.update(limit=cap,delay=delay,kind=ident(a['kind']),sites=sites,cursor=0);return s
def spawn_one(s,a,c):
    fields(a,'id');k=ident(a['id']);sites,active=s['sites'],s['active']
    require(sites and k not in active and len(active)<s['limit'] and c.tick>=s['next_tick'],'Spawner unconfigured, full or cooling down.')
    occupied={tuple(p['position']) for p in active.values()}
    for i in range(len(sites)):
        at=(s['cursor']+i)%len(sites)
        if tuple(sites[at]) not in occupied:
            active[k]={'kind':s['kind'],'position':list(sites[at]),'tick':c.tick}
            s.update(cursor=(at+1)%len(sites),next_tick=c.tick+s['delay']);return s
    require(False,'All spawn sites occupied.')
def despawn(s,a,c):fields(a,'id');k=ident(a['id']);require(k in s['active'],'Unknown active spawn.');del s['active'][k];return s
def weather_step(s,a,c):
    fields(a);w=s['transition']
    if w is None:return s
    age=max(0,c.tick-w['start']);dt=w['duration']
    if age>=dt:s.update(kind=w['kind'],intensity=w['to'],transition=None)
    else:s['intensity']=(w['from']*(dt-age)+w['to']*age)//dt
    return s
def weather_set(s,a,c):
    fields(a,'kind','intensity','duration');require(a['kind'] in WEATHER,'Unknown weather kind.')
    strength,dt=n(a['intensity'],0,1000),n(a['duration'],0,10000);weather_step(s,{},c)
    s['transition']={'kind':a['kind'],'from':s['intensity'],'to':strength,'start':c.tick,'duration':dt};return weather_step(s,{},c)
COMPONENTS={
 'faction':({'reputation':{},'relations':{},'last':None},{'adjust':adjust,'relation':relation,'inspect':faction_inspect}),
 'stealth':({'sight':100,'hearing':50,'threshold':400,'awareness':0,'detected':False,'last':None},{'configure':stealth_config,'observe':observe}),
 'spawn':({'limit':1,'delay':0,'kind':None,'sites':[],'cursor':0,'active':{},'next_tick':0},{'configure':spawn_config,'spawn':spawn_one,'despawn':despawn}),
 'weather':({'kind':'clear','intensity':0,'transition':None},{'set':weather_set,'step':weather_step}),
}
