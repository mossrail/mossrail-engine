"""Executable deterministic starter loops for eight strategy and simulation genres."""
from copy import deepcopy


def require(ok,msg):
    if not ok:
        raise ValueError(msg)


def integer(value,lo,hi):
    return type(value) is int and lo<=value<=hi


def demo(*names):
    return [{'action':name} if type(name) is str else {'action':name[0],**name[1]} for name in names]


TEMPLATES={
    'rts':{'name':'RTS — Guarda da fronteira','help':['Treine unidades na fila e acumule recursos por tick.',
           'Use reconhecimento e despacho para tomar o posto antes de perder a base.'],
           'actions':['train','scout','advance','attack'],
           'demo':demo('train','train','scout','advance','advance','attack','advance')},
    'turnos':{'name':'Turnos — Ponte em disputa','help':['Aproxime-se um passo por turno e ataque uma casa adjacente.',
              'Defender absorve a reação inimiga; sobreviva à troca de turnos.'],
              'actions':['move','strike','guard'],
              'demo':demo(('move',{'delta':1}),('move',{'delta':1}),'strike','strike')},
    'city-builder':{'name':'City Builder — Bairro em expansão','help':['Plante infraestrutura: moradia, energia e serviço.',
                    'Avance o dia para crescer e pague os custos do orçamento.'],
                    'actions':['build','day'],
                    'demo':demo(('build',{'building':'homes'}),('build',{'building':'power'}),
                                ('build',{'building':'services'}),'day','day','day')},
    'colony-sim':{'name':'Colony Simulator — Inverno no posto','help':['Aloque trabalhadores a alimento e combustível.',
                   'Sobreviva ao frio e mantenha estoques durante quatro dias.'],
                   'actions':['assign','day'],
                   'demo':demo(('assign',{'role':'food','workers':2}),('assign',{'role':'heat','workers':1}),
                               'day','day','day','day')},
    'tycoon':{'name':'Tycoon — Loja de bairro','help':['Ajuste o preço e estude demanda, estoque e margem.',
              'As despesas do dia entram no caixa mesmo sem vendas.'],
              'actions':['price','restock','advertise','day'],
              'demo':demo(('price',{'amount':6}),('restock',{'units':8}),'advertise','day','day')},
    'farming':{'name':'Farming — Feira da colheita','help':['Semeie, regue e espere antes de colher.',
               'A terra seca não avança; colha antes do fim da estação.'],
               'actions':['plant','water','day','harvest'],
               'demo':demo(('plant',{'plot':0}),('water',{'plot':0}),'day',('water',{'plot':0}),'day',('harvest',{'plot':0}))},
    'grand-strategy':{'name':'Grand Strategy — Pacto regional','help':['Invista em relações entre estados e formalize dois tratados.',
                      'O comércio altera receita e estabilidade a cada turno.'],
                      'actions':['envoy','treaty','turn'],
                      'demo':demo(('envoy',{'nation':'north'}),('envoy',{'nation':'north'}),
                                  ('treaty',{'nation':'north'}),('envoy',{'nation':'coast'}),
                                  ('envoy',{'nation':'coast'}),('treaty',{'nation':'coast'}),'turn','turn')},
    'gerenciamento':{'name':'Gerenciamento — Plantão da oficina','help':['Divida a capacidade entre pedidos com prazos distintos.',
                     'Entregue todos dentro do prazo; atrasos em pedidos ativos causam derrota.'],
                     'actions':['assign','shift'],
                     'demo':demo(('assign',{'job':'a','workers':2}),('assign',{'job':'b','workers':1}),
                                 'shift','shift','shift')},
}


def start(slug,seed):
    require(type(slug) is str and slug in TEMPLATES and integer(seed,0,2**32-1),'Invalid strategy starter or seed.')
    base={'template':slug,'seed':seed,'tick':0,'status':'playing'}
    profile={
        'rts':{'ore':13,'workers':2,'army':1,'base_hp':4,'enemy':3,'orders':[],'scouted':False},
        'turnos':{'pos':0,'enemy_pos':3,'hp':5,'enemy_hp':4,'prepared':False},
        'city-builder':{'cash':14,'population':0,'homes':0,'power':0,'services':0,'unserved':0},
        'colony-sim':{'people':3,'food':3,'fuel':2,'roles':{'food':0,'heat':0},'health':3},
        'tycoon':{'cash':30,'price':5,'stock':3,'promotion':0,'units_sold':0,'profit':0},
        'farming':{'coins':2,'sold':0,'plots':[{'stage':-1,'wet':False} for _ in range(3)]},
        'grand-strategy':{'treasury':16,'relations':{'north':0,'coast':0},'treaties':[],
                          'stability':3,'trade_turns':0},
        'gerenciamento':{'capacity':3,'jobs':{'a':{'work':4,'deadline':2,'workers':0},
                            'b':{'work':3,'deadline':3,'workers':0}},'completed':[]}
    }
    return {**base,**profile[slug]}


def fields(cmd,*values):
    require(set(cmd)=={'action',*values},'Unexpected strategy order fields.')


def advance(state,limit,won=False,lost=False):
    state['tick']+=1
    if won:
        state['status']='won'
    elif lost or state['tick']>=limit:
        state['status']='lost'


def rts(s,c,a):
    fields(c)
    if a=='train':
        require(s['ore']>=4 and len(s['orders'])<4,'Need ore and free production capacity.')
        s['ore']-=4;s['orders'].append({'kind':'train','due':s['tick']+2})
    elif a=='scout':
        require(not s['scouted'],'Post already scouted.')
        s['scouted']=True
    elif a=='attack':
        require(s['scouted'] and s['army']>=s['enemy'] and not any(x['kind']=='attack' for x in s['orders']),
                'Scout and assemble a large enough force before dispatch.')
        s['orders'].append({'kind':'attack','due':s['tick']+1})
    else:
        s['ore']+=s['workers']
        due=[x for x in s['orders'] if x['due']<=s['tick']+1]
        s['orders']=[x for x in s['orders'] if x not in due]
        for order in sorted(due,key=lambda q:q['kind']!='train'):
            if order['kind']=='train':s['army']+=1
            else:
                s['enemy']=max(0,s['enemy']-s['army'])
                s['army']=max(0,s['army']-1)
        if (s['tick']+1)%3==0 and s['enemy']>0:s['base_hp']-=1
        advance(s,12,s['enemy']==0,s['base_hp']<=0)


def turns(s,c,a):
    if a=='move':
        fields(c,'delta'); d=c['delta']
        require(type(d) is int and d in (-1,1) and 0<=s['pos']+d<s['enemy_pos'],'Move one free square.')
        s['pos']+=d
    elif a=='strike':
        fields(c)
        require(abs(s['pos']-s['enemy_pos'])==1,'Target is not adjacent.')
        s['enemy_hp']=max(0,s['enemy_hp']-2-int(s['prepared']))
        s['prepared']=False
    else:
        fields(c);s['prepared']=True
    if s['enemy_hp'] and abs(s['pos']-s['enemy_pos'])==1 and a!='guard':s['hp']-=1
    advance(s,8,s['enemy_hp']==0,s['hp']<=0)


def city(s,c,a):
    if a=='build':
        fields(c,'building'); b=c['building']
        cost={'homes':3,'power':4,'services':4}
        require(type(b) is str and b in cost and s['cash']>=cost[b] and s[b]<4,'Building cannot be placed.')
        s['cash']-=cost[b];s[b]+=1
    else:
        fields(c)
        cap=min(8*s['homes'],8*s['power'])
        s['population']=min(cap,s['population']+2)
        s['unserved']=max(0,s['population']-6*s['services'])
        s['cash']+=s['population']-(s['power']+s['services']+2*s['unserved'])
        advance(s,10,s['population']>=6 and s['unserved']==0 and s['cash']>=0,s['cash']<0)


def colony(s,c,a):
    if a=='assign':
        fields(c,'role','workers');key,n=c['role'],c['workers']
        require(type(key) is str and key in s['roles'] and integer(n,0,3)
                and sum(s['roles'].values())-s['roles'][key]+n<=s['people'],'Invalid workforce allocation.')
        s['roles'][key]=n
    else:
        fields(c)
        food=s['food']+2*s['roles']['food']-s['people']
        fuel=s['fuel']+2*s['roles']['heat']-(1+(s['tick']+s['seed'])%2)
        s['health']-=int(food<0)+int(fuel<0)
        s['food'],s['fuel']=max(0,food),max(0,fuel)
        advance(s,7,s['tick']>=3 and s['food']>=3 and s['fuel']>=2,s['health']<=0)


def tycoon(s,c,a):
    if a=='price':
        fields(c,'amount')
        require(integer(c['amount'],1,12),'Price must be 1–12 coins.');s['price']=c['amount']
    elif a=='restock':
        fields(c,'units'); n=c['units']
        require(integer(n,1,12) and s['stock']+n<=32 and s['cash']>=2*n,'Cannot acquire stock.')
        s['cash']-=2*n;s['stock']+=n
    elif a=='advertise':
        fields(c);require(s['cash']>=3 and s['promotion']==0,'Cannot start promotion.')
        s['cash']-=3;s['profit']-=3;s['promotion']=2
    else:
        fields(c)
        demand=max(0,8-s['price']+(s['seed']+s['tick'])%2+2*int(s['promotion']>0))
        units=min(s['stock'],demand)
        s['cash']+=units*s['price']-2;s['stock']-=units
        s['profit']+=units*(s['price']-2)-2;s['units_sold']+=units
        s['promotion']=max(0,s['promotion']-1)
        advance(s,8,s['units_sold']>=8 and s['profit']>=20,s['cash']<0)


def farm(s,c,a):
    if a=='day':
        fields(c)
        for p in s['plots']:
            if 0<=p['stage']<2 and p['wet']:p['stage']+=1
            p['wet']=False
        advance(s,6)
        return
    fields(c,'plot'); idx=c['plot']
    require(integer(idx,0,len(s['plots'])-1),'Unknown plot.')
    p=s['plots'][idx]
    if a=='plant':
        require(p['stage']==-1 and s['coins']>=1,'Need a free plot and seed money.')
        p['stage']=0;s['coins']-=1
    elif a=='water':
        require(0<=p['stage']<2 and not p['wet'],'Water a planted unwatered plot.')
        p['wet']=True
    else:
        require(p['stage']==2,'Crop is not ready.')
        p['stage']=-1;s['coins']+=5;s['sold']+=1
        if s['sold']>=1 and s['coins']>=6:s['status']='won'


def grand(s,c,a):
    if a=='turn':
        fields(c)
        treaties=len(s['treaties'])
        s['treasury']+=2*treaties-1
        s['stability']=min(6,s['stability']+1) if treaties==2 else s['stability']-1
        if treaties==2:s['trade_turns']+=1
        advance(s,8,s['trade_turns']>=2 and s['stability']>=5,s['stability']<=0 or s['treasury']<0)
        return
    fields(c,'nation'); key=c['nation']
    require(type(key) is str and key in s['relations'] and key not in s['treaties'],'Invalid negotiation counterpart.')
    if a=='envoy':
        require(s['treasury']>=3 and s['relations'][key]<4,'Cannot fund another envoy.')
        s['treasury']-=3;s['relations'][key]+=2
    else:
        require(s['relations'][key]>=4,'Relations insufficient for a treaty.')
        s['treaties'].append(key)


def management(s,c,a):
    if a=='assign':
        fields(c,'job','workers'); key,n=c['job'],c['workers']
        jobs=s['jobs']
        require(type(key) is str and key in jobs and jobs[key]['work']>0 and integer(n,0,s['capacity'])
                and sum(j['workers'] for j in jobs.values())-jobs[key]['workers']+n<=s['capacity'],
                'Invalid staff allocation.')
        jobs[key]['workers']=n
    else:
        fields(c); late=False
        for key,j in s['jobs'].items():
            if not j['work']:continue
            j['work']=max(0,j['work']-j['workers'])
            if not j['work']:
                j['workers']=0;s['completed'].append(key)
            elif s['tick']+1>=j['deadline']:late=True
        advance(s,4,len(s['completed'])==len(s['jobs']),late)


_RUN={'rts':rts,'turnos':turns,'city-builder':city,'colony-sim':colony,'tycoon':tycoon,
      'farming':farm,'grand-strategy':grand,'gerenciamento':management}


def step(slug,state,cmd):
    require(type(slug) is str and slug in _RUN and type(state) is dict and state.get('template')==slug
            and state.get('status')=='playing','Starter session is absent or terminal.')
    require(type(cmd) is dict and type(cmd.get('action')) is str and cmd['action'] in TEMPLATES[slug]['actions'],
            'Unknown strategy order.')
    next_state=deepcopy(state)
    _RUN[slug](next_state,cmd,cmd['action'])
    return next_state
