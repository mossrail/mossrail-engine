"""Optional game components composed as deterministic atomic transactions."""
from copy import deepcopy
from hashlib import sha256
import importlib
from pathlib import Path

from mossrail_components_common import bounded,canonical,digest,key,require,REV
from mossrail_document import Fault,decode,encode

MODULES=('progression','resources','actors','environment','save')
MAX_TICK=1_000_000
PLAN='mossrail.component-plan/v1'

def registry(defs=None):
    catalog={};handlers={};profiles={}
    for suffix in MODULES:
        module=importlib.import_module('mossrail_components_'+suffix)
        profiles[suffix]=sha256(Path(module.__file__).read_bytes()).hexdigest()
        for k,(initial,actions) in module.COMPONENTS.items():
            require(key(k) and k not in catalog and type(initial) is dict and bool(actions),
                    'Shipped component catalog conflicts.','MR_COMPONENT_CATALOG')
            catalog[k]={'family':suffix,'initial':initial,'actions':sorted(actions)}
            handlers[k]=actions
    from mossrail_components_extension import custom
    optional,extra=custom([] if defs is None else defs,catalog)
    catalog.update(optional);handlers.update(extra)
    for stem in ('mossrail_components','mossrail_components_common','mossrail_components_extension','mossrail_components_native','mossrail_components_transport'):
        profiles[stem]=sha256(Path(__file__).with_name(stem+'.py').read_bytes()).hexdigest()
    catalog={k:catalog[k] for k in sorted(catalog)}
    doc={'schema':'mossrail.component-catalog/v1','module_sha256':profiles,'components':catalog}
    return doc,handlers

def build_instances(rows,catalog):
    require(type(rows) is list and 0<=len(rows)<=128,'Expected bounded component instance list.','MR_COMPONENT_PLAN')
    out={}
    for r in rows:
        require(type(r) is dict and {'id','kind'}<=r.keys()<={'id','kind','needs'} and key(r['id']) and
                key(r['kind']) and r['kind'] in catalog and r['id'] not in out,
                'Missing, unknown or duplicate component ID/type.','MR_COMPONENT_PLAN')
        needs=r.get('needs',[])
        require(type(needs) is list and len(needs)<=24 and all(map(key,needs)) and len(set(needs))==len(needs),
                'Expected unique bounded dependency IDs.','MR_COMPONENT_PLAN')
        out[r['id']]={'kind':r['kind'],'needs':sorted(needs),'state':deepcopy(catalog[r['kind']]['initial'])}
    # Cyclic dependency declarations are intentional for peer duplex state; they
    # never recurse, because context reads only the copied state of another ID.
    for k,r in out.items():
        require(all(x in out and x!=k for x in r['needs']),'Missing or self dependency.','MR_COMPONENT_PLAN')
    return dict(sorted(out.items()))

def validate_ops(transactions,instances):
    require(type(transactions) is list and len(transactions)<=256,'Too many component transactions.','MR_COMPONENT_PLAN')
    total=0
    for tr in transactions:
        require(type(tr) is dict and 'ops' in tr and tr.keys()<={'ops','expect_revision'} and
                type(tr['ops']) is list and 1<=len(tr['ops'])<=32,
                'Expected bounded transaction operations.','MR_COMPONENT_PLAN')
        rev=tr.get('expect_revision')
        require(rev is None or type(rev) is str and REV.fullmatch(rev),'Invalid revision pin.','MR_COMPONENT_PLAN')
        total+=len(tr['ops'])
        require(total<=2048,'Too many operations in plan.','MR_COMPONENT_PLAN')
        for op in tr['ops']:
            require(type(op) is dict and op.keys()=={'id','action','args'} and key(op['id']) and
                    op['id'] in instances and key(op['action']) and type(op['args']) is dict,
                    'Invalid component operation.','MR_COMPONENT_PLAN')
            bounded(op['args'],budget=12000)

class Context:
    __slots__=('tick','_allowed','_instances')
    def __init__(self,tick,allowed,instances):
        self.tick=tick;self._allowed=frozenset(allowed);self._instances=instances
    def get(self,id):
        require(key(id) and id in self._allowed,'Component dependency is not declared.','MR_COMPONENT_DEPENDENCY')
        return deepcopy(self._instances[id]['state'])

def apply(state,transaction,handlers,local_transport=False):
    revision=digest(state);new=deepcopy(state);n=state['tick']+1
    receipt={'tick_before':state['tick'],'tick_after':state['tick'],'revision_before':revision,
             'revision_after':revision,'ops':0,'ok':False}
    op_index=0;traffic=[]
    try:
        require(transaction.get('expect_revision') in (None,revision),'Component revision is stale.','MR_COMPONENT_STALE')
        require(n<=MAX_TICK,'Maximum runtime tick exceeded.','MR_COMPONENT_LIMIT')
        new['tick']=n
        for op_index,op in enumerate(transaction['ops']):
            r=new['instances'][op['id']]
            action=handlers[r['kind']].get(op['action'])
            require(action is not None,'Action not registered for component kind.','MR_COMPONENT_UNKNOWN_ACTION')
            ctx=Context(n,r['needs'],new['instances'])
            params=deepcopy(op['args'])
            if local_transport and r['kind']=='multiplayer' and op['action']=='receive' and 'source' in params:
                require(params.keys()=={'source','peer'},'Unexpected peer source frame fields.','MR_COMPONENT_TRANSPORT')
                source=params.pop('source');frame=ctx.get(source).get('last_frame')
                require(type(frame) is dict,'Declared peer source has no outgoing receipt.','MR_COMPONENT_TRANSPORT')
                from mossrail_components_transport import exchange
                params['frame'],volume=exchange(frame)
                traffic.append({'source':source,'receiver':op['id'],'bytes':volume})
            r['state']=action(deepcopy(r['state']),params,ctx)
            require(type(r['state']) is dict,'Component must return a dictionary.','MR_COMPONENT_CATALOG')
            bounded(r['state'],budget=16000)
            require(len(canonical(r['state']))<=128*1024,'Component state exceeds byte budget.','MR_COMPONENT_LIMIT')
        bounded(new)
        require(len(canonical(new))<=1024*1024,'Checkpoint exceeds byte budget.','MR_COMPONENT_LIMIT')
    except Fault as exc:
        return state,{**receipt,'operation_index':op_index,'diagnostic':exc.data}
    except (KeyError,TypeError,AttributeError,IndexError,ValueError,OverflowError,ZeroDivisionError):
        return state,{**receipt,'operation_index':op_index,'diagnostic':{'code':'MR_COMPONENT_INVALID_STATE',
                      'message':'Component data does not match its declared contract.','severity':'error'}}
    return new,{**receipt,'tick_after':n,'revision_after':digest(new),'ok':True,'ops':len(transaction['ops']),**({'transport':traffic} if traffic else {})}

def restore_state(checkpoint_data,expected_hash,instances):
    from mossrail_components_save import restore
    s=restore(checkpoint_data,expected_hash)
    require(type(s) is dict and s.keys()=={'instances','tick','catalog_sha256'} and
            s['catalog_sha256']==expected_hash and type(s['tick']) is int and 0<=s['tick']<=MAX_TICK and
            type(s['instances']) is dict and s['instances'].keys()==instances.keys(),
            'Checkpoint belongs to a different composition.','MR_COMPONENT_RESTORE')
    for k,v in s['instances'].items():
        base=instances[k]
        require(type(v) is dict and v.keys()=={'kind','needs','state'} and v['kind']==base['kind'] and
                v['needs']==base['needs'] and type(v['state']) is dict and v['state'].keys()==base['state'].keys(),
                'Checkpoint component shape or dependency graph is invalid.','MR_COMPONENT_RESTORE')
    bounded(s)
    return s

def run(w,sub,plan=None,restore_file=None,format='json',native_check=False,local_transport=False):
    if plan is None:
        d={}
    else:d=decode(w.read(plan,512*1024)[0])
    require(type(d) is dict,'Expected a component document.','MR_COMPONENT_PLAN')
    catalog,handlers=registry(d.get('definitions'));ch=digest(catalog)
    if sub=='catalog':return encode({**catalog,'sha256':ch})
    require(type(d) is dict and {'schema','instances','transactions'}<=d.keys()<={'schema','instances','transactions','native','definitions'} and
            d['schema']==PLAN,'Invalid component plan schema.','MR_COMPONENT_PLAN')
    instances=build_instances(d['instances'],catalog['components'])
    state={'instances':instances,'catalog_sha256':ch,'tick':0}
    if restore_file: state=restore_state(decode(w.read(restore_file,2*1024*1024)[0]),ch,instances)
    transactions=d['transactions'];validate_ops(transactions,instances)
    runtime=None
    if native_check:
        from mossrail_components_native import bind
        runtime,generated=bind(w.engine,d.get('native'),instances)
        transactions=transactions+generated
        validate_ops(transactions,instances)
    else:
        require('native' not in d,'Explicit --native-check is required for a native binding.','MR_COMPONENT_NATIVE')
    out=[]
    for tr in transactions:
        state,row=apply(state,tr,handlers,local_transport);out.append(row)
    from mossrail_components_save import checkpoint
    saved=checkpoint(state)
    if format=='checkpoint':return encode(saved)
    report={'schema':'mossrail.component-report/v1','catalog_sha256':ch,'tick':state['tick'],'revision':digest(state),
            'instances':state['instances'],'transactions':out,'checkpoint':saved}
    if runtime is not None:report['native']=runtime
    require(len(canonical(report))<=4*1024*1024,'Component report exceeds output budget.','MR_COMPONENT_LIMIT')
    return encode(report)
