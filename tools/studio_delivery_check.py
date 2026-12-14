"""Reject incomplete, untraceable or altered Studio deliverables."""
import argparse,copy,hashlib,json,os,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
INDEX='docs/MOSS-STUDIO-DELIVERY-INDEX.json'
LEDGER='docs/STUDIO-GRADE-LEDGER.json'
def require(c,s):
    if not c:raise ValueError(s)
def local(root,name):
    p=Path(name); require(not p.is_absolute() and '..' not in p.parts,'invalid source path')
    q=root/p
    require(q.is_file() and not q.is_symlink() and q.resolve().is_relative_to(root.resolve()) and q.stat().st_size,'missing proof: '+name)
    return q
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(p):return json.loads(p.read_text())
def audit(root,idx,ledger,final):
    require(idx['schema']=='mossrail.studio-delivery/v1','invalid delivery index')
    ids=set(range(76,154));rows={int(k):v for k,v in idx['chapters'].items()}
    chapters={r['section']:r for r in ledger['chapters']}
    require(rows.keys()==chapters.keys()==ids,'delivery chapter count')
    phases={r['id']:r for r in idx['phases']};assigned=[]
    require(len(phases)==len(idx['phases']),'duplicated phase ID')
    checked=set();visiting=set()
    def step(k):
        if k in checked:return
        require(k in phases and k not in visiting,'dependency cycle or missing phase')
        visiting.add(k)
        for a in phases[k]['after']:step(a)
        visiting.remove(k);checked.add(k);assigned.extend(phases[k]['chapters'])
    for k in phases:step(k)
    require(len(assigned)==78 and set(assigned)==ids,'missing or repeated roadmap chapter')
    total=0;images=0
    for i,r in rows.items():
        c=chapters[i];ops={q['id']:q for q in r['operations']};spec={q['id']:q for q in c['requirements']}
        require(ops.keys()==spec.keys() and len(ops)==len(r['operations']),'operation missing: '+str(i))
        require(isinstance(r['criterion'],str) and len(r['criterion'])>15,'acceptance criterion missing')
        for k in ('api','test','documentation'):local(root,r[k])
        for p in r['reference_images']:
            q=local(root,p);require(q.suffix.lower() in ('.png','.jpg','.webp'),'invalid visual proof file');images+=1
        if i<153 or final:
            require(c['status']=='complete','pending chapter: '+str(i))
            proof=local(root,r['evidence'])
            require(isinstance(load(proof),dict),'invalid receipt '+str(i))
            if i<153:require(sha(proof)==r['evidence_sha256'],'receipt digest differs: '+str(i))
        for k,v in spec.items():
            o=ops[k]
            require(o['scope']==v['title'] and o['acceptance']==r['criterion'],'operation scope drift: '+k)
            if i<153 or final:require(v['status']=='validated' and v['evidence']==r['evidence'],'unvalidated '+k)
            total+=1
    require(total==ledger['requirements_total']==593,'incomplete requirements')
    require(local(root,'LICENSE').read_text().startswith('MIT License'),'missing first-party notice')
    guide=local(root,'AGENTS.md').read_text()
    require('MOSS-STUDIO-DELIVERY.md' in guide and 'geração de imagens' in guide,'missing agent guide')
    require(sha(local(root,'fixtures/studio-grade/unified-editor/user-reference.png'))==
       'dab3b9baaa003e2590a9cf94fe2374e40195dcfa945adc86506db240eb52e03e','user interface reference changed')
    return {'section':153,'chapters_indexed':78,'requirements_indexed':total,'visual_reference_files':images,'roadmap_phases':len(phases),
            'previous_chapters_validated':77,'final_ledger_verified':final}
def run(root,ui=False):
    measured=[]
    def call(k,args):
        t=time.perf_counter()
        r=subprocess.run([str(x) for x in args],cwd=root,capture_output=True,text=True,timeout=180,
           env={**os.environ,'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'})
        require(r.returncode==0,k+' failed: '+r.stderr[-1300:])
        measured.append({'gate':k,'seconds':round(time.perf_counter()-t,3)})
    eng=root/'build/engine'
    with tempfile.TemporaryDirectory(prefix='mossrail-release-check-') as d:
        d=Path(d)
        call('native-checkpoints',[sys.executable,'tests/native_checkpoints.py',eng])
        call('studio-pixel',[sys.executable,'tests/acceptance_studio_pixel.py'])
        call('six-native-production-lanes',[sys.executable,'tools/studio_production_gate.py','--manifest',
             'docs/evidence/studio-152-projects/manifest.json','--evidence',d/'production.json','--replay'])
        call('game-link',[sys.executable,'tests/acceptance_creative_game_link.py','--evidence',d/'reload.json'])
        call('native-document',[sys.executable,'tests/acceptance_creative_document.py','--evidence',d/'document.json'])
        if ui:call('editor-layout',['node','tests/acceptance_creative_editor.cjs'])
    return measured
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--evidence',type=Path);p.add_argument('--final',action='store_true');p.add_argument('--execute',action='store_true')
    p.add_argument('--ui',action='store_true');a=p.parse_args()
    try:
        root=a.root.resolve();idx=load(local(root,INDEX));l=load(local(root,LEDGER));d=audit(root,idx,l,a.final)
        negative=[]
        for k in ('cycle','missing_operation','bad_hash','pending_chapter'):
            t=copy.deepcopy(idx); ledger=copy.deepcopy(l)
            if k=='cycle':t['phases'][0]['after']=[t['phases'][-1]['id']]
            elif k=='missing_operation':t['chapters']['76']['operations'].pop()
            elif k=='bad_hash':t['chapters']['115']['evidence_sha256']='0'*64
            else:ledger['chapters'][0]['status']='in_progress'
            try:audit(root,t,ledger,a.final)
            except ValueError:negative.append(k)
            else:raise ValueError('negative gate missed '+k)
        d['negative_controls']=negative
        if a.execute:d['integrated_gates']=run(root,a.ui)
        if a.evidence:a.evidence.write_text(json.dumps(d,indent=2)+'\n')
        print(json.dumps(d))
    except (KeyError,ValueError,TypeError,OSError,subprocess.SubprocessError) as e:p.exit(2,'Mossrail release gate: '+str(e)+'\n')
