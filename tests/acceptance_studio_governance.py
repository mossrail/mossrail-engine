"""Verify scoped project counts and refuse a stub carrying an unrelated pass."""
import argparse
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import Workspace,decode,encode,sha
from mossrail_studio_governance import report
PLAN=ROOT/'fixtures/studio-grade/governance'
def main():
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path);a=p.parse_args()
    raw=(PLAN/'workflow.json').read_bytes()
    cmd=[sys.executable,'tools/mossrail_studio_governance.py','--plan','fixtures/studio-grade/governance/workflow.json']
    d=decode(subprocess.run(cmd,cwd=ROOT,capture_output=True,check=True,timeout=12).stdout)
    assert d['plan_sha256']==sha(raw) and d['summary']=={'accepted':8,'pending':1,'blocked':0,'total':9}
    assert d['verified_refs']==24 and all(v['within'] for v in d['budgets'].values())
    assert d['milestones']['benchmark']['accepted']==0 and d['risks'][0]['severity']=='high'
    assert d['tasks'][-1]['id']=='cert-benchmark' and d['tasks'][-1]['state']=='pending'
    # Same pass receipt and matching test hash do not make an obvious stub complete.
    stub=decode(raw);path=PLAN/'stub-source.py'
    stub['tasks'][0]['trace']['source']={'path':str(path.relative_to(ROOT)),'sha256':sha(path.read_bytes())}
    with Workspace(ROOT,ROOT/'build/engine',read_only=True) as ws:
        b=report(ws,stub)
        assert b['tasks'][0]['state']=='blocked' and 'stub' in b['tasks'][0]['problems'][0]
        assert b['summary']['accepted']==0
        forged=decode(raw);forged['tasks'][0]['trace']['assertions'][0]['value']=999999
        assert report(ws,forged)['tasks'][0]['state']=='blocked'
        unapproved=decode(raw);unapproved['scope_changes']=[]
        try:report(ws,unapproved)
        except ValueError as e:assert 'mutation log' in str(e)
        else:raise AssertionError('Unapproved scope change passed.')
    if a.evidence:a.evidence.write_bytes(encode(d))
    sys.stdout.buffer.write(encode({'verified':True,'accepted_scoped_claims':8,'pending':1,'pinned_links':24,
                                   'stub_rejected':True,'unsupported_claim_rejected':True,'unapproved_scope_change_rejected':True}))
if __name__=='__main__':main()
