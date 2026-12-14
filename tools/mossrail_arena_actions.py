"""Deterministic recovery, cast, charge and combo windows."""
def queue(actor,ability,target,tick,pay):
    aid=ability['id']
    if (actor['life']<=0 or tick<actor['stagger_until'] or actor['queued'] is not None
            or tick<actor['cooldowns'].get(aid,0)):
        return False
    ready=tick+ability['windup']
    pending={'id':aid,'target':target,'start':tick,'ready':ready,'deadline':ready+ability['max_charge'],
             'cooldown':ability['cooldown'],'combo_window':ability['combo_window']}
    if not pay(actor,ability):
        return False
    actor['queued']=pending
    return True

def release(actor,tick,forced=False):
    pending=actor['queued']
    if pending is None:
        return None
    if actor['life']<=0 or tick<actor['stagger_until']:
        actor['queued']=None
        return None
    if tick<pending['deadline' if forced else 'ready']:
        return None
    aid=pending['id']
    charge=min(tick,pending['deadline'])-pending['ready']
    combo=actor['combo']
    count=combo['count']+1 if tick<combo['until'] else 1
    actor['queued']=None
    actor['cooldowns'][aid]=tick+pending['cooldown']
    combo.update(count=count,until=tick+pending['combo_window'])
    return {'id':aid,'target':pending['target'],'charge':charge,'combo':count}
