"""Reusable inventory, recipes, world resources and survival state."""
from mossrail_components_common import require,key

LIMIT=1_000_000
def args(a,*ks):require(type(a) is dict and a.keys()==set(ks),'Unexpected resource action fields.')
def ident(v):require(key(v),'Expected bounded resource ID.');return v
def n(v,lo=1,hi=LIMIT):require(type(v) is int and lo<=v<=hi,'Resource amount outside bounds.');return v
def quantities(v):
    require(type(v) is dict and 1<=len(v)<=32,'Expected nonempty bounded item counts.')
    return {ident(k):n(x) for k,x in sorted(v.items())}
def add_to(s,q,factor=1):
    for k,v in q.items():
        z=s.get(k,0)+factor*v;require(0<=z<=LIMIT,'Insufficient resource stock or stock cap.')
        if z:s[k]=z
        else:s.pop(k,None)
    require(len(s)<=128,'Too many item types.')
def stock(s,a,c):args(a,'items');add_to(s['stock'],quantities(a['items']));return s
def remove(s,a,c):
    args(a,'items');q=quantities(a['items'])
    for k,v in q.items():
        require(s['stock'].get(k,0)-sum(x==k for x in s['equipped'].values())>=v,'Cannot remove reserved equipment or missing stock.')
    add_to(s['stock'],q,-1);return s
def equip(s,a,c):
    args(a,'slot','item');slot,item=ident(a['slot']),ident(a['item'])
    require((slot in s['equipped'] or len(s['equipped'])<16) and
            s['stock'].get(item,0)>sum(v==item for k,v in s['equipped'].items() if k!=slot),'Item already reserved or missing.')
    s['equipped'][slot]=item;return s
def unequip(s,a,c):
    args(a,'slot');slot=ident(a['slot']);require(slot in s['equipped'],'Slot not equipped.')
    del s['equipped'][slot];return s
def claim(s,a,c):
    args(a,'source');k=ident(a['source']);r=c.get(k).get('last_yield')
    require(type(r) is dict and r.keys()=={'id','serial','items'},'Source has no recognized item receipt.')
    serial=n(r['serial']);require(serial>s['claimed'].get(k,0) and (k in s['claimed'] or len(s['claimed'])<64),'Yield already claimed or source cap.')
    add_to(s['stock'],quantities(r['items']));s['claimed'][k]=serial;return s
def receipt(s,k,items):
    s['serial']=n(s['serial']+1);s['last_yield']={'id':k,'serial':s['serial'],'items':dict(items)};return s
def insert(collection,k,obj):
    require(k not in collection and len(collection)<64,'Duplicate definition or definition budget reached.');collection[k]=obj
def define_recipe(s,a,c):
    args(a,'id','inputs','outputs');insert(s['recipes'],ident(a['id']),{'inputs':quantities(a['inputs']),'outputs':quantities(a['outputs'])});return s
def craft(s,a,c):
    args(a,'id');k=ident(a['id']);r=s['recipes'].get(k)
    require(r is not None,'Unknown recipe.')
    add_to(s['stock'],r['inputs'],-1);add_to(s['stock'],r['outputs']);s['last']=k;return s
def define_blueprint(s,a,c):
    args(a,'id','inputs');insert(s['blueprints'],ident(a['id']),quantities(a['inputs']));return s
def construct(s,a,c):
    args(a,'id','site');k,site=ident(a['id']),ident(a['site']);r=s['blueprints'].get(k)
    require(r is not None and site not in s['sites'] and len(s['sites'])<64,'Unknown blueprint or occupied site.')
    add_to(s['stock'],r,-1);s['sites'][site]={'blueprint':k,'tick':c.tick};return s
def define_deposit(s,a,c):
    args(a,'id','item','remaining');insert(s['deposits'],ident(a['id']),{'item':ident(a['item']),'remaining':n(a['remaining'],0)});return s
def gather(s,a,c):
    args(a,'id','quantity');k=ident(a['id']);v=n(a['quantity']);d=s['deposits'].get(k)
    require(d is not None and d['remaining']>=v,'Deposit exhausted or absent.')
    d['remaining']-=v;return receipt(s,k,{d['item']:v})
def define_crop(s,a,c):
    args(a,'id','ticks','output');insert(s['crops'],ident(a['id']),{'ticks':n(a['ticks'],1,10000),'output':quantities(a['output'])});return s
def plant(s,a,c):
    args(a,'id','plot');k,p=ident(a['id']),ident(a['plot'])
    require(k in s['crops'] and p not in s['plots'] and len(s['plots'])<64,'Unknown crop or occupied plot.')
    s['plots'][p]={'crop':k,'ready':s['time']+s['crops'][k]['ticks']};return s
def farm_tick(s,a,c):
    args(a,'ticks');s['time']=n(s['time']+n(a['ticks'],1,10000));return s
def harvest(s,a,c):
    args(a,'plot');p=ident(a['plot']);crop=s['plots'].get(p)
    require(crop is not None and crop['ready']<=s['time'],'Crop absent or immature.')
    del s['plots'][p];return receipt(s,p,s['crops'][crop['crop']]['output'])
def fund(s,a,c):args(a,'quantity');s['balance']=n(s['balance']+n(a['quantity']));return s
def list_item(s,a,c):
    args(a,'item','buy','sell');k=ident(a['item']);b=n(a['buy']);v=n(a['sell'],0)
    require(v<=b and (k in s['prices'] or len(s['prices'])<64),'Arbitrage or price-list limit.')
    s['prices'][k]={'buy':b,'sell':v};return s
def trade(s,a,c,buy):
    args(a,'item','quantity');k=ident(a['item']);q=n(a['quantity']);p=s['prices'].get(k)
    require(p is not None,'Unknown market item.');delta=p['buy' if buy else 'sell']*q
    s['balance']=n(s['balance']+(-delta if buy else delta),0)
    add_to(s['stock'],{k:q},1 if buy else -1);return s
def buy(s,a,c):return trade(s,a,c,True)
def sell(s,a,c):return trade(s,a,c,False)
def survival_config(s,a,c):
    args(a,'food_rate','water_rate','damage');s['rates']={k:n(a[k],0,100) for k in a};return s
def survival_tick(s,a,c):
    args(a,'ticks');dt=n(a['ticks'],1,10000);r=s['rates']
    for _ in range(dt):
        s['food']=max(0,s['food']-r['food_rate']);s['water']=max(0,s['water']-r['water_rate'])
        if not s['food'] or not s['water']:s['health']=max(0,s['health']-r['damage'])
    return s
def consume(s,a,c):
    args(a,'food','water');s['food']=min(100,s['food']+n(a['food'],0,100));s['water']=min(100,s['water']+n(a['water'],0,100));return s

COMPONENTS={
 'inventory':({'stock':{},'equipped':{},'claimed':{}},{'add':stock,'remove':remove,'equip':equip,'unequip':unequip,'claim':claim}),
 'crafting':({'stock':{},'recipes':{},'last':None},{'stock':stock,'define':define_recipe,'craft':craft}),
 'construction':({'stock':{},'blueprints':{},'sites':{}},{'stock':stock,'define':define_blueprint,'build':construct}),
 'gathering':({'deposits':{},'serial':0,'last_yield':None},{'define':define_deposit,'gather':gather}),
 'farming':({'time':0,'crops':{},'plots':{},'serial':0,'last_yield':None},{'define':define_crop,'plant':plant,'tick':farm_tick,'harvest':harvest}),
 'economy':({'balance':0,'prices':{},'stock':{}},{'fund':fund,'list':list_item,'buy':buy,'sell':sell}),
 'survival':({'health':100,'food':100,'water':100,'rates':{'food_rate':1,'water_rate':2,'damage':1}},
             {'configure':survival_config,'tick':survival_tick,'consume':consume}),
}
