"""Read-only dry-run of the real project permission guard, with data-only inputs."""
from hashlib import sha256
from mossrail_access_policy import AccessPolicy, AccessPolicyError
from mossrail_document import decode, encode, fail

def need(ok,msg):
    if not ok:fail('MR_GOVERNANCE_ACCESS',msg)

def run(root,spec):
    need(type(spec) is dict and spec.keys()=={'policy','cases'} and type(spec['policy']) is str
         and type(spec['cases']) is list and 1<=len(spec['cases'])<=64,
         'Expected an exact local policy-audit plan.')
    data,_=root.read(spec['policy'],128*1024)
    try:
        policy=AccessPolicy.from_document(decode(data))
    except AccessPolicyError as e:
        fail('MR_GOVERNANCE_ACCESS_POLICY',str(e))
    decisions=[]
    for row in spec['cases']:
        need(type(row) is dict and row.keys()=={'id','project','actor','method','params','write_session'}
             and type(row['id']) is str and 1<=len(row['id'])<=64 and row['id'].isascii()
             and type(row['write_session']) is bool,'Invalid typed policy check.')
        try:
            grant=policy.grant(row['method'],row['params'],project=row['project'],actor=row['actor'],
                              write_session=row['write_session'])
        except AccessPolicyError as e:
            decisions.append({'id':row['id'],'scope_allowed':False,'decision':e.code})
            continue
        require_approval=grant.writes and grant.destructive
        decisions.append({'id':row['id'],'scope_allowed':True,
                          'write_requested':grant.writes,'approval_required':require_approval,
                          'decision':'approval-required' if require_approval else 'scope-allows'})
    need(len(set(r['id'] for r in decisions))==len(decisions),'Duplicate policy case IDs.')
    return {'schema':'mossrail.governance-access/v1','policy_sha256':sha256(data).hexdigest(),
            'mode':'read-only-simulated-session-labels','executed_requests':0,
            'approvals_issued':0,'decisions':decisions,
            'receipt_sha256':sha256(encode(decisions)).hexdigest()}
