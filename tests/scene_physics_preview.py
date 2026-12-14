"""Revisioned collider authoring, native physics, transports and optional real editor."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
ENGINE=Path(sys.argv[1] if len(sys.argv)>1 else 'build/engine').resolve()
PROBE={'box':[100,177,5,4],'velocity':[600,0],'ticks':12}

def request(i,method,params):
    msg={'jsonrpc':'2.0','method':method,'params':params}
    if i is not None:msg['id']=i
    return msg

def tool(i,name,args):
    return request(i,'tools/call',{'name':name,'arguments':args})

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()

with tempfile.TemporaryDirectory() as d:
    w=Path(d)
    path=w/'clareira.json'
    pristine=(ROOT/'demos/scene-visual/clareira.json').read_bytes()
    path.write_bytes(pristine)
    (w/'probe.json').write_text(json.dumps(PROBE))
    cli=[str(ROOT/'mossrail'),'--workspace',d,'--engine',str(ENGINE)]
    def run(*args, error=None):
        p=subprocess.run(cli+list(args),capture_output=True,timeout=15)
        if error:
            assert p.returncode!=0 and not p.stdout,args
            assert json.loads(p.stderr)['diagnostics'][0]['code']==error,p.stderr
            return
        assert p.returncode==0,p.stderr
        return json.loads(p.stdout)
    def wire(protocol,reqs):
        response=subprocess.check_output(cli+[protocol],input=b''.join(json.dumps(x).encode()+b'\n' for x in reqs),timeout=15)
        return [json.loads(line)['result'] for line in response.splitlines()]
    def preview(rev,file=path):
        return run('scene','physics-preview',file.name,'--probe','probe.json','--expected-revision',rev)
    def ops(data):
        (w/'ops.json').write_text(json.dumps(data,ensure_ascii=False))
    start=digest(path)
    baseline=preview(start)
    assert baseline['samples'][-1]['box'][0]==220
    assert not any(f['contacts'] for f in baseline['samples'])
    common=('scene','apply',path.name,'--expected-revision',start,'--ops','ops.json')
    ops([{'op':'set_collider2d','id':'Onça','collider':{'box':[0,-10,16,25],'mask':1}}])
    plan=run(*common,'--dry-run')
    assert plan['changed'] and digest(path)==start and not (w/'.mossrail').exists()
    edit=run(*common)
    rev=digest(path)
    assert edit['after']==plan['after']==rev and rev!=start
    assert run('inspect',path.name)['colliders2d']==1
    query=run('query',path.name,'--has','collider2d','--fields','id,collider2d,collider2d_world')
    assert query['rows']==[{'id':'Onça','collider2d':{'box':[0,-10,16,25],'mask':1},
                             'collider2d_world':{'box':[137,170,16,25],'layer':1,'mask':1}}],query
    hit=preview(rev)
    assert hit['collider_ids']==[{'physics_id':2,'node':'Onça'}]
    first=next(f for f in hit['samples'] if f['contacts'])
    assert first['tick']==4 and first['box'][0]==132 and first['velocity']==[0,0],first
    assert hit['samples'][-1]['box'][0]==132
    assert hit==preview(rev)
    run('scene','physics-preview',path.name,'--probe','probe.json','--expected-revision',start,error='MR_CONFLICT')
    args={'path':path.name,'expected_revision':rev,'probe':PROBE}
    assert wire('rpc',[request(1,'scene.physics_preview',args)])[0]==hit
    init={'protocolVersion':'2025-11-25','clientInfo':{'name':'physics-test','version':'1'},'capabilities':{}}
    results=wire('mcp',[request(1,'initialize',init),request(None,'notifications/initialized',{}),
        request(2,'tools/list',{}),tool(3,'scene_physics_preview',args)])
    spec=next(t for t in results[1]['tools'] if t['name']=='scene_physics_preview')
    assert spec['annotations']['readOnlyHint']
    assert results[2]['structuredContent']==hit and not results[2]['isError']
    ghost=wire('rpc',[request(1,'scene.physics_preview',{**args,'probe':{**PROBE,'mask':0}})])[0]
    assert ghost['samples']==baseline['samples']
    assert digest(path)==rev

    for invalid in ({'box':[0,0,0,10]},{'box':[0,0,2,3],'layer':0},{'box':[0,0,2,3],'mask':4294967296},
                    {'box':[0,0,2,3],'layer':1.0},{'box':[0,0,2,3],'mask':True}):
        ops([{'op':'set_collider2d','id':'Onça','collider':invalid}])
        run('scene','apply',path.name,'--expected-revision',rev,'--ops','ops.json','--dry-run',error='MR_SCENE_GRAPH')
        assert digest(path)==rev
    ops([{'op':'set_local','id':'Clareira','local':{'scale':[0,1]}}])
    run('scene','apply',path.name,'--expected-revision',rev,'--ops','ops.json','--dry-run',error='MR_SCENE_GRAPH')
    ops([{'op':'set_collider2d','id':'Onça','collider':None}])
    cleared=run('scene','apply',path.name,'--expected-revision',rev,'--ops','ops.json','--dry-run')
    assert cleared['changed'] and digest(path)==rev

    if '--browser' in sys.argv:
        output=w/'editor-export.json'
        subprocess.run(['node',str(ROOT/'tests/scene_physics_preview_browser.cjs'),str(path),str(output)],
                       check=True,timeout=60)
        for output in (output,w/'editor-export-landscape.json'):
            review=run('query',output.name,'--has','collider2d','--fields','id,collider2d,collider2d_world')
            assert review['rows'][0]['collider2d_world']['box']==[164,170,20,25]
            assert review['rows'][0]['collider2d']=={'box':[4,-10,20,25],'mask':3,'layer':4}
            replay=preview(digest(output),output)
            new_contact=next(f for f in replay['samples'] if f['contacts'])
            assert new_contact['tick']==6 and new_contact['box'][0]==159
        assert digest(path)==rev   # Export is a different file; no implicit writes.
        # The actual C++ player loop can consume the edited scene file
        # itself; this is independent from the isolated rigid probe.
        project=w/'play'
        shutil.copytree(ROOT/'demos/portable/ronda-neon',project)
        shutil.copyfile(w/'editor-export.json',project/'colliders.json')
        manifest=project/'project.json'
        config=json.loads(manifest.read_text())
        config['map']=['0'*24 for _ in range(16)]
        config['actors']=[]
        config['player']['at']=[100,180]
        config['collision_scene']='colliders.json'
        manifest.write_text(json.dumps(config))
        inputs=w/'lateral.json'
        inputs.write_text(json.dumps({'events':[{'frame':0,'keys':['right']}]}))
        result=w/'gameplay'
        subprocess.run([str(ENGINE),'--project',str(project),'--headless','1','--frames','60',
                        '--input',str(inputs),'--out',str(result)],capture_output=True,check=True,timeout=30)
        gameplay=json.loads((result/'telemetry.json').read_text())['frames']
        assert any(c['other']=='Onça' for f in gameplay for c in f['collisions'])
        final=gameplay[-1]['entities'][0]['aabb']
        assert abs(final[0]+final[2]-164)<0.00001


    run('scene','revert',path.name,edit['transaction'],'--expected-revision',rev)
    assert path.read_bytes()==pristine and preview(start)==baseline
    print('Scene collider: native 12-tick replay, exact dry-run/undo, layer filtering, same CLI/RPC/MCP result'+
          (', Chromium desktop + landscape touch emulation with import/inspector-transform/export' if '--browser' in sys.argv else ''))
