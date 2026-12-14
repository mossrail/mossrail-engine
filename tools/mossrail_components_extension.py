"""Data-only third-party component definitions; no code evaluation."""
from mossrail_components_common import key,require,bounded

LIMIT=1_000_000
def typed(v):
    return type(v) is bool or type(v) is int and -LIMIT<=v<=LIMIT or type(v) is str and len(v)<=128

def custom(defs,known):
    require(type(defs) is list and len(defs)<=24,'Too many custom component definitions.','MR_COMPONENT_DEFINITION')
    catalog={};handlers={}
    for row in defs:
        require(type(row) is dict and row.keys()=={'kind','initial','actions'} and key(row['kind']) and
                row['kind'].startswith('custom.') and row['kind'] not in known and row['kind'] not in catalog,
                'Custom kinds must be unique and use the custom.* namespace.','MR_COMPONENT_DEFINITION')
        k=row['kind'];initial=row['initial'];actions=row['actions']
        require(type(initial) is dict and 1<=len(initial)<=32 and all(key(n) and typed(v) for n,v in initial.items()) and
                type(actions) is dict and 1<=len(actions)<=24,
                'Custom prototypes require bounded scalar state and an action map.','MR_COMPONENT_DEFINITION')
        bounded(row)
        handlers[k]={}
        for name,rules in actions.items():
            require(key(name) and type(rules) is list and 1<=len(rules)<=16,
                    'Custom action has invalid fields or size.','MR_COMPONENT_DEFINITION')
            used=set();data_args=set()
            for spec in rules:
                require(type(spec) is dict and 'op' in spec and key(spec.get('field')) and spec['field'] in initial and spec['field'] not in used,
                        'Each rule must update a unique declared field.','MR_COMPONENT_DEFINITION')
                field=spec['field'];used.add(field);tag=spec['op']
                if tag=='toggle':
                    require(spec.keys()=={'op','field'} and type(initial[field]) is bool,
                            'Toggle requires a boolean field.','MR_COMPONENT_DEFINITION')
                    continue
                expected={'op','field','arg'}
                if tag=='add':expected|={'min','max'}
                if tag=='copy':expected|={'source_field'}
                require(tag in ('set','add','copy') and spec.keys()==expected and key(spec['arg']),
                        'Only bounded set, add, copy and toggle rules are supported.','MR_COMPONENT_DEFINITION')
                data_args.add(spec['arg'])
                if tag=='add':
                    a,b=spec['min'],spec['max']
                    require(type(initial[field]) is int and type(a) is int and type(b) is int and -LIMIT<=a<=initial[field]<=b<=LIMIT,
                            'Add requires a bounded integer field.','MR_COMPONENT_DEFINITION')
                if tag=='copy':require(key(spec['source_field']),'Invalid dependency source field.','MR_COMPONENT_DEFINITION')
            handlers[k][name]=fn(rules,initial,data_args)
        catalog[k]={'family':'custom','initial':initial,'actions':sorted(actions),'definition':actions}
    return catalog,handlers

def fn(rules,initial,args):
    def execute(s,values,c):
        require(type(values) is dict and values.keys()==args,'Custom command arguments do not match its rule.')
        for r in rules:
            f=r['field'];op=r['op']
            if op=='toggle':
                s[f]=not s[f];continue
            v=values[r['arg']]
            if op=='copy':v=c.get(v).get(r['source_field'])
            require(type(v) is type(initial[f]) and typed(v),'Custom field value does not match its declared scalar type.')
            if op=='add':
                v+=s[f];require(r['min']<=v<=r['max'],'Custom field exceeds rule bounds.')
            s[f]=v
        return s
    return execute
