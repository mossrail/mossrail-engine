"""Pixel oracles at the public CLI, plus deterministic 2D subpass checks."""
import copy
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
ENGINE=Path(os.environ.get('MOSSRAIL_TEST_ENGINE', ROOT/'build'/'engine')).resolve()
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import Fault, Workspace
from mossrail_render2d_atlas import atlas
from mossrail_render2d_lighting import lighting
from mossrail_render2d_tiles import tile_commands

def digest(b):
    return sha256(b).hexdigest()

WORK='fixtures/workshop'
WORKSHOP=json.loads((ROOT/'fixtures/render2d/workshop.json').read_bytes())

def launch(root,*args):
    return subprocess.run([ROOT/'mossrail','--workspace',root,'render2d','render',*args],capture_output=True,
        env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','MESA_SHADER_CACHE_DISABLE':'true'},timeout=20)

def scene(root,s,kind='png',tick=0,ok=True):
    (root/'plan.json').write_text(json.dumps(s))
    p=launch(root,'--scene','plan.json','--tick',str(tick),'--format',kind)
    if not ok:
        return p
    assert p.returncode==0, (p.stdout,p.stderr)
    return Image.open(BytesIO(p.stdout)).convert('RGBA') if kind=='png' else json.loads(p.stdout)

def plan(passes,present='view',sprites=None):
    return {'schema':'mossrail.render2d/v1','present':present,'passes':passes,
            'sprites':sprites or {}}

class Renderer(unittest.TestCase):
    def test_01_checked_art_exact_atlas(self):
        data=(ROOT/WORK/'courier-front.png').read_bytes()
        source=Image.open(BytesIO(data)).convert('RGBA')
        definition={'sheets':{'courier':{'path':WORK+'/courier-front.png','sha256':digest(data),
                     'sprites':{'cut':[5,6,13,14]}}}}
        with Workspace(ROOT,ENGINE,read_only=True) as w:
            sprites,r=atlas(definition,w)
            self.assertEqual(sprites['cut'].tobytes(),source.crop((5,6,18,20)).tobytes())
            self.assertEqual(r['atlas_frames'],1)
            for key,val in [('sha256','a'*64),('sprites',{'cut':[30,30,8,8]})]:
                bad=copy.deepcopy(definition);bad['sheets']['courier'][key]=val
                with self.assertRaises(Fault):
                    atlas(bad,w)

    def test_02_layout_animation_and_all_terrain_masks(self):
        def verify(layout,xy):
            spec={'layout':layout,'origin':[3,5],'size':[12,8],
                  'rows':[['a','a'],[None,'b']],
                  'tiles':{'a':{'sprite':'base','terrain':'dirt','variants':{'2':'edge','4':'edgehex'}},'b':{
                      'sprite':'old','animation':[{'sprite':'s0','ticks':3},{'sprite':'s1','ticks':2}]}}}
            a=tile_commands(spec,2); b=tile_commands(spec,3)
            self.assertIn({'sprite':'s0','x':xy[0],'y':xy[1]},a)
            self.assertIn({'sprite':'s1','x':xy[0],'y':xy[1]},b)
            # From first tile the right neighbor is E, or SE on even flat-top hex columns.
            self.assertEqual(a[0],{'sprite':'edgehex' if layout=='hex' else 'edge','x':3,'y':5})
        for layout,xy in [('orthogonal',(15,13)),('isometric',(3,13)),('hex',(12,17))]:
            verify(layout,xy)

    def test_03_real_sprites_gles_instanced_and_exact_cpu_output(self):
        with tempfile.TemporaryDirectory() as d:
            tmp=Path(d)
            for n in ('courier-front.png','courier-side.png'):
                shutil.copyfile(ROOT/WORK/n,tmp/n)
            defs={k:{'path':'courier-'+k+'.png'} for k in ('front','side')}
            draws=[{'sprite':('side' if i%2 else 'front'),'at':[i*3-1,i%4+i//3],
                    'sort_y':i%7,'layer':i%4-2,'depth':(i%2)*0.25,'elevation':i%2,
                    'material':{'shader':('tint','monochrome','invert')[i%3],'tint':[211,127,248,255]}} for i in range(32)]
            ps={'id':'view','size':[165,98],'clear':[7,11,23,81],'camera':{'x':2.75,'y':1.5,'zoom':2},
                'y_sort':True,'commands':draws}
            s=plan([ps],sprites=defs)
            cpu=scene(tmp,s)
            ps['backend']='gles-batch'
            gpu=scene(tmp,s)
            r=scene(tmp,s,'json')['passes']['view']
            self.assertEqual(r['gpu']['draw_calls'],1)
            self.assertEqual(r['gpu']['instances'],29)  # three projected origins are wholly outside viewport
            self.assertEqual(cpu.tobytes(),gpu.tobytes())
            self.assertEqual(r['rgba_sha256'],digest(gpu.tobytes()))
            print('GLES',r['gpu']['instances'],r['rgba_sha256'],r['gpu']['backend']['renderer'])

    def test_04_compositor_pipeline_dirty_region_and_exact_nearest(self):
        png=lambda tick: launch(ROOT,'--scene','fixtures/render2d/workshop.json','--tick',str(tick),'--format','png')
        a,b,c=png(4),png(4),png(1)
        self.assertEqual([q.returncode for q in (a,b,c)],[0,0,0])
        self.assertEqual(a.stdout,b.stdout)
        aa=Image.open(BytesIO(a.stdout)).convert('RGBA')
        bb=Image.open(BytesIO(c.stdout)).convert('RGBA')
        aa_raw,bb_raw=aa.tobytes(),bb.tobytes()
        changed=sum(aa_raw[i:i+4]!=bb_raw[i:i+4] for i in range(0,len(aa_raw),4))
        self.assertGreater(changed,0);self.assertLess(changed,aa.width*aa.height//3)
        self.assertEqual(aa.resize((112,64),Image.Resampling.NEAREST).resize(aa.size,Image.Resampling.NEAREST).tobytes(),aa.tobytes())
        print('WORKSHOP',aa.size,changed,digest(aa.tobytes()))

    def test_05_shadow_and_screen_normal(self):
        base=Image.new('RGBA',(12,6),(255,255,255,177))
        cfg={'ambient':[16,16,16],'lights':[{'x':2,'y':3,'radius':10,'height':8,'color':[255]*3,'intensity':1000}],'blockers':[]}
        a=lighting(base,cfg)
        away=Image.new('RGBA',base.size,(127,127,0,255))
        b=lighting(base,cfg,away)
        c=lighting(base,{**cfg,'blockers':[{'x':5,'y':0,'w':1,'h':6}]})
        self.assertGreater(a.getpixel((8,3))[0],16)
        self.assertEqual(c.getpixel((8,3)),(16,16,16,177))
        self.assertEqual(b.getpixel((8,3)),(16,16,16,177))
        self.assertEqual(a.getpixel((2,3)),c.getpixel((2,3)))

    def test_06_primitives_masks_clip_2_5d_and_y_order(self):
        with tempfile.TemporaryDirectory() as d:
            tmp=Path(d)
            src=Image.new('RGBA',(2,2),(40,70,110,255));src.save(tmp/'src.png')
            mask=Image.new('RGBA',(2,2),(0,0,0,0));mask.putpixel((1,0),(0,0,0,255));mask.save(tmp/'mask.png')
            cfg={'id':'view','size':[16,8],'y_sort':True,
                'commands':[{'sprite':'source','at':[12,5],'elevation':2,'mask':'mask','clip':[13,2,2,2]},
                            {'sprite':'source','at':[12,5],'depth':-1},
                            {'sprite':'source','at':[6,0],'sort_y':8,'material':{'tint':[255,0,0,255]}},
                            {'sprite':'source','at':[6,0],'sort_y':3,'material':{'tint':[0,255,0,255]}}],
                'primitives':[{'shape':{'type':'polygon','points':[[0,0],[4,0],[4,4],[0,4]],'fill':[40,70,110,255]}},
                              {'shape':{'type':'trail','points':[{'tick':t,'at':[t,6]} for t in (0,2,4,6)],'window':4,'rgba':[200,30,20,200],'width':1}},
                              {'shape':{'type':'particles','sprite':'source','points':[{'tick':2,'at':[7,3],'life':4}]}}]}
            s=plan([cfg],sprites={k:{'path':v+'.png'} for k,v in [('source','src'),('mask','mask')]})
            im=scene(tmp,s,tick=4)
            self.assertEqual(im.getpixel((2,2)),(40,70,110,255))   # vector
            self.assertEqual(im.getpixel((4,6)),(200,30,20,100))   # aged trail
            self.assertEqual(im.getpixel((0,6)),(0,0,0,0))        # expired segment
            self.assertEqual(im.getpixel((7,3)),(40,70,110,127))   # particle age
            self.assertEqual(im.getpixel((13,3)),(40,70,110,255)) # elevated and masked
            self.assertEqual(im.getpixel((12,3)),(0,0,0,0))
            self.assertEqual(im.getpixel((6,0)),(40,0,0,255))     # Y order, not input order
            self.assertEqual(scene(tmp,s,tick=6).getpixel((7,3)),(0,0,0,0))

    def test_07_native_runtime_frame_retained_in_render_texture(self):
        self.assertTrue(ENGINE.is_file(),f'Set MOSSRAIL_TEST_ENGINE to a tested build: {ENGINE}')
        with tempfile.TemporaryDirectory() as d:
            tmp=Path(d)
            p=subprocess.run([ENGINE,'scene-visual','render',ROOT/'demos/scene-visual/clareira.json',
                             '--out',tmp/'native','--time-ms','600'],capture_output=True,timeout=20)
            self.assertEqual(p.returncode,0,p.stderr)
            frame=tmp/'native/frame.png'
            native=Image.open(frame).convert('RGBA')
            s=plan([{'id':'base','size':list(native.size),'commands':[{'sprite':'frame','at':[0,0]}]},
                    {'id':'view','size':list(native.size),'commands':[{'sprite':'base','at':[0,0]}]}],
                    sprites={'frame':{'path':'native/frame.png','sha256':digest(frame.read_bytes())}})
            out=scene(tmp,s)
            self.assertEqual(out.tobytes(),native.tobytes())
            print('NATIVE',native.size,digest(out.tobytes()),json.loads(p.stdout)['rendering'])

    def test_08_reject_before_output(self):
        with tempfile.TemporaryDirectory() as d:
            tmp=Path(d)
            bad=plan([{'id':'view','size':[8,8],'commands':[{'sprite':'later','at':[0,0]}]}, {'id':'later','size':[8,8]}])
            p=scene(tmp,bad,ok=False)
            self.assertNotEqual(p.returncode,0);self.assertFalse(p.stdout.startswith(b'\x89PNG'))
            bad['passes'][0]['commands']=[];bad['passes'][0]['size']=[4096,4096]
            p=scene(tmp,bad,ok=False)
            self.assertNotEqual(p.returncode,0)
            bad['passes'][0]['size']=[8,8]
            bad['passes'][0]['backend']='gles-batch'
            Image.new('RGBA',(2,2),(1,3,5,127)).save(tmp/'semi.png')
            bad['passes'][0]['commands']=[{'sprite':'semi','at':[0,0]}]
            bad['sprites']={'semi':{'path':'semi.png'}}
            p=scene(tmp,bad,ok=False)
            self.assertNotEqual(p.returncode,0)
            self.assertIn(b'MR_RENDER2D_GLES',p.stderr)

    def test_09_native_resolution_without_resampling(self):
        with tempfile.TemporaryDirectory() as d:
            tmp=Path(d)
            p=ROOT/WORK/'courier-front.png'
            shutil.copyfile(p,tmp/'original.png')
            src=Image.open(p).convert('RGBA')
            s=plan([{'id':'view','size':[1920,1080],'clear':[18,23,27,255],
                     'commands':[{'sprite':'original','at':[1860,1010]}]}],
                   sprites={'original':{'path':'original.png','sha256':digest(p.read_bytes())}})
            hd=scene(tmp,s)
            self.assertEqual(hd.size,(1920,1080))
            cropped=hd.crop((1860,1010,1896,1046))
            self.assertEqual(cropped.tobytes(),Image.alpha_composite(Image.new('RGBA',src.size,(18,23,27,255)),src).tobytes())
            print('FULLHD', hd.size, digest(hd.tobytes()))

if __name__=='__main__':
    unittest.main(verbosity=2)
