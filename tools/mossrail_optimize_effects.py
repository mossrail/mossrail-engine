"""Measure actual VFX budget and content-addressed HUD builds against baselines."""
from hashlib import sha256
from mossrail_document import decode,encode,fail

def need(ok,msg):
    if not ok:fail('MR_OPTIMIZE_EFFECTS',msg)

class Candidate:
    """Only a single already-authorized document is overridden, in memory."""
    def __init__(self,workspace,path,doc):
        self.workspace,self.path,self.raw=workspace,path,encode(doc)
    def read(self,path,*args,**kwargs):
        return (self.raw,None) if path==self.path else self.workspace.read(path,*args,**kwargs)

def particles(root,graph,budget,protect):
    from mossrail_vfx import run
    data=decode(root.read(graph,128*1024)[0])
    need(type(data) is dict and type(data.get('particle_budget')) is int and 1<=budget<data['particle_budget'],
         'Optimized particle cap must be smaller than the authored cap.')
    before=run(root,graph)
    adjusted={**data,'particle_budget':budget}
    after=run(Candidate(root,graph,adjusted),graph)
    def important(report):
        return [[p for p in f['collisions'] if p['emitter']==protect] for f in report['frames']]
    need(any(important(before)) and important(before)==important(after),'Protected VFX contact changed or was not exercised.')
    left,right=(sum(fr['live'] for fr in case['frames']) for case in (before,after))
    need(right<left,'The new particle cap did not reduce exercised work.')
    return {'baseline_totals':before['totals'],'optimized_totals':after['totals'],'protected_emitter':protect,
            'protected_contacts_equal':True,'baseline_live_steps':left,'optimized_live_steps':right,
            'protected_contacts_sha256':sha256(encode(important(after))).hexdigest()}

def hud(root,path,widget,values):
    from mossrail_game_ui import run,flatten
    source,_=root.read(path,512*1024)
    source=decode(source)
    need(type(source) is dict and type(source.get('components')) is list,'Expected editable HUD scene.')
    base=[];opt=[];cached={};previous=None;dirty=[]
    for idx,value in enumerate(values):
        doc=decode(encode(source))
        widgets=flatten(doc['components'])
        # flatten indexes actual mutable component dictionaries in the copy.
        targets=[item for item in widgets if type(item) is dict and item.get('id')==widget]
        need(len(targets)==1 and targets[0].get('type')=='progress','Expected a single progress widget.')
        node=targets[0]
        need(type(node.get('max')) in (int,float) and value<=node['max'],'Progress value exceeds its validated range.')
        node['value']=value
        js=Candidate(root,path,doc)
        original=run(js,path,'render')
        base.append(sha256(original).hexdigest())
        key=sha256(js.raw).hexdigest()
        if key not in cached:
            cached[key]=sha256(run(js,path,'render')).hexdigest()
        opt.append(cached[key])
        if previous!=key:
            dirty.append(idx)
        previous=key
    need(base==opt and len(set(base))>1 and len(cached)<len(values),'HUD cache did not exercise equivalent dirty and idle states.')
    return {'all_frame_html_equal':True,'baseline_compiles':len(values),'optimized_compiles':len(cached),
            'dirty_frames':dirty,'frame_hashes':opt,'scope':'validated standalone HTML build reuse, not browser FPS'}

def run(root,s):
    need(type(s) is dict and s.keys()=={'graph','particle_budget','protected_emitter','hud','widget','hud_values'}
         and all(type(s[x]) is str for x in ('graph','hud','protected_emitter','widget'))
         and type(s['particle_budget']) is int and type(s['hud_values']) is list and 2<=len(s['hud_values'])<=20
         and all(type(v) is int and 0<=v<=10000 for v in s['hud_values']),'Invalid effects comparison.')
    return {'schema':'mossrail.optimize-effects/v1',
            'particles':particles(root,s['graph'],s['particle_budget'],s['protected_emitter']),
            'hud':hud(root,s['hud'],s['widget'],s['hud_values'])}
