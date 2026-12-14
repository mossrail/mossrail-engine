"""End-to-end CLI, read/write safety, crash replay and MCP lifecycle."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
ENGINE=Path(sys.argv[1]).resolve()
SCENE='scenes/scene.json'
SAMPLE=ROOT/'demos/scene-visual/clareira.json'
def sha(raw):return hashlib.sha256(raw).hexdigest()
def req(id,method,params=None):
    result={'jsonrpc':'2.0','method':method}
    if id is not None:result['id']=id
    if params is not None:result['params']=params
    return result
def batch(cmd,requests):
    r=subprocess.run(cmd,input=b''.join(json.dumps(x).encode()+b'\n' for x in requests),
                     capture_output=True,check=True,timeout=20)
    assert not r.stderr,r.stderr
    return [json.loads(x) for x in r.stdout.splitlines()]

with tempfile.TemporaryDirectory() as tmp:
    w=Path(tmp)
    (w/'scenes').mkdir()
    scene=w/SCENE
    before=SAMPLE.read_bytes()
    scene.write_bytes(before)
    scene.chmod(0o640)
    cli=[str(ROOT/'mossrail'),'--workspace',tmp,'--engine',str(ENGINE)]
    def invoke(*args):
        return subprocess.run(cli+list(args),capture_output=True,timeout=20)
    def run(*args):
        p=invoke(*args)
        assert p.returncode==0,(p.stderr,args)
        return json.loads(p.stdout)
    def bad(*args,expected):
        r=invoke(*args)
        assert r.returncode!=0,r.stdout
        issue=json.loads(r.stderr)['diagnostics'][0]
        assert issue['code']==expected,(issue,expected)
        assert not r.stdout
        return issue
    def ops(obj):
        (w/'ops.json').write_text(json.dumps(obj),encoding='utf-8')

    cap=run('capabilities')
    assert 'mcp-stdio-2025-11-25' in cap['transport'] and not cap['model_required']
    info=run('inspect',SCENE)
    assert (info['revision'],info['nodes'],info['sprites'],info['animation_tracks'])==(sha(before),4,3,2)
    query=run('query',SCENE,'--has','sprite','--fields','id,world','--limit','2')
    assert query['total']==3 and query['next_offset']==2
    assert query['rows'][1]['id']=='Onça' and query['rows'][1]['world'][4]==137
    pg=run('query',SCENE,'--has','sprite','--fields','id','--offset','2','--expected-revision',sha(before))
    assert pg['rows']==[{'id':'Batedora'}] and pg['next_offset'] is None
    assert run('validate',SCENE)['valid']
    bad('query',SCENE,'--fields','asset_data',expected='MR_FIELDS')
    bad('query',SCENE,'--limit','-1',expected='MR_ARGUMENT')
    bad('inspect','../scene.json',expected='MR_PATH')
    bad('inspect','/tmp/scene.json',expected='MR_PATH')
    (w/'symlink').symlink_to(scene)
    bad('inspect','symlink',expected='MR_PATH')
    (w/'linkdir').symlink_to(w/'scenes',target_is_directory=True)
    bad('inspect','linkdir/scene.json',expected='MR_PATH')
    os.link(scene,w/'hard')
    bad('inspect','hard',expected='MR_PATH')
    (w/'hard').unlink()
    os.mkfifo(w/'fifo')
    bad('inspect','fifo',expected='MR_PATH')
    bad('inspect','.mossrail/internal.json',expected='MR_PATH')
    (w/'duplicates.json').write_bytes(b'{"version":1,"nodes":[],"nodes":[]}')
    bad('inspect','duplicates.json',expected='MR_JSON_DUPLICATE')

    ops([{'op':'rename','id':'Onça','new_id':'Onça adulta'},
         {'op':'add','id':'Marcador','parent':'Onça adulta','local':{'position':[4,5]}},
         {'op':'set_local','id':'Batedora','local':{'position':[320,172]}}])
    common=['scene','apply',SCENE,'--expected-revision',sha(before),'--ops','ops.json','--actor','qa-agent']
    plan=run(*common,'--dry-run')
    assert plan['changed'] and not (w/'.mossrail').exists() and scene.read_bytes()==before
    committed=run(*common)
    assert committed['after']==plan['after'] and committed['actor']=='qa-agent'
    assert scene.stat().st_mode&0o777==0o640
    assert len(run('scene','history',SCENE)['rows'])==1
    docs=json.loads(scene.read_bytes())
    assert 'Onça adulta' in docs['visual']['sprites'] and 'Onça adulta' in docs['visual']['motion']['tracks']
    assert run('query',SCENE,'--parent','Onça adulta','--fields','id,world')['rows'][0]['world'][4:]==[141.0,185.0]
    out=w/'render'
    subprocess.run([str(ENGINE),'scene-visual','render',str(scene),'--out',str(out),'--time-ms','700'],
                   check=True,capture_output=True,timeout=20)
    assert (out/'frame.png').read_bytes().startswith(b'\x89PNG')
    bad(*common,expected='MR_CONFLICT')
    n=committed['after']
    common2=['scene','apply',SCENE,'--expected-revision',n,'--ops','ops.json']
    ops([{'op':'reparent','id':'Clareira','parent':'Marcador'}])
    bad(*common2,expected='MR_SCENE_GRAPH')
    assert sha(scene.read_bytes())==n and run('scene','history',SCENE)['total']==1
    ops([{'op':'remove','id':'Onça adulta'}])
    bad(*common2,expected='MR_REQUIRE_CASCADE')
    ops([{'op':'rename','id':'Onça adulta','new_id':'Onça adulta'}])
    assert not run(*common2)['changed']
    reverted=run('scene','revert',SCENE,committed['transaction'],'--expected-revision',n)
    assert reverted['reverts']==committed['transaction'] and scene.read_bytes()==before

    # Native ECS export -> reviewed operations -> journaled scene -> native renderer.
    initial=json.loads(before)
    slot=next(i for i,node in enumerate(initial["nodes"]) if node["id"]=="Onça")
    handle={"slot":slot,"generation":1}
    task=w/"ecs-batch.json"
    imported=subprocess.run([str(ENGINE),"ecs","import-scene",str(scene)],capture_output=True,check=True,timeout=20)
    raw_world=json.loads(imported.stdout)
    assert raw_world["types"]["SceneNode"]["rows"][slot][1]["id"]=="Onça"
    (w/"authoring-ecs.json").write_bytes(imported.stdout)
    unchanged=run("scene","ecs-plan",SCENE,"--snapshot","authoring-ecs.json","--expected-revision",sha(before))
    assert unchanged["operations"]==[] and unchanged["after"]==sha(before)
    task.write_text(json.dumps({"version":1,"world":raw_world,"ops":[
        {"op":"set","entity":handle,"type":"Transform2D","data":{"x":173,"y":182,"sx":1,"sy":1,"rotation_degrees":0}},
        {"op":"resolve_transforms_2d"}
    ]}))
    output=subprocess.run([str(ENGINE),"ecs","apply",str(task)],capture_output=True,check=True,timeout=20)
    snapshot=json.loads(output.stdout)["world"]
    (w/"authoring-ecs.json").write_text(json.dumps(snapshot))
    args=("scene","ecs-plan",SCENE,"--snapshot","authoring-ecs.json","--expected-revision",sha(before))
    old_receipts=run("scene","history",SCENE)["total"]
    authored=run(*args)
    assert authored["changed"] and authored["operation_count"]==1 and authored["operations"][0]["id"]=="Onça"
    assert authored["operations"][0]["local"]["position"]==[173,182]
    assert scene.read_bytes()==before and run("scene","history",SCENE)["total"]==old_receipts
    params={"path":SCENE,"snapshot":"authoring-ecs.json","expected_revision":sha(before)}
    assert batch(cli+["rpc"],[req(100,"scene.ecs_plan",params)])[0]["result"]==authored
    init_ecs={"protocolVersion":"2025-11-25","clientInfo":{"name":"ecs-qa"},"capabilities":{}}
    assert batch(cli+["mcp"],[req(1,"initialize",init_ecs),req(None,"notifications/initialized"),
        req(2,"tools/call",{"name":"scene_ecs_plan","arguments":params})])[-1]["result"]["structuredContent"]==authored
    # Independent path prevents the scene journal fixtures below from changing.
    (w/"scenes"/"roundtrip.json").write_bytes(before)
    ops(authored["operations"])
    saved=run("scene","apply","scenes/roundtrip.json","--expected-revision",sha(before),"--ops","ops.json")
    assert saved["after"]==authored["after"]
    real=json.loads((w/"scenes"/"roundtrip.json").read_bytes())
    assert real["visual"]==initial["visual"]
    subprocess.run([str(ENGINE),"scene-visual","render",str(w/"scenes"/"roundtrip.json"),"--out",str(w/"render-ecs")],
        capture_output=True,check=True,timeout=20)
    assert (w/"render-ecs"/"frame.png").is_file()
    bad(*args[:-1],"0"*64,expected="MR_CONFLICT")
    snap_path=w/"authoring-ecs.json"
    stale={"slot":0,"generation":100}
    parent_rows=snapshot["types"]["Parent"]["rows"]
    row=next(pair for pair in parent_rows if pair[0]==slot)
    original_parent=row[1]
    row[1]=stale
    snap_path.write_text(json.dumps(snapshot))
    bad(*args,expected="MR_ECS_SNAPSHOT")
    row[1]=original_parent
    snapshot["types"]["SceneNode"]["rows"][slot][1]["id"]="not the same scene"
    snap_path.write_text(json.dumps(snapshot))
    bad(*args,expected="MR_ECS_TOPOLOGY")

    # Model a crash after atomic scene replacement but before the receipt becomes visible.
    folder=w/'.mossrail'/'scene-journal'/sha(SCENE.encode())
    receipt=folder/('r-'+reverted['transaction']+'.json')
    receipt.rename(folder/'pending.json')
    assert run('scene','history',SCENE)['pending']
    ops([{'op':'rename','id':'Onça','new_id':'Onça'}])
    common=['scene','apply',SCENE,'--expected-revision',sha(before),'--ops','ops.json']
    assert not run(*common)['changed']
    assert run('scene','history',SCENE)['total']==2 and not (folder/'pending.json').exists()

    # Model a crash before replacement. This cannot manufacture a committed edit.
    pending={'schema':1,'transaction':'1'.zfill(20)+'-'+'a'*16,'path':SCENE,
       'before':sha(before),'after':'0'*64,'operations':1,'actor':'qa','reverts':None}
    (folder/'pending.json').write_text(json.dumps(pending))
    (folder/('b-'+pending['transaction']+'.json')).write_bytes(before)
    assert not run(*common)['changed']
    assert not (folder/'pending.json').exists() and run('scene','history',SCENE)['total']==2

    ro_apply={'path':SCENE,'expected_revision':sha(before),'operations':[{'op':'add','id':'RPC probe'}]}
    responses=batch(cli+['rpc'],[req(1,'scene.apply',ro_apply),
                                 req(2,'scene.apply',{**ro_apply,'dry_run':True}),
                                 req(3,'scene.history',{'path':SCENE})])
    assert responses[0]['error']['data']['code']=='MR_PERMISSION'
    assert responses[1]['result']['changed'] and responses[2]['result']['total']==2
    assert scene.read_bytes()==before
    write_res=batch(cli+['rpc','--allow-write'],[req(None,'scene.apply',ro_apply),req(4,'scene.inspect',{'path':SCENE})])
    assert write_res[0]['result']['revision']==sha(before) and len(write_res)==1
    malformed=subprocess.run(cli+['rpc'],input=b'{\n'+json.dumps(req(5,'scene.inspect',{'path':SCENE})).encode()+b'\n',
                        capture_output=True,check=True,timeout=20)
    first,second=map(json.loads,malformed.stdout.splitlines())
    assert first['error']['code']==-32700 and second['result']['revision']==sha(before)

    init={'protocolVersion':'2025-11-25','clientInfo':{'name':'offline-qa','version':'1.0'},'capabilities':{}}
    def tool(id,name,arguments={}):return req(id,'tools/call',{'name':name,'arguments':arguments})
    mcp=[req(1,'tools/list'),req(2,'initialize',init),req(None,'notifications/initialized'),req(3,'tools/list'),
         tool(4,'scene_inspect',{'path':SCENE}),tool(5,'scene_plan',ro_apply),tool(6,'scene_apply',ro_apply)]
    reply=batch(cli+['mcp'],mcp)
    assert reply[0]['error']['code']==-32000 and reply[1]['result']['protocolVersion']=='2025-11-25'
    assert {'scene_inspect','scene_query','scene_plan'} <= {x['name'] for x in reply[2]['result']['tools']}
    assert not any(x['name']=='scene_apply' for x in reply[2]['result']['tools'])
    assert reply[3]['result']['structuredContent']['sprites']==3 and not reply[3]['result']['isError']
    assert reply[4]['result']['structuredContent']['dry_run'] and reply[5]['error']['code']==-32602
    assert scene.read_bytes()==before
    reply=batch(cli+['mcp','--allow-write'],[req(1,'initialize',init),req(None,'notifications/initialized'),
        tool(None,'scene_apply',ro_apply),tool(3,'scene_apply',ro_apply)])
    assert not reply[1]['result']['isError']
    assert json.loads(scene.read_bytes())['nodes'][-1]['id']=='RPC probe'

    # Two racing agents cannot both commit against the same revision.
    last=sha(scene.read_bytes())
    ops([{'op':'add','id':'concurrent'}])
    args=('scene','apply',SCENE,'--expected-revision',last,'--ops','ops.json')
    with ThreadPoolExecutor(2) as pool:
        attempts=list(pool.map(lambda _:invoke(*args),range(2)))
    assert sorted(p.returncode for p in attempts)==[0,3]
    assert sum(x['id']=='concurrent' for x in json.loads(scene.read_bytes())['nodes'])==1

print('Agent surface: native Clareira inspect, paginated query, atomic edit/revert, crash recovery, concurrency, RPC and MCP stdio verified')
