"""Deterministic crafting progression over authored simulated attempts."""
from bisect import bisect_right
from hashlib import sha256
import re

ID=re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z')


def _need(ok,msg):
    if not ok:
        raise ValueError(msg)


def _id(v):
    return type(v) is str and len(v)<=64 and ID.fullmatch(v) is not None


def _int(v,a,b):
    return type(v) is int and a<=v<=b


def _fields(v,keys):
    return type(v) is dict and v.keys()==set(keys.split())


def simulate(spec,attempts,seed):
    _need(_fields(spec,'initial_coin levels items drops recipes unlock adaptive') and _int(seed,0,2**32-1),
          'Expected explicit economy spec and unsigned seed.')
    wallet,levels,items,drops,recipes,unlock,policy=(spec[k] for k in
        ('initial_coin','levels','items','drops','recipes','unlock','adaptive'))
    _need(_int(wallet,0,1000000) and type(levels) is list and 1<=len(levels)<=32 and
          all(_int(v,0,10**9) for v in levels) and levels[0]==0 and
          all(a<b for a,b in zip(levels,levels[1:])) and type(items) is dict and 1<=len(items)<=128 and
          all(_id(k) and _id(v) for k,v in items.items()) and type(drops) is list and 1<=len(drops)<=128
          and type(recipes) is dict and 1<=len(recipes)<=64 and all(map(_id,recipes)),
          'Invalid item, rarity pool, level, recipe or wallet limits.')
    pool={}
    for row in drops:
        _need(_fields(row,'item weight') and _id(row['item']) and row['item'] in items
              and row['item'] not in pool and _int(row['weight'],1,1000000),'Invalid weighted rarity entry.')
        pool[row['item']]=row['weight']
    cap=sum(pool.values())
    for r in recipes.values():
        _need(_fields(r,'coin inputs output level') and _int(r['coin'],0,1000000)
              and _int(r['level'],0,len(levels)-1) and all(type(r[k]) is dict and len(r[k])<=32
              and r[k].keys()<=items.keys() and all(_int(v,1,1000) for v in r[k].values())
              for k in ('inputs','output')) and bool(r['output']) and (r['coin'] or r['inputs']),
              'Invalid crafting recipe or missing source/sink.')
    _need(_fields(unlock,'level recipe') and _int(unlock['level'],0,len(levels)-1)
          and _id(unlock['recipe']) and unlock['recipe'] in recipes,'Invalid progression unlock.')
    if policy is not None:
        _need(_fields(policy,'initial min max win_streak loss_streak cooldown') and _int(policy['min'],0,16)
              and _int(policy['max'],policy['min'],16) and _int(policy['initial'],policy['min'],policy['max'])
              and _int(policy['win_streak'],2,16) and _int(policy['loss_streak'],2,16)
              and _int(policy['cooldown'],1,32),'Invalid optional tier policy.')
    _need(type(attempts) is list and len(attempts)<=4096,'Simulation attempt budget exceeded.')
    for r in attempts:
        _need(_fields(r,'id won ticks xp coin craft') and _id(r['id']) and type(r['won']) is bool
              and _int(r['ticks'],1,1000000) and _int(r['xp'],0,1000000) and _int(r['coin'],0,1000000)
              and (r['craft'] is None or (_id(r['craft']) and r['craft'] in recipes)),'Invalid attempt input.')
    inventory={}; seen=set(); crafted=set(); ledger=[]; history=[]; rarities={}
    xp=clock=wins=losses=cooldown=gain_coin=spent_coin=0
    tier=policy['initial'] if policy else None
    unlock_tick=None
    for r in attempts:
        reward=r['id']; recipe=r['craft']; used=tier
        if reward in seen:
            history.append({'id':reward,'status':'duplicate','tick':clock,'craft':None})
            continue
        seen.add(reward); clock+=r['ticks']; item=None; craft=None
        if r['won']:
            draw=int.from_bytes(sha256(f'{seed}:{reward}'.encode('ascii')).digest()[:8],'big')%cap
            for item,weight in sorted(pool.items()):
                if draw<weight: break
                draw-=weight
            wallet+=r['coin']; gain_coin+=r['coin']; xp+=r['xp']; inventory[item]=inventory.get(item,0)+1
            rarities[items[item]]=rarities.get(items[item],0)+1
            ledger.append({'tick':clock,'id':reward,'action':'reward','coin_delta':r['coin'],
                           'xp_delta':r['xp'],'item_delta':{item:1}})
        level=bisect_right(levels,xp)-1
        if recipe is not None:
            p=recipes[recipe]
            if recipe in crafted: craft='duplicate'
            elif level<p['level']: craft='level'
            elif wallet<p['coin'] or any(inventory.get(k,0)<v for k,v in p['inputs'].items()): craft='insufficient'
            else:
                craft='applied'
                delta={k:p['output'].get(k,0)-p['inputs'].get(k,0) for k in sorted(p['inputs'].keys()|p['output'].keys())}
                wallet-=p['coin']; spent_coin+=p['coin']; crafted.add(recipe)
                for k,d in delta.items():
                    n=inventory.get(k,0)+d
                    if n: inventory[k]=n
                    else: inventory.pop(k,None)
                ledger.append({'tick':clock,'id':recipe,'action':'craft','coin_delta':-p['coin'],
                               'xp_delta':0,'item_delta':delta})
        if unlock_tick is None and level>=unlock['level'] and unlock['recipe'] in crafted:
            unlock_tick=clock
        if policy is not None:
            if cooldown:
                cooldown-=1
            else:
                wins=wins+1 if r['won'] else 0
                losses=losses+1 if not r['won'] else 0
                change=1 if wins>=policy['win_streak'] else -1 if losses>=policy['loss_streak'] else 0
                if change:
                    tier=min(policy['max'],max(policy['min'],tier+change))
                    wins=losses=0
                    if tier!=used: cooldown=policy['cooldown']
        history.append({'id':reward,'status':'win' if r['won'] else 'loss','tick':clock,
                        'level':level,'drop':item,'craft':craft,'tier_used':used,'next_tier':tier,
                        'cooldown':cooldown})
    _need(wallet==spec['initial_coin']+gain_coin-spent_coin and wallet>=0 and min(inventory.values(),default=0)>=0,
          'Economy conservation failed.')
    return {'schema':'mossrail.studio-economy-run/v1','seed':seed,'wallet':wallet,'xp':xp,
            'level':bisect_right(levels,xp)-1,'inventory':dict(sorted(inventory.items())),
            'rarities':dict(sorted(rarities.items())),'crafted':sorted(crafted),'unlock_tick':unlock_tick,
            'elapsed_ticks':clock,'coin_received':gain_coin,'coin_spent':spent_coin,
            'next_tier':tier,'attempts':history,'ledger':ledger}
