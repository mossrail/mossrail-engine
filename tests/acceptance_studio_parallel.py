"""Exercise two real worker processes against one production journal."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
def main():
    scene=ROOT/'demos/portable/ronda-neon-gerador/project.json'
    p=json.loads(scene.read_bytes())
    art=ROOT/'demos/portable/ronda-neon-gerador/art/game'
    prior=ROOT/'docs/evidence/studio-104-review'
    def h(f):return sha256(f.read_bytes()).hexdigest()
    def task(i,who,other,sel,deps=(),cost=1):
        return dict(id=i,owner=who,reviewer=other,branch='studio-'+i,selectors=sel,dependencies=list(deps),cost=cost)
    plan=dict(bible={'version':2,'rules':['Preservar grade e revisar mudanças cruzadas.']},budget=2,
              resources={'scene':{'ronda':{'fog':p['fog'],'ink':p['ink'],'background':p['background']}},
                         'assets':{'ronda':{'rua':h(prior/'before.png'),'keeper':h(art/'guardiao.png')}}},
              tasks=[task('street','design','art',['scene.ronda.fog','assets.ronda.rua']),
                     task('keeper','art','design',['scene.ronda.ink','assets.ronda.keeper']),
                     task('stale','sound','art',['scene.ronda.fog']),
                     task('extra','ops','art',['scene.ronda.background']),
                     task('export','ops','art',['scene.ronda.fog'],['street','keeper'])])
    with tempfile.TemporaryDirectory(prefix='mossrail-studio105-') as td:
        cmd=[sys.executable,str(ROOT/'tools/mossrail_studio_parallel.py'),'--state-dir',td]
        def call(d,err=None):
            proc=subprocess.run(cmd,input=json.dumps(d).encode(),capture_output=True,timeout=10)
            if err:
                assert proc.returncode==2 and err in proc.stderr.decode(),proc.stderr
                return
            assert proc.returncode==0,proc.stderr
            return json.loads(proc.stdout)
        def step(action,task,actor,err=None,**extra):
            return call({'action':action,'task':task,'actor':actor,**extra},err)
        base=call({'action':'init','plan':plan})
        step('claim','export','ops',err='Dependency not merged')
        step('claim','street','art',err='Claim denied')
        with ThreadPoolExecutor(2) as pool:
            left=pool.submit(step,'claim','street','design')
            right=pool.submit(step,'claim','keeper','art')
            assert left.result()['phase']==right.result()['phase']=='running'
        s=call({'action':'inspect'});assert s['budget_used']==2 and len(s['locks'])==4
        step('claim','stale','sound',err='Selective lock busy')
        step('claim','extra','ops',err='Resource budget exhausted')
        patches=[{'scene.ronda.fog':30,'assets.ronda.rua':h(prior/'after.png')},
                 {'scene.ronda.ink':13,'assets.ronda.keeper':h(art/'viajante.png')}]
        with ThreadPoolExecutor(2) as pool:
            left=pool.submit(step,'submit','street','design',patch=patches[0])
            right=pool.submit(step,'submit','keeper','art',patch=patches[1])
            assert left.result()['phase']==right.result()['phase']=='in_review'
        step('review','street','design',err='Cross-review denied',comment='self review')
        with ThreadPoolExecutor(2) as pool:
            left=pool.submit(step,'review','street','art',comment='Conferi a rua e o plano de névoa.')
            right=pool.submit(step,'review','keeper','design',comment='Conferi contraste e substituição de referência.')
            assert left.result()['phase']==right.result()['phase']=='merged'
        merged=call({'action':'inspect'})
        assert merged['state']['resources']['scene']['ronda']=={'fog':30,'ink':13,'background':p['background']}
        assert merged['state']['resources']['assets']['ronda']=={'rua':patches[0]['assets.ronda.rua'],'keeper':patches[1]['assets.ronda.keeper']}
        step('claim','stale','sound')
        step('submit','stale','sound',patch={'scene.ronda.fog':55})
        clash=step('review','stale','art',comment='O cenário já mudou em outra tarefa.')
        assert clash['phase']=='conflict' and clash['conflicts']==['scene.ronda.fog'] and clash['head']==merged['head']
        step('restore','street','art',expect_head=base['head'],comment='Pinned head is stale',err='head changed')
        restored=step('restore','street','art',expect_head=merged['head'],comment='Restaura somente os seletores da rua.')
        s=call({'action':'inspect'});assert s['head']==restored['head'] and s['budget_used']==0
        resources=s['state']['resources']
        assert resources['scene']['ronda']=={'fog':p['fog'],'ink':13,'background':p['background']}
        assert resources['assets']['ronda']=={'rua':plan['resources']['assets']['ronda']['rua'],'keeper':patches[1]['assets.ronda.keeper']}
        old=call({'action':'snapshot','head':merged['head']})['snapshot']
        assert old['scene']['ronda']['fog']==30
        demo=Path(td)/'demo';shutil.copytree(scene.parent,demo)
        rendered=Path(td)/'rendered'
        materialized={**p,**resources['scene']['ronda']}
        (demo/'project.json').write_text(json.dumps(materialized))
        subprocess.run([str(ROOT/'build/engine'),'--project',str(demo/'project.json'),'--frames','3',
                        '--scale','1','--out',str(rendered)],cwd=ROOT,capture_output=True,check=True,timeout=15)
        native=json.loads((rendered/'telemetry.json').read_text())
        assert len(native['frames'])==3
        step('rebase','stale','sound')
        s=call({'action':'inspect'});assert s['state']['tasks']['stale']['base_head']==s['head']
        print(json.dumps({'verified':True,'parallel_workers':2,'locks_at_peak':4,'budget_at_peak':2,
                          'conflict':clash['conflicts'],'rollback_preserved_keeper':True,'native_frames':len(native['frames']),
                          'bible':s['state']['bible_sha256'],'before':base['head'],'merged':merged['head'],
                          'restored':restored['head'],'events':s['state']['events']}))
if __name__=='__main__':main()
