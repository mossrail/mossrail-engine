"""Bounded, typed cue intents for a fictional arena, not sound or art files."""
from mossrail_document import fail

CUES={
    'cast':('cast','cast_flash','cast_tone',0,0),
    'launched':('release','trail','release_tone',0,0),
    'guard':('brace','guard_ring','guard_tone',0,0),
    'shield':('recoil','shield_ring','shield_tone',1,1),
    'hit':('recoil','impact_flash','impact_tone',2,2),
    'critical':('recoil_heavy','critical_flash','critical_tone',4,4),
    'defeat':('defeat','defeat_fade','defeat_tone',0,0),
    'heal':('recover','heal_pulse','heal_tone',0,0)
}

def feedback(event):
    kind=event['type'];damage=None
    if kind=='impact':
        life,shield=event['life_damage'],event['shield_damage']
        if not (life or shield):
            return None
        damage={'life':life,'shield':shield}
        kind='critical' if event['critical'] and life else 'hit' if life else 'shield'
    if kind not in CUES or kind=='heal' and not event.get('healed'):
        return None
    anim,part,sound,stop,shake=CUES[kind]
    return {'tick':event['tick'],'source':event.get('source'),'target':event.get('target'),
            'animation':anim,'particle':part,'sound':sound,'damage_number':damage,
            'hitstop_ticks':stop,'shake':shake,'impact_style':kind}

def settle(events):
    cues=[];frames={};lanes={}
    for event in events:
        cue=feedback(event)
        if cue is None:
            continue
        tick=cue['tick']
        frame=frames.setdefault(tick,{'tick':tick,'count':0,'hitstop_ticks':0,'shake':0})
        if frame['count']>=64 or len(cues)>=4096:
            fail('MR_ARENA_FEEDBACK','Cue budget exceeded.')
        frame['count']+=1
        frame['hitstop_ticks']=max(frame['hitstop_ticks'],cue['hitstop_ticks'])
        frame['shake']=max(frame['shake'],cue['shake'])
        cues.append(cue)
        if cue['hitstop_ticks']:
            for lane in sorted({x for x in (cue['source'],cue['target']) if x is not None}):
                ls=lanes.setdefault(lane,{})
                ls[tick]=max(ls.get(tick,0),cue['hitstop_ticks'])
    return {'cues':cues,'frames':list(frames.values()),
            'lanes':{k:[{'tick':t,'hitstop_ticks':v} for t,v in seq.items()] for k,seq in sorted(lanes.items())}}
