import argparse,base64,json,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_creative_api import SDK
from mossrail_document import Fault
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);p.add_argument('--ui',action='store_true');a=p.parse_args()
with tempfile.TemporaryDirectory() as t:
    tmp=Path(t);api=SDK(tmp/'store')
    def op(n,**args):return {'op':n,**args}
    first={'expect':None,'operations':[op('create-layer',id='actor',size=[12,14]),op('region',id='actor',box=[2,4,3,4],rgba=[10,60,150,255]),
        op('create-mesh',id='sword',vertices={'a':[0,0,0],'b':[1,0,0],'c':[0,1,0]},faces=[['a','b','c']]),
        op('create-rig',id='actor-rig',bones=[{'id':'root','offset':[0,0,0]},{'id':'arm','parent':'root','offset':[1,0,0]}]),
        op('create-frame',id='idle',layer='actor',ms=60)],'preview':'actor'}
    dry=api.transaction(dict(first,dry_run=True));assert list((tmp/'store/blobs').iterdir())==[] and api.revision()[0] is None
    committed=api.transaction(first);A=committed['revision'];assert A==dry['revision'] and committed['diff']==dry['diff']
    second={'expect':A,'operations':[op('pixel',id='actor',xy=[1,2],rgba=[239,120,92,255]),
       op('vertex',id='sword',vertex='a',position=[.25,.25,0]),op('layer',id='actor',name='Actor',visible=True,opacity=.9),
       op('bone',id='actor-rig',bone='root',rotation=[0,0,2**-.5,2**-.5]),op('frame',id='idle',layer='actor',ms=120)],'preview':'actor'}
    source=tmp/'batch.json';source.write_text(json.dumps(second))
    tool=[sys.executable,str(ROOT/'tools/mossrail_creative_api.py'),str(api.store.root)]
    result=json.loads(subprocess.check_output([*tool,'batch',str(source)]));B=result['revision']
    assert api.query('meshes','sword',[.1,.1,-.1,.5,.5,.1])['ids']==['a']
    assert api.query('rigs','actor-rig',[-.1,.9,-.1,.1,1.1,.1])['ids']==['arm']
    assert api.query('layers','actor',[0,0,12,14])['opaque']==13
    assert api.revision()[1]['sections']['cels']['idle']['metadata']['duration_ms']==120
    conflict=subprocess.run([*tool,'batch',str(source)],capture_output=True,text=True)
    assert json.loads(conflict.stdout)['error']['code']=='MOSS_ART_CONFLICT' and conflict.returncode==2
    bad=dict(second,expect=B,operations=[op('pixel',id='actor',xy=[5,2],rgba=[1,1,1,255]),op('vertex',id='sword',vertex='missing',position=[0,0,0])])
    try:api.transaction(bad)
    except Fault as e:assert e.data['code']=='MOSS_ART_INVALID'
    else:raise AssertionError('batch ran partially')
    assert api.revision()[0]==B and api.query('layers','actor',[0,0,12,14])['opaque']==13
    view=tmp/'workbench.json';view.write_text(json.dumps(result['preview']['workbench']))
    if a.ui:subprocess.run(['node',str(ROOT/'tests/acceptance_creative_api_ui.cjs'),str(view)],check=True)
    assert api.rollback(B)==A and api.query('layers','actor',[0,0,12,14])['opaque']==12
    r={'section':147,'stable_id_edits':10,'workbench_rgba_parity':a.ui,'atomic_failed_batch':True,'conflict':True,'rollback':A,'dry_run_no_blobs':True}
a.evidence.write_text(json.dumps(r,indent=2)+'\n');print(r)
