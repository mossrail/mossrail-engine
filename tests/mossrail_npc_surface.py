"""Test the same GOAP planner over CLI, JSON-RPC and the MCP read-only surface."""
import json
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]

def request(i,m,p):
    out={'jsonrpc':'2.0','method':m,'params':p}
    if i is not None:out['id']=i
    return out

d={'version':1,'facts':['outside','inside'],'actions':[
    {'id':'cross','cost':3,'requires':{'outside':True},'effects':{'outside':False,'inside':True}}]}
q={'domain':d,'initial':{'outside':True},'goal':{'inside':True}}
a={'domain':d,'world':{'outside':True},'action':'cross'}
with tempfile.TemporaryDirectory() as folder:
    path=Path(folder)
    cli=[str(ROOT/'mossrail'),'--workspace',folder]
    def run(*args):
        return json.loads(subprocess.check_output(cli+list(args),timeout=10))
    def recv(mode,seq):
        p=subprocess.run(cli+[mode],input=b''.join(json.dumps(x).encode()+b'\n' for x in seq),capture_output=True,timeout=10,check=True)
        assert not p.stderr
        return [json.loads(line) for line in p.stdout.splitlines()]
    (path/'q.json').write_text(json.dumps(q))
    (path/'a.json').write_text(json.dumps(a))
    plan=run('npc','plan','q.json')
    assert plan['status']=='ok' and plan['actions']==['cross'] and plan['cost']==3
    applied=run('npc','apply-action','a.json')
    assert applied['final']==plan['final']
    r=recv('rpc',[request(1,'npc.plan',{'request':q}),
                  request(2,'npc.apply_action',{'request':a}),
                  request(3,'npc.apply_action',{'request':{**a,'world':{'outside':False}}})])
    assert r[0]['result']==plan and r[1]['result']==applied
    assert 'GOAP_PRECONDITION' in json.dumps(r[2]['error'])
    init={'protocolVersion':'2025-11-25','clientInfo':{'name':'test','version':'1'},'capabilities':{}}
    m=recv('mcp',[request(1,'initialize',init),request(None,'notifications/initialized',{}),
         request(2,'tools/list',{}),request(3,'tools/call',{'name':'npc_plan','arguments':{'request':q}})])
    assert next(t for t in m[1]['result']['tools'] if t['name']=='npc_plan')['annotations']['readOnlyHint']
    assert m[2]['result']['structuredContent']==plan
    assert sorted(p.name for p in path.iterdir())==['a.json','q.json']
print('NPC surface: CLI/JSON-RPC/MCP exact plans and effects, typed stale precondition, no writes')
