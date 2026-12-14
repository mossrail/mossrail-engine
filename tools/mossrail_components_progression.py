"""Reusable dialog, quest, XP, onboarding, navigation and accessible presets."""
from mossrail_components_common import require,key

def need(yes):require(yes,'Invalid progression action, arguments or state transition.')
def exact(a,*keys):need(type(a) is dict and a.keys()==set(keys))
def ident(v):need(key(v));return v
def words(v):need(type(v) is str and 1<=len(v)<=512 and all(ord(x)>=32 or x in '\t\n' for x in v));return v
def ids(v):
    need(type(v) is list and 1<=len(v)<=16 and all(map(key,v)) and len(set(v))==len(v));return list(v)
def integer(v,lo,hi):need(type(v) is int and lo<=v<=hi);return v
def dialog_open(s,d,c):
    exact(d,'id','text','choices');need(s['active'] is None and type(d['choices']) is list and len(d['choices'])<=8)
    opts=[]
    for row in d['choices']:
        exact(row,'id','text');opts.append({'id':ident(row['id']),'text':words(row['text'])})
    need(len({o['id'] for o in opts})==len(opts));s.update(active={'id':ident(d['id']),'text':words(d['text']),'choices':opts},last_choice=None);return s
def dialog_choose(s,d,c):
    exact(d,'id');choice=ident(d['id']);a=s['active']
    need(a is not None and any(o['id']==choice for o in a['choices']))
    s.update(last_choice={'dialog':a['id'],'choice':choice},active=None);return s
def dialog_close(s,d,c):exact(d);need(s['active'] is not None);s['active']=None;return s
def quest_accept(s,d,c):
    exact(d,'id','objectives');k=ident(d['id']);need(k not in s['quests'] and len(s['quests'])<32)
    s['quests'][k]={'objectives':ids(d['objectives']),'next':0,'status':'active'};return s
def quest_item(s,k):
    q=s['quests'].get(ident(k));need(q is not None and q['status']=='active');return q
def quest_advance(s,d,c):
    exact(d,'id','objective');q=quest_item(s,d['id']);i=q['next']
    need(i<len(q['objectives']) and q['objectives'][i]==ident(d['objective']));q['next']+=1;return s
def quest_complete(s,d,c):
    exact(d,'id');q=quest_item(s,d['id']);need(q['next']==len(q['objectives']));q['status']='complete';return s
def xp(s,d,c):
    if type(d) is dict and d.keys()=={'amount','quest_component','quest'}:
        cid,qid=ident(d['quest_component']),ident(d['quest']);token=[cid,qid]
        match=c.get(cid).get('quests',{}).get(qid)
        need(type(match) is dict and match.get('status')=='complete' and token not in s['rewarded'] and len(s['rewarded'])<64);s['rewarded'].append(token)
    else:exact(d,'amount')
    value=s['xp']+integer(d['amount'],1,100000);need(value<=1000000);s.update(xp=value,level=1+value//100);return s
def tutorial_defaults():return {'id':None,'steps':[],'next':0,'status':'idle'}
def tutorial_start(s,d,c):
    exact(d,'id','steps');need(s['status']!='active');s.update(id=ident(d['id']),steps=ids(d['steps']),next=0,status='active');return s
def tutorial_advance(s,d,c):
    exact(d,'step');need(s['status']=='active' and s['steps'][s['next']]==ident(d['step']));s['next']+=1
    if s['next']==len(s['steps']):s['status']='complete'
    return s
def tutorial_reset(s,d,c):exact(d);return tutorial_defaults()
def menu_open(s,d,c):
    exact(d,'id');k=ident(d['id']);need(len(s['stack'])<16 and (not s['stack'] or s['stack'][-1]!=k));s['stack'].append(k);return s
def menu_back(s,d,c):exact(d);need(bool(s['stack']));s['stack'].pop();return s
def settings_defaults():return {'music_volume':100,'sfx_volume':100,'text_scale_pct':100,'reduced_motion':False,'subtitles':True}
def settings_set(s,d,c):
    exact(d,'key','value');k=ident(d['key']);need(k in settings_defaults());v=d['value']
    if k in ('subtitles','reduced_motion'):need(type(v) is bool)
    elif k=='text_scale_pct':integer(v,75,200)
    else:integer(v,0,100)
    s[k]=v;return s
def settings_reset(s,d,c):exact(d);return settings_defaults()
COMPONENTS={
 'dialog':({'active':None,'last_choice':None},{'open':dialog_open,'choose':dialog_choose,'close':dialog_close}),
 'quest':({'quests':{}},{'accept':quest_accept,'advance':quest_advance,'complete':quest_complete}),
 'progression':({'xp':0,'level':1,'rewarded':[]},{'grant_xp':xp}),
 'tutorial':(tutorial_defaults(),{'start':tutorial_start,'advance':tutorial_advance,'reset':tutorial_reset}),
 'menu':({'stack':[]},{'open':menu_open,'back':menu_back}),
 'settings':(settings_defaults(),{'set':settings_set,'reset':settings_reset}),
}
