"""Legacy save and data-only mod survive failed patch, native release, and rollback."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import encode,sha

def main():
    source=ROOT/'demos/portable/ronda-neon-gerador'
    project=json.loads((source/'project.json').read_bytes())
    mod={'api':1,'id':'suave','rules':{'fog':24}}
    save={'version':1,'profile':{'id':'tester','options':{'volume':72,'captions':True}},
          'worlds':{'ronda':{'entities':{'keeper':{'seen':True}},'components':{'coins':3}}}}
    legacy={'version':1,'project_pin':sha(encode(project)),'settings':{'fog':project['fog'],'ink':project['ink']},
            'mods':{'suave':mod},'content':{},'save':save}
    text='Relato da ronda: o portão leste continua aberto.'
    dig=sha(text.encode())
    dlc={'api':1,'id':'diario-leste','requires_release':2,'asset_sha256':dig,
         'localization':{'en':'East gate journal','pt-BR':'Diário do portão leste'}}
    with tempfile.TemporaryDirectory(prefix='studio-maintenance-') as td:
        root=Path(td);game=root/'game';shutil.copytree(source,game);st=root/'release';st.mkdir(0o700)
        cmd=[sys.executable,str(ROOT/'tools/mossrail_studio_maintenance.py'),'--state-dir',str(st)]
        p=lambda action,**kw:{'action':action,**kw}
        def call(d,*,exitcode=0,break_stage=False):
            q=subprocess.run(cmd+(['--simulate-interruption'] if break_stage else []),input=encode(d),
                             cwd=ROOT,capture_output=True,timeout=10)
            assert q.returncode==exitcode,(q.stdout,q.stderr,q.returncode)
            return json.loads(q.stdout) if not exitcode else None
        def replay(label):
            item=call(p('project',source=project))
            (game/'project.json').write_bytes(encode(item['project']))
            out=root/label
            q=subprocess.run([str(ROOT/'build/engine'),'--project',str(game/'project.json'),'--input',str(game/'input.json'),
                              '--frames','200','--headless','1','--out',str(out)],
                             capture_output=True,check=True,timeout=20)
            b=(out/'telemetry.json').read_bytes();frames=json.loads(b)['frames']
            assert [r['frame'] for r in frames if any(e['type']=='goal' for e in r['events'])]==[178]
            return sha(b)
        bad={**legacy,'mods':{'suave':{**mod,'command':'unexpected'}}}
        call(p('init',release=bad),exitcode=2)
        base=call(p('init',release=legacy));base_scene=replay('v1')
        assert base['save_version']==1 and base['effective_settings']['fog']==24
        envelope=p('patch',patch={'api':1,'from_version':1,'to_version':2,'from_sha256':base['revision'],
                                 'save_target':2,'set':{'ink':13},'add_dlc':[dlc]},blobs={dig:text})
        original=(st/'release.json').read_bytes()
        call({**envelope,'blobs':{dig:text+'!'}},exitcode=2)
        assert (st/'release.json').read_bytes()==original and not (st/'pending.json').exists()
        call(envelope,exitcode=75,break_stage=True)
        after_crash=call(p('inspect'))
        assert after_crash['stage_pending'] and after_crash['revision']==base['revision']
        assert (st/'release.json').read_bytes()==original
        recovered=call(p('recover'))
        assert recovered['discarded_staged_update'] and recovered['revision']==base['revision']
        release=call(envelope)
        assert release['release']==release['save_version']==2 and release['mod_ids']==['suave']
        assert release['effective_settings']=={'fog':24,'ink':13} and release['dlc_ids']==['diario-leste']
        newer=call(p('inspect'))
        assert newer['save']['profile']['preferences']==save['profile']['options']
        assert newer['save']['worlds']['ronda']['components']==save['worlds']['ronda']['components']
        dlc_reply=call(p('content',id='diario-leste',locale='pt-BR'))
        assert dlc_reply['label']=='Diário do portão leste' and dlc_reply['payload']==text
        v2_scene=replay('v2')
        call(p('rollback',expect_sha256=base['revision']),exitcode=2)
        rolled=call(p('rollback',expect_sha256=release['revision']))
        assert rolled['revision']==base['revision'] and rolled['save_version']==1 and not rolled['dlc_ids']
        assert call(p('inspect'))['save']==save and replay('restored')==base_scene
        call(p('content',id='diario-leste',locale='pt-BR'),exitcode=2)
        print(json.dumps({'verified':True,'legacy_release':base['revision'],'upgraded_release':release['revision'],
                          'rollback':rolled['revision'],'legacy_telemetry':base_scene,'upgraded_telemetry':v2_scene,
                          'bad_mod_and_dlc_rejected':True,'stage_recovered':True,'mod_preserved':True,
                          'native_goal_tick':178,'old_save_restored':True}))
if __name__=='__main__':main()
