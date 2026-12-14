"""Inert component data, bounded JSON and typed transition errors."""
import hashlib,json,re
from mossrail_document import Fault

IDENT=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}\Z')
REV=re.compile(r'[a-f0-9]{64}\Z')
def require(ok,message,code='MR_COMPONENT_ACTION'):
    if not ok: raise Fault(code,message)

def canonical(obj):
    return json.dumps(obj,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')

def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()

def key(value):
    return type(value) is str and IDENT.fullmatch(value) is not None

def bounded(value,*,budget=60000,depth=18):
    """Reject dynamic types, pathological nesting, huge maps and invalid text."""
    left=budget
    def check(v,d):
        nonlocal left
        left-=1
        require(left>=0 and d<=depth,'Component value exceeds its complexity budget.','MR_COMPONENT_LIMIT')
        t=type(v)
        if t is str:
            require(len(v)<=4096 and not any(0xd800<=ord(c)<=0xdfff for c in v),'Invalid component string.','MR_COMPONENT_LIMIT')
        elif t is int:
            require(-2**53+1<=v<=2**53-1,'Component integer would lose precision.','MR_COMPONENT_LIMIT')
        elif t is bool or v is None: pass
        elif t is list:
            require(len(v)<=2048,'Component list exceeds limit.','MR_COMPONENT_LIMIT')
            for item in v:check(item,d+1)
        elif t is dict:
            require(len(v)<=2048 and all(type(k) is str and len(k)<=64 for k in v),'Component map exceeds limit.','MR_COMPONENT_LIMIT')
            for k,item in v.items():check(k,d+1);check(item,d+1)
        else:require(False,'Component values must be deterministic JSON without floating-point state.','MR_COMPONENT_LIMIT')
    check(value,0)
