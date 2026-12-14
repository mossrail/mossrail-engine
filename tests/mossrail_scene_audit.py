"""Exercise the same bounded revision and diff through CLI, RPC and MCP."""
import fcntl
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

ROOT=Path(__file__).resolve().parents[1]
ENGINE=Path(sys.argv[1] if len(sys.argv)>1 else 'build/engine').resolve()
PATH='scene.json'

def sha(data):return hashlib.sha256(data).hexdigest()

def req(i,method,params):
    data={'jsonrpc':'2.0','method':method,'params':params}
    if i is not None:data['id']=i
    return data

with tempfile.TemporaryDirectory() as tmp:
    w=Path(tmp);file=w/PATH
    before=(ROOT/'demos/scene-visual/clareira.json').read_bytes()
    file.write_bytes(before)
    zero=sha(before)
    cli=[str(ROOT/'mossrail'),'--workspace',tmp,'--engine',str(ENGINE)]
    def run(*args,error=None):
        p=subprocess.run(cli+list(args),capture_output=True,timeout=20)
        if error:
            assert p.returncode and not p.stdout,p
            assert json.loads(p.stderr)['diagnostics'][0]['code']==error,p.stderr
            return
        assert p.returncode==0,p.stderr
        assert b'data:image' not in p.stdout
        return json.loads(p.stdout)
    def wire(mode,commands):
        p=subprocess.run(cli+[mode],input=b''.join(json.dumps(r).encode()+b'\n' for r in commands),
                         check=True,capture_output=True,timeout=20)
        assert not p.stderr and b'data:image' not in p.stdout
        return [json.loads(line)['result'] for line in p.stdout.splitlines()]
    def head():return sha(file.read_bytes())
    def apply(items):
        (w/'ops.json').write_text(json.dumps(items,ensure_ascii=False))
        return run('scene','apply',PATH,'--ops','ops.json','--expected-revision',head(),'--actor','ci-agent')
    def audit(*args,error=None):return run('scene','audit',PATH,'--expected-revision',head(),*args,error=error)
    def diff(base=zero,*args,error=None):return run('scene','diff',PATH,'--expected-revision',head(),
                                                 '--base-revision',base,*args,error=error)
    assert audit()['snapshots_verified']==0 and not (w/'.mossrail').exists()
    assert diff()['byte_identical'] and not diff()['rows']
    assert not run('scene','watch',PATH,'--after-revision',zero,'--timeout-ms','0')['changed']
    assert not run('scene','watch',PATH,'--after-revision',zero,'--timeout-ms','25')['changed']
    run('scene','watch',PATH,'--after-revision',zero,'--timeout-ms','5001',error='MR_ARGUMENT')
    def external_edit():
        time.sleep(.12)
        candidate=w/'replacement.json'
        candidate.write_bytes(before+b'\n')
        candidate.replace(file)
    writer=threading.Thread(target=external_edit)
    writer.start()
    observed=run('scene','watch',PATH,'--after-revision',zero,'--timeout-ms','3000')
    writer.join()
    assert observed['changed'] and observed['revision']==head()!=zero
    assert not (w/'.mossrail').exists()
    file.write_bytes(before)

    diff('f'*64,error='MR_REVISION_NOT_RETAINED')
    first=apply([
        {'op':'set_local','id':'Clareira','local':{'position':[11,5]}},
        {'op':'add','id':'Parede','parent':'Clareira','local':{'position':[30,0]}},
        {'op':'set_collider2d','id':'Parede','collider':{'box':[0,0,3,20],'layer':4,'mask':1}},
        {'op':'rename','id':'Batedora','new_id':'Batedora da clareira'}])
    old=head()
    report=diff()
    assert report['counts']=={'added':2,'removed':1,'changed':3},report
    assert report['journal_tip_matches'] and not report['byte_identical']
    assert 'node_order' in report['settings']
    row=next(r for r in report['rows'] if r['id']=='Onça')
    assert tuple(row['fields'])==('world',) and row['fields']['world']['after'][4:]==[148,185]
    wall=diff(zero,'--contains','parede','--fields','collider2d_world')
    assert wall['rows'][0]['fields']['collider2d_world']['after']['box']==[41,5,3,20]
    page=diff(zero,'--kind','added','--limit','1')
    assert page['next_offset']==1 and page['total']==2
    assert diff(zero,'--kind','added','--limit','1','--offset','1')['rows'][0]['id']=='Parede'
    a1=audit();assert a1['snapshots_verified']==1 and a1['tip_matches'] and a1['continuity_gap_count']==0
    query={'path':PATH,'base_revision':zero,'expected_revision':old}
    assert wire('rpc',[req(1,'scene.diff',query)])[0]==report
    init={'protocolVersion':'2025-11-25','clientInfo':{'name':'test','version':'1'},'capabilities':{}}
    calls=[req(1,'initialize',init),req(None,'notifications/initialized',{}),
           req(2,'tools/list',{}),req(3,'tools/call',{'name':'scene_diff','arguments':query})]
    result=wire('mcp',calls)
    assert result[-1]['structuredContent']==report
    assert next(t for t in result[1]['tools'] if t['name']=='scene_diff')['annotations']['readOnlyHint']
    journal=w/'.mossrail'/'scene-journal'/sha(PATH.encode())
    with (journal/'lock').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        audit(error='MR_BUSY')
        diff(error='MR_BUSY')
    # Append a revision made outside the Mossrail gate. It cannot be treated
    # as a verified continuous history even after a later valid edit.
    file.write_bytes(file.read_bytes()+b'\n')
    drift=head();ad=audit()
    assert ad['tip_revision']==old and not ad['tip_matches']
    assert not diff()['journal_tip_matches']
    second=apply([{'op':'set_local','id':'Parede','local':{'position':[34,0]}}])
    aa=audit()
    assert aa['continuity_gaps']==[{'previous':first['transaction'],'next':second['transaction']}]
    assert aa['snapshots_verified']==2 and aa['tip_matches']
    assert diff(drift)['counts']['changed']==1
    run('scene','revert',PATH,second['transaction'],'--expected-revision',head())
    assert head()==drift and audit()['snapshots_verified']==3
    run('scene','diff',PATH,'--expected-revision',old,'--base-revision',zero,error='MR_CONFLICT')
    # Precise distinction: byte-only change (formatting) is not semantic.
    diff(old,error='MR_REVISION_NOT_RETAINED')
    formatted=file.read_bytes()
    file.write_bytes(formatted+b'\n')
    assert diff(drift)['rows']==[] and not diff(drift)['byte_identical']
    file.write_bytes(formatted)
    pending=journal/'pending.json'
    pending.write_text('{}')
    assert audit()['pending']
    diff(error='MR_JOURNAL_PENDING')
    pending.unlink()
    snapshot=journal/('b-'+first['transaction']+'.json')
    snapshot.write_bytes(before+b'\n')
    audit(error='MR_JOURNAL')
    diff(error='MR_JOURNAL')
    snapshot.write_bytes(before)
    assert audit()['snapshots_verified']==3
    assert head()==drift
print('Scene diff/audit: ACL read-only surfaces, paged media-free semantic diff, locks, drift, revert chain and corruption detection')
