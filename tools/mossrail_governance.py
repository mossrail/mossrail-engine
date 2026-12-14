"""Inspectable defensive governance checks; never applies reviewed operations."""
from hashlib import sha256
import importlib
from mossrail_document import decode,fail
from mossrail_collab_git import ReviewError

PARTS=('access','import','storage','limits','concurrency','recovery','attestation')
SCHEMA='mossrail.governance-plan/v1'

def need(ok,msg):
    if not ok:fail('MR_GOVERNANCE_PLAN',msg)

def run(root,plan,part=None):
    raw,_=root.read(plan,512*1024)
    spec=decode(raw)
    need(type(spec) is dict and spec.keys()=={'schema','checks'} and spec['schema']==SCHEMA
         and type(spec['checks']) is dict and 1<=len(spec['checks'])<=len(PARTS)
         and set(spec['checks'])<=set(PARTS),'Expected a typed defensive review plan.')
    parts=spec['checks']
    need(part is None or type(part) is str and part in parts,'Requested governance check is absent.')
    output={}
    for k in PARTS:
        if k not in parts or part is not None and k!=part:
            continue
        opts=parts[k]
        need(type(opts) is dict,'Governance inputs are local data only.')
        try:
            output[k]=importlib.import_module('mossrail_governance_'+k).run(root.path if k=='attestation' else root,opts)
        except ReviewError as exc:
            fail(exc.code,str(exc))
    return {'schema':'mossrail.governance-report/v1','plan_sha256':sha256(raw).hexdigest(),
            'scope':'read-only-defensive-evidence','checks':output}
