import argparse,json,subprocess,sys,tempfile,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_composition import measure,read,sha
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
game=ROOT/'demos/portable/ronda-neon-gerador';source=ROOT/'docs/evidence/studio-96-captures'
with tempfile.TemporaryDirectory() as t:
 w=Path(t);views=[]
 for tick in (0,178):
    dst=w/('runtime-'+str(tick))
    subprocess.run([str(ROOT/'build/engine'),'--project',str(game),'--input',str(game/'input.json'),'--frames',str(tick+1),
       '--out',str(dst),'--capture','1','--scale','1','--visual-frame',str(tick)],check=True,capture_output=True)
    r=json.loads((dst/'visual.json').read_text());loc=next(x['topmost_rect'] for x in r['entities'] if x['id']=='player')
    x,y,X,Y=loc;f=dst/'screenshot.png';views.append({'id':'state-'+str(tick),'state':str(tick),'path':str(f.relative_to(w)),
        'focus':[{'id':'player','region':[x,y,X-x,Y-y]}],'sha256':sha(f.read_bytes())})
 assert json.loads((w/'runtime-0/visual.json').read_text())['camera_offset']!=json.loads((w/'runtime-178/visual.json').read_text())['camera_offset']
 for mode in ['desk','landscape','portrait']:
    f=w/(mode+'.png');f.write_bytes((source/(mode+'-ready.png')).read_bytes());_,img=read(f);H,W=img.shape[:2]
    views.append({'id':mode,'state':'retained-interactive-panel','path':f.name,'sha256':sha(f.read_bytes()),
      'focus':[{'id':'panel-safe-area','region':[W//20,H//10,9*W//10,8*H//10]}]})
 j=w/'views.json';j.write_text(json.dumps({'views':views}));out=w/'proof.zip'
 subprocess.run([sys.executable,str(ROOT/'tools/mossrail_art_composition.py'),str(j),str(out)],check=True,capture_output=True)
 with zipfile.ZipFile(out) as z:
    r=json.loads(z.read('report.json'))['views'];assert len(r)==5 and len({v['aspect'] for v in r.values()})>=3
    assert all(not v['cropped_focus'] and abs(sum(v['mass_quadrants'])-1)<1e-9 for v in r.values())
 _,img=read(w/'portrait.png')
 cut=measure(img,{'focus':[{'id':'objective','region':[-4,10,8,20],'min_visible_fraction':.95}]})
 assert cut['cropped_focus']==['objective'] and cut['focus'][0]['visible_fraction']==.5
e={'section':175,'real_camera_states':[0,178],'real_viewport_aspects':[r[k]['aspect'] for k in ('desk','landscape','portrait')],
   'real_views':5,'cropped_control_visible_fraction':.5,'mass_is_local_proxy_not_art_rating':True}
a.evidence.write_text(json.dumps(e,indent=2)+'\n');print(e)
