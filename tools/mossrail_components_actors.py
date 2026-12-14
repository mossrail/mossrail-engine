"""Composable fictional game actors; each handler writes only its own state."""
from mossrail_components_common import require,key

OFFSETS={'first':[0,2,0],'third':[0,4,-8],'top':[0,10,0],'isometric':[4,7,4]}
UNITS=((0,1024),(724,724),(1024,0),(724,-724),(0,-1024),(-724,-724),(-1024,0),(-724,724))
def fields(a,*keys): require(type(a) is dict and set(a)==set(keys),'Unexpected actor action fields.')
def ident(v): require(key(v),'Expected an actor/item ID.');return v
def num(v,a,b): require(type(v) is int and a<=v<=b,'Actor number outside bounds.');return v
def pose(s):
    p=s.get('position');require(type(p) is list and len(p)==3,'Expected a positional component.')
    return [num(v,-100000,100000) for v in p]
def move(s,a,c): fields(a,'x','z');s['position']=[num(a['x'],-100000,100000),0,num(a['z'],-100000,100000)];return s
def recover(s,a,c): fields(a,'life');s['life']=min(100,s['life']+num(a['life'],0,100));return s
def wound(s,a,c): fields(a,'life');s['life']=max(0,s['life']-num(a['life'],0,100));return s
def mount(s,a,c):
    fields(a,'character');who=ident(a['character']);r=c.get(who)
    require(s['rider'] is None and type(r.get('life')) is int and r['life']>0,'Needs a live rider and vacant vehicle.')
    require(sum((x-y)**2 for x,y in zip(pose(r),pose(s)))<=64,'Rider is too far away.')
    s['rider']=who;return s
def drive(s,a,c):
    fields(a,'turn','throttle');require(s['rider'] is not None and c.get(s['rider']).get('life',0)>0,'Mount an active rider first.')
    heading=(s['heading']+num(a['turn'],-90,90))%360;v=num(a['throttle'],-12,12);u,w=UNITS[((heading+22)//45)%8]
    p=pose(s)
    def offset(q):
        return (1 if q>=0 else -1)*((abs(q)+512)//1024)
    s.update(heading=heading,speed=v,position=[num(p[0]+offset(v*u),-100000,100000),p[1],num(p[2]+offset(v*w),-100000,100000)])
    return s
def dismount(s,a,c): fields(a);require(s['rider'] is not None,'No rider.');s.update(rider=None,speed=0);return s
def aim(s,c):
    require(s['target'] is not None,'Camera has no target.')
    p=pose(c.get(s['target']));s.update(target_position=p,eye=[x+y for x,y in zip(p,OFFSETS[s['mode']])]);return s
def follow(s,a,c):
    fields(a,'target','mode');require(type(a['mode']) is str and a['mode'] in OFFSETS,'Unknown camera mode.')
    s.update(target=ident(a['target']),mode=a['mode']);return aim(s,c)
def update(s,a,c): fields(a);return aim(s,c)
def learn(s,a,c):
    fields(a,'id','cost','power');k=ident(a['id']);require(k not in s['learned'] and len(s['learned'])<32,'Ability already known or limit reached.')
    s['learned'][k]={'cost':num(a['cost'],1,100),'power':num(a['power'],1,100)};return s
def use(s,a,c):
    fields(a,'id');k=ident(a['id']);ab=s['learned'].get(k)
    require(ab is not None and s['energy']>=ab['cost'],'Unknown or unaffordable ability.')
    s['energy']-=ab['cost'];n=num(s['serial']+1,1,1000000);s.update(serial=n,last_used={'id':k,'power':ab['power'],'serial':n});return s
def spar(s,a,c):
    fields(a,'ability','target');owner,target=ident(a['ability']),ident(a['target'])
    run=c.get(owner).get('last_used');receiver=c.get(target)
    require(type(run) is dict and type(receiver.get('life')) is int and receiver['life']>0,'Needs used ability and live fictional target.')
    n=num(run.get('serial'),1,1000000)
    require((owner in s['seen'] or len(s['seen'])<32) and n>s['seen'].get(owner,0),'Ability already consumed or source limit.')
    s['seen'][owner]=n;s['last']={'target':target,'ability':run['id'],'practice_damage':min(receiver['life'],num(run.get('power'),1,100))}
    s['rounds']=num(s['rounds']+1,1,1000000);return s
def equip(s,a,c):
    fields(a,'slot','item');slot,item=ident(a['slot']),ident(a['item'])
    require(slot in {'head','body','hands','accessory'} and all(k==slot or v!=item for k,v in s['slots'].items()),'Invalid or duplicate slot/item.')
    s['slots'][slot]=item;return s
def unequip(s,a,c): fields(a,'slot');k=ident(a['slot']);require(k in s['slots'],'Slot is empty.');del s['slots'][k];return s
def interact(s,a,c):
    fields(a,'target','verb');k,v=ident(a['target']),ident(a['verb'])
    require(v in ('talk','open','collect','inspect'),'Unknown interaction.');c.get(k)
    s['count']=num(s['count']+1,1,1000000);s['last']={'target':k,'verb':v};return s

def training_config(s,a,c):
    fields(a,'item','cooldown','charges')
    s.update(item=ident(a['item']),cooldown=num(a['cooldown'],0,100),charges=num(a['charges'],0,100),ready=0,last=None)
    return s
def training_use(s,a,c):
    fields(a,'equipment')
    worn=c.get(ident(a['equipment'])).get('slots',{})
    require(s['item'] is not None and s['item']==worn.get('hands') and s['charges']>0 and c.tick>=s['ready'],
            'Training prop must be equipped, charged and ready.')
    s['charges']-=1;s['ready']=c.tick+s['cooldown'];s['last']={'item':s['item'],'tick':c.tick};return s

COMPONENTS={
 'character':({'position':[0,0,0],'life':100},{'move':move,'recover':recover,'wound':wound}),
 'vehicle':({'position':[0,0,0],'heading':0,'speed':0,'rider':None},{'mount':mount,'drive':drive,'dismount':dismount}),
 'camera':({'target':None,'mode':'third','target_position':[0,0,0],'eye':[0,4,-8]},{'follow':follow,'update':update}),
 'combat':({'rounds':0,'last':None,'seen':{}},{'spar':spar}),
 'abilities':({'energy':100,'learned':{},'last_used':None,'serial':0},{'learn':learn,'use':use}),
 'training_prop':({'item':None,'cooldown':0,'charges':0,'ready':0,'last':None},{'configure':training_config,'use':training_use}),
 'equipment':({'slots':{}},{'equip':equip,'unequip':unequip}),
 'interaction':({'count':0,'last':None},{'use':interact}),
}
