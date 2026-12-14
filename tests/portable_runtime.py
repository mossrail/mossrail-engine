"""Replay equivalence: engine CLI vs compiled Linux vs browser, then real browser controls."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import wave

from PIL import Image
from playwright.sync_api import sync_playwright

KEYS={'left':1,'right':2,'up':4,'down':8,'jump':16,'interact':32}

def fnv(data):
    h=2166136261
    for v in data:
        h=((h^v)*16777619) & 0xffffffff
    return h

def same(a,b,label):
    assert len(a)==len(b), label
    for i,(x,y) in enumerate(zip(a,b)):
        if x!=y:
            diffs=[k for k in x if x[k]!=y[k]] if isinstance(x,dict) else None
            raise AssertionError(f'{label}, quadro {i}, diferenças {diffs}: {str(x)[:550]} != {str(y)[:550]}')

def run(a):
    entry=a.build.resolve()/'index.html'
    scenario=json.loads(a.input.read_bytes())['events']
    changes={event['frame']:sum(KEYS[k] for k in event['keys']) for event in scenario}
    masks=[]
    current=0
    for i in range(a.frames):
        current=changes.get(i,current)
        masks.append(current)
    native=subprocess.run([a.build.resolve()/'oficina-replay'],input='\n'.join(map(str,masks)),text=True,
                          stdout=subprocess.PIPE,check=True,timeout=40)
    reference=[json.loads(line) for line in native.stdout.splitlines()]
    with tempfile.TemporaryDirectory(prefix='portable-oracle-') as temp:
        temp=Path(temp)
        subprocess.run([a.engine.resolve(),'--project',a.project.resolve(),'--frames',str(a.frames),
                        '--input',a.input.resolve(),'--scale','1','--capture','1','--screenshots','1','--out',temp],
                       check=True,timeout=60,stdout=subprocess.PIPE)
        cli=json.loads((temp/'telemetry.json').read_bytes())
        with wave.open(str(temp/'audio.wav'),'rb') as sound:
            assert sound.getnframes()==a.frames*800
            oracle=[{'state':frame,'frame':fnv(Image.open(temp/f'frame_{i:05}.png').convert('RGBA').tobytes()),
                     'audio':fnv(sound.readframes(800))} for i,frame in enumerate(cli['frames'])]
        same(oracle,reference,'engine CLI vs desktop replay')
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=os.environ['CHROMIUM'], args=['--no-sandbox'])
        context=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,has_touch=True,offline=True)
        page=context.new_page()
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(entry.as_uri())
        page.wait_for_function('globalThis.OficinaPortable !== undefined')
        web=page.evaluate('(keys)=>OficinaPortable.replay(keys)',masks)
        same(oracle,web,'engine CLI vs Chromium WebAssembly')
        # Test desktop keyboard independently of the exact manual replay helper.
        page.locator('#reset').click()
        page.keyboard.down('ArrowRight')
        page.wait_for_timeout(140)
        page.keyboard.up('ArrowRight')
        assert page.evaluate('OficinaPortable.state().entities[0].pivot[0]') > oracle[0]['state']['entities'][0]['pivot'][0]
        # Emulate genuine touch start/end, not JS direct engine input.
        for w,h in [(390,844),(600,360)]:
            page.set_viewport_size({'width':w,'height':h})
            page.locator('#reset').tap()
            button=page.locator('[data-key="2"]')
            b=button.bounding_box()
            assert b and b['width']>=43 and b['height']>=44, b
            point={'x':b['x']+b['width']/2,'y':b['y']+b['height']/2}
            pivot=lambda: page.evaluate('OficinaPortable.state().entities[0].pivot[0]')
            start=pivot()
            cd=context.new_cdp_session(page)
            cd.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[point]})
            page.wait_for_timeout(130)
            cd.send('Input.dispatchTouchEvent',{'type':'touchEnd','touchPoints':[]})
            assert not button.get_attribute('data-held'), 'stuck touchscreen input'
            assert pivot()>start, (pivot(),start,w,h)
            assert page.evaluate('document.documentElement.scrollWidth == innerWidth'), (w,h)
        if a.screenshot:
            page.set_viewport_size({'width':980,'height':680})
            page.screenshot(path=a.screenshot,animations='disabled')
        assert not errors,errors
    state=oracle[-1]['state']
    return {'frames':len(oracle),'states_exact':len(oracle),'rgba_exact':len(oracle),
            'pcm_blocks_exact':len(oracle),'offline_browser':True,'keyboard':True,'touch_portrait_landscape':True,
            'goal':state['goal'],'events':sorted({e['type'] for x in oracle for e in x['state']['events']}),
            'index_sha256':hashlib.sha256(entry.read_bytes()).hexdigest()}

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('engine','project','input','build'):
        parser.add_argument('--'+key,required=True,type=Path)
    parser.add_argument('--frames',type=int,default=200)
    parser.add_argument('--screenshot',type=Path)
    a=parser.parse_args()
    print(json.dumps(run(a),ensure_ascii=False,indent=2))
