"""Exercise every reusable kind in complete local game compositions."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
FIX=ROOT/'fixtures/reusable-components'

def cli(workspace,*args):
    return subprocess.run([ROOT/'mossrail','--workspace',workspace,'components',*args],capture_output=True,timeout=25)

class Composition(unittest.TestCase):
    def test_management_and_delivery_reuse_same_catalog(self):
        a=cli(ROOT,'run','--plan','fixtures/reusable-components/beacon.json','--local-transport')
        b=cli(ROOT,'run','--plan','fixtures/reusable-components/courier.json')
        self.assertEqual((a.returncode,b.returncode),(0,0),(a.stderr,b.stderr))
        self.assertEqual(a.stdout,cli(ROOT,'run','--plan','fixtures/reusable-components/beacon.json','--local-transport').stdout)
        large,small=map(lambda r:json.loads(r.stdout),(a,b))
        builtin=json.loads(cli(ROOT,'catalog').stdout)['components']
        self.assertEqual({r['kind'] for r in large['instances'].values()}-{'custom.beacon'},set(builtin))
        self.assertEqual(len(builtin),28)
        self.assertEqual([r['ok'] for r in large['transactions']],[True,True,True,False,False,True,True,False])
        self.assertEqual(sum(r['ops'] for r in large['transactions']),66)
        self.assertEqual(large['transactions'][2]['transport'][0]['receiver'],'local-b')
        self.assertEqual(large['transactions'][3]['revision_before'],large['transactions'][3]['revision_after'])
        s={k:v['state'] for k,v in large['instances'].items()}
        self.assertEqual(s['training']['last']['practice_damage'],12)
        self.assertEqual(s['prop']['charges'],3)
        self.assertEqual(s['scout']['life'],100)
        self.assertEqual(s['tower'],{'lit':True,'points':40,'level':2})
        self.assertEqual(s['pack']['stock'],{'ore':4,'grain':4})
        self.assertEqual(s['pack']['stock'],s['local-b']['last_frame']['state']['stock'])
        self.assertEqual(s['builder']['sites']['hill']['blueprint'],'tower')
        self.assertTrue(s['watch']['detected'])
        self.assertEqual(s['sky']['kind'],'rain')
        self.assertEqual(s['sky']['intensity'],800)
        self.assertEqual(list(s['nest']['active']),['glow-b'])
        self.assertEqual(s['clan']['last']['stance'],'ally')
        self.assertEqual(s['shop']['balance'],14)
        self.assertEqual(s['stamina']['water'],90)
        self.assertTrue(s['prefs']['reduced_motion'])
        self.assertEqual(s['learn']['status'],'complete')
        self.assertEqual(s['prompt']['last_choice']['choice'],'ok')
        self.assertEqual(s['check']['latest']['state']['stock'],{'ore':4,'grain':4})
        p={k:v['state'] for k,v in small['instances'].items()}
        self.assertTrue(all(x['ok'] for x in small['transactions']))
        self.assertEqual(p['hiker']['position'],[23,0,12])
        self.assertEqual(p['follow']['eye'],[23,10,12])
        self.assertEqual(p['satchel']['stock'],{})
        self.assertEqual(p['parcel']['quests']['delivery']['status'],'complete')
        self.assertEqual(p['score']['level'],2)

    def test_custom_definition_switch_is_visible_and_repin_required(self):
        scene=json.loads((FIX/'beacon.json').read_bytes())
        with tempfile.TemporaryDirectory(prefix='mossrail-components-') as temp:
            w=Path(temp)
            data=w/'plan.json';data.write_text(json.dumps(scene))
            a=cli(w,'run','--plan','plan.json','--format','checkpoint')
            self.assertEqual(a.returncode,0,a.stderr)
            (w/'saved.json').write_bytes(a.stdout)
            new=deepcopy(scene);new['definitions'][0]['initial']['points']=1;new['transactions']=[]
            data.write_text(json.dumps(new))
            after=cli(w,'catalog','--plan','plan.json')
            self.assertEqual(after.returncode,0,after.stderr)
            self.assertEqual(json.loads(after.stdout)['components']['custom.beacon']['initial']['points'],1)
            bad=cli(w,'run','--plan','plan.json','--restore','saved.json')
            self.assertEqual(bad.returncode,2)
            self.assertEqual(json.loads(bad.stderr)['diagnostics'][0]['code'],'MR_COMPONENT_SAVE_CATALOG')
            new['definitions'][0]['actions']['ignite'][0]['field']=[]
            data.write_text(json.dumps(new))
            invalid=cli(w,'run','--plan','plan.json')
            self.assertEqual(invalid.returncode,2)
            self.assertEqual(json.loads(invalid.stderr)['diagnostics'][0]['code'],'MR_COMPONENT_DEFINITION')

if __name__=='__main__':unittest.main()
