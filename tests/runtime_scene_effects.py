#!/usr/bin/env python3
"""Prove that the scene editor's recipe changes real native frame/audio output."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import wave

ROOT=Path(__file__).resolve().parents[1]
DEMO=ROOT/'demos/portable/ronda-neon'
SOURCE='authored.scene.json'
RECIPE={'version':1,'anchor':[86,120],'light':True,'radius':60,'power':.9,
        'color':'#ffe69a','particles':True,'rate':37,'audio':True,'midi':57,'level':.3}

def write(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False)+'\n',encoding='utf-8')

def fixture(path):
    shutil.copytree(DEMO,path)
    manifest=json.loads((path/'project.json').read_text())
    manifest['collision_scene']=SOURCE
    write(path/'project.json',manifest)
    write(path/SOURCE,{'version':1,'nodes':[],'editor_effects':RECIPE})

def test(engine):
    with tempfile.TemporaryDirectory(prefix='mossrail-scene-effects-') as tmp:
        root=Path(tmp);project=root/'project';fixture(project)
        def run(*flags,valid=True):
            r=subprocess.run([str(engine),*map(str,flags)],capture_output=True,text=True,timeout=35)
            assert (r.returncode==0)==valid,(r.stdout,r.stderr,flags)
            return r.stderr
        def render(name,fx,frames=31):
            doc={'version':1,'nodes':[]}
            if fx is not None:
                doc['editor_effects']=fx
            write(project/SOURCE,doc)
            target=root/name
            run('--project',project,'--frames',frames,'--capture',1,'--scale',1,'--out',target)
            with wave.open(str(target/'audio.wav'),'rb') as audio:
                return ((target/'screenshot.png').read_bytes(),audio.readframes(audio.getnframes()),
                        json.loads((target/'telemetry.json').read_text())['frames'])
        normal=render('base',None)
        light=render('light',dict(RECIPE,particles=False,audio=False))
        particles=render('particles',dict(RECIPE,light=False,audio=False))
        audio=render('audio',dict(RECIPE,light=False,particles=False))
        complete=render('all',RECIPE)
        assert light[0]!=normal[0] and light[1:]==normal[1:], 'light only changes pixels'
        assert particles[0]!=normal[0] and particles[1:]==normal[1:], 'particles only change pixels'
        assert audio[0]==normal[0] and audio[1]!=normal[1] and audio[2]==normal[2], 'audio only changes PCM'
        assert complete==render('repeat',RECIPE), 'render and audio deterministic'
        assert complete[2]==normal[2], 'effect does not change game state'
        write(project/SOURCE,{'version':1,'nodes':[],'editor_effects':dict(RECIPE,rate=49)})
        assert 'invalid authored scene effects: rate' in run('--validate',project,valid=False)
        write(project/SOURCE,{'version':1,'nodes':[],'editor_effects':dict(RECIPE,color='#00q407')})
        assert 'invalid authored scene effects: color' in run('--validate',project,valid=False)
        print(json.dumps({'native_real_game':True,'authored_light_pixels':True,'authored_particle_pixels':True,
                          'authored_square_wave_pcm':True,'telemetry_unmodified':True,'deterministic':True,
                          'invalid_recipes_rejected':True}))
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('engine',type=Path,nargs='?',default=Path('build/engine'))
    parser.add_argument('--fixture-dir',type=Path)
    parser.add_argument('--include-volumes',action='store_true',help='Combine the volume route and effect recipe for portable replay.')
    args=parser.parse_args()
    if args.fixture_dir and args.include_volumes:
        from runtime_scene_volumes import SCENE, fixture as volume_fixture
        manifest,scene=volume_fixture(args.fixture_dir)
        scene['editor_effects']=RECIPE
        write(args.fixture_dir/SCENE,scene)
        write(args.fixture_dir/'project.json',{**manifest,'collision_scene':SCENE})
    elif args.fixture_dir:
        fixture(args.fixture_dir)
    else:
        test(args.engine.resolve())
