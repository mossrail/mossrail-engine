import argparse,json,math,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_anim3d_stream import unpack
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);p.add_argument('--ui',action='store_true');a=p.parse_args()
tool=ROOT/'tools/mossrail_creative_motion3d.py'
bvh="""HIERARCHY
ROOT Hip {
 OFFSET 0 0 0
 CHANNELS 6 Xposition Yposition Zposition Zrotation Xrotation Yrotation
 JOINT Foot {
  OFFSET 0 -1 0
  CHANNELS 3 Xposition Yposition Zrotation
  End Site { OFFSET 0 -1 0 }
 }
}
MOTION
Frames: 3
Frame Time: 0.5
0 0 0 0 0 0   0 0 0
0.5 0 0 0 0 0   -0.5 0 0
1 0 0 0 0 0   0 0 0
"""
with tempfile.TemporaryDirectory() as tmp:
    src=Path(tmp)/'walk.bvh';out=Path(tmp)/'capture.json'
    src.write_text(bvh)
    def cli(verb,i,o):subprocess.run([sys.executable,str(tool),verb,str(i),str(o)],check=True)
    cli('capture',src,out)
    walk=json.loads(out.read_text());walk.update(events=[[.25,'plant']],root='Hip')
    overlay={'bones':walk['bones'],'duration':1,'curves':{'Foot':{'rotation':[[0,[0,0,0,1]],[1,[0,0,1,0]]]},
       'Hip':{'translation':[[0,[0,0,0],[[0,0,0],[0,0,0]]],[1,[0,0,0],[[0,1,0],[0,0,0]]]]}}}
    names={'root':'Hip','foot':'Foot','tip':'Foot.end'}
    skeleton=[{'id':k,'parent':p,'offset':o} for k,p,o in [('root',None,[0,0,0]),('foot','root',[0,-2,0]),('tip','foot',[0,-1,0])]]
    for c in (walk,overlay):c.update(map=names,scale=1)
    scene={'bones':skeleton,'clips':{'walk':walk,'overlay':overlay},
           'dt':.05,'frames':41,'root':'root','strips':[{'clip':'walk','start':0,'end':2,'loop':True}],
           'mesh':{'vertices':[[0,0,0]],'weights':[{'root':1}],
              'drivers':[{'axis':0,'bone':'root','id':'shape','keys':[[0,[0]],[2,[1]]],'deltas':[[0,0,1]]}]}}
    def evaluate(scene,name):
        i=Path(tmp)/(name+'.json');o=Path(tmp)/(name+'-out.json')
        i.write_text(json.dumps(scene));cli('evaluate',i,o)
        return json.loads(o.read_text())
    result=evaluate(scene,'base'); frames=unpack(result['stream'])
    if a.ui: subprocess.run(['node',str(ROOT/'tests/acceptance_creative_motion_ui.cjs'),str(Path(tmp)/'base.json')],check=True)
    first=max(abs(f['world']['foot'][0][0]) for f in frames[:11]);second=max(abs(f['world']['foot'][0][0]-1) for f in frames[20:31])
    assert max(first,second)<1e-10
    assert all(abs(f['delta'][0]-.05)<1e-10 for f in frames[1:])
    assert [f['time'] for f in frames if f['events']]==[.25,1.25]
    assert frames[0]['world']['foot'][0]==[0,-2,0] and frames[10]['vertices']==[[.5,0,.25]]
    orig_bytes=len(json.dumps(frames,separators=(',',':'))); packed_bytes=len(json.dumps(result['stream'],separators=(',',':')))
    assert packed_bytes<orig_bytes*.55
    assert unpack(result['stream'],19,5)==frames[19:24] and len(result['graph'])==8
    scene['strips'].append({'clip':'overlay','start':0,'end':1,'weight':.5,'fade':.1})
    mix=unpack(evaluate(scene,'nla')['stream'])
    assert abs(mix[10]['local']['foot']['rotation'][2]-math.sin(math.pi/8))<1e-10
    assert abs(mix[10]['root'][1]-.1875)<1e-10
state={'section':136,'poses':len(frames),'stance_drift':max(first,second),'loop_delta_error':max(abs(f['delta'][0]-.05) for f in frames[1:]),
       'exact_stream_bytes':[orig_bytes,packed_bytes],'graph_editor_chromium':a.ui,'events':2,'BVH_bones':len(walk['bones']),'nla_bezier_slerp':True,'retarget_morph_driver':True}
a.evidence.write_text(json.dumps(state,indent=2)+'\n');print(state)
