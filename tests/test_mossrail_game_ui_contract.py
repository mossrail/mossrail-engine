"""Check deterministic bundles and rejection before creating runnable HTML."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import Fault, Workspace
from mossrail_game_ui import attach_portable

class GameUIContract(unittest.TestCase):
    def run_scene(self,d,workspace,sub='render'):
        (workspace/'ui.json').write_text(json.dumps(d),encoding='utf-8')
        return subprocess.run([ROOT/'mossrail','--workspace',workspace,'game-ui',sub,'--scene','ui.json'],
                              capture_output=True,timeout=20)

    def test_html_payload_is_inert_and_reproducible(self):
        with tempfile.TemporaryDirectory() as t:
            w=Path(t)
            hostile='</script><img src="https://invalid.example/" onerror="throw 1">'
            scene={'schema':'mossrail.game-ui/v1','components':[{'type':'label','id':'line','text':hostile}]}
            a=self.run_scene(scene,w);b=self.run_scene(scene,w)
            self.assertEqual(a.returncode,0,a.stderr)
            self.assertEqual(a.stdout,b.stdout)
            self.assertNotIn(hostile.encode(),a.stdout)
            self.assertIn(b'\\u003c/script\\u003e',a.stdout)
            self.assertIn(b'default-src \'none\'',a.stdout)
            self.assertEqual(list(w.glob('*')),[w/'ui.json'])

    def test_portable_slot_preserves_content_and_rejects_collisions(self):
        player='<!doctype html><html><head><title>Game</title></head><body><canvas id="screen"></canvas><!-- MR_GAME_UI --></body></html>'
        example='fixtures/game-ui/hud.json'
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as ws:
            result=attach_portable(ws,example,player)
            self.assertIn('<canvas id="screen"></canvas>',result)
            self.assertIn('MossrailGameUI.mount',result)
            self.assertNotIn('<!-- MR_GAME_UI -->',result)
            with self.assertRaises(Fault):
                attach_portable(ws,example,player.replace('id="screen"','id="open-map"'))

    def test_bad_asset_pin_target_or_component_shape_fails_closed(self):
        choices=[
            {'components':[{'id':'line','type':'image','src':'https://invalid.example/test.png'}]},
            {'components':[{'id':'go','type':'button','target':'nothing'}]},
            {'components':[{'id':'line','type':'label'},{'id':'line','type':'button'}]},
            {'components':[{'id':'list','type':'select','options':['easy',{'label':'bad'}]}]},
            {'assets':{'image':{'path':'asset.png','sha256':'0'*64}},'components':[{'id':'art','type':'icon','asset':'image'}]},
            {'components':[{'id':'alone','type':'tab'}]},
            {'components':[{'id':'line','type':'diegetic','point':[0,0,0]}]},
        ]
        with tempfile.TemporaryDirectory() as t:
            w=Path(t);shutil.copy2(ROOT/'fixtures/workshop/letras.png',w/'asset.png')
            for case in choices:
                with self.subTest(case=case):
                    r=self.run_scene({'schema':'mossrail.game-ui/v1',**case},w)
                    self.assertNotEqual(r.returncode,0)
                    self.assertEqual(r.stdout,b'')
                    self.assertEqual(json.loads(r.stderr)['diagnostics'][0]['code'],'MR_GAME_UI')

if __name__=='__main__': unittest.main()
