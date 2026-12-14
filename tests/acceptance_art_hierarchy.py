import argparse,json,subprocess,sys,tempfile,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_hierarchy import hierarchy,read,sha
p=argparse.ArgumentParser();p.add_argument('--evidence',required=True,type=Path);a=p.parse_args()
base=ROOT/'docs/evidence'
sources={}
def compare(role,path,main,quiet):
    b,im=read(path)
    d={'asset':role,'expect':sha(b),'elements':[{'id':'signal','role':role,'region':main},{'id':'scenery','role':'scenery','region':quiet}],
       'weights':{'contrast':.70,'size':.02,'center':.03,'detail':.25},'priority_pairs':[{'important':'signal','subordinate':'scenery','min_margin':0}]}
    r=hierarchy(im,d);assert not r['priority_violations'] and r['elements'][0]['id']=='signal',(role,r)
    sources[role]={'sha256':sha(b),'score_margin':r['elements'][0]['score']-r['elements'][1]['score']}
    return d
compare('threat',base/'studio-89-captures/normal-10.png',[178,53,35,37],[230,92,35,37])
d=compare('hud',base/'studio-96-captures/desk-ready.png',[62,574,310,46],[890,688,310,46])
with tempfile.TemporaryDirectory() as t:
    w=Path(t);game=ROOT/'demos/portable/ronda-neon-gerador';out=w/'runtime'
    subprocess.run([str(ROOT/'build/engine'),'--project',str(game),'--input',str(game/'input.json'),
          '--frames','20','--scale','1','--out',str(out),'--capture','1'],check=True,capture_output=True)
    target=out/'screenshot.png';job=compare('objective',target,[240,45,7,18],[271,73,7,18])
    q=w/'job.json';q.write_text(json.dumps(job));z=w/'witness.zip'
    subprocess.run([sys.executable,str(ROOT/'tools/mossrail_art_hierarchy.py'),str(target),str(q),str(z)],check=True,capture_output=True)
    with zipfile.ZipFile(z) as f:assert json.loads(f.read('report.json'))['elements'][0]['id']=='signal'
    job['elements'][0]['region'],job['elements'][1]['region']=job['elements'][1]['region'],job['elements'][0]['region']
    assert hierarchy(read(target)[1],job)['priority_violations']
e={'section':174,'real_capture_sources':sources,'priority_inversion_control_detected':True,
   'scope':'measured roles on real captures, not an eye-tracking or human playtest'}
a.evidence.write_text(json.dumps(e,indent=2)+'\n');print(e)
