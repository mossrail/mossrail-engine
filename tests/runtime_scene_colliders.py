"""Replay authored colliders in real continuous 2D gameplay and inspect live ECS."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
DEMO=ROOT/'demos/portable/ronda-neon'
SCENE='collision.scene.json'
WALL='Parede de teste'

def write(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False)+'\n')

def fixture(path):
    shutil.copytree(DEMO,path)
    project=json.loads((path/'project.json').read_text())
    project.update(actors=[],collision_scene=SCENE)
    write(path/'project.json',project)
    level={'version':1,'nodes':[{'id':'Entrada','local':{'position':[107,112]}},
          {'id':WALL,'parent':'Entrada','local':{'position':[3,0]},
           'collider2d':{'box':[0,0,1,22],'layer':4,'mask':1}}]}
    write(path/SCENE,level)
    write(path/'collider-input.json',{'events':[{'frame':0,'keys':['right']}]})
    return project,level

def tests(engine):
    with tempfile.TemporaryDirectory(prefix='mossrail-live-collider-') as tmp:
        root=Path(tmp);project=root/'project';data,level=fixture(project)
        manifest=project/'project.json';doc=project/SCENE
        cli=[str(ROOT/'mossrail'),'--workspace',str(project),'--engine',str(engine)]
        def launch(cmd,*args,ok=True):
            result=subprocess.run([*map(str,cmd),*map(str,args)],capture_output=True,text=True,timeout=30)
            assert (result.returncode==0)==ok,(result.stdout,result.stderr,args)
            return result.stdout if ok else result.stderr
        def play(name,drive=True):
            target=root/name
            args=['--project',project,'--frames',60,'--headless',1,'--ecs',1,'--out',target]
            if drive:args+=['--input',project/'collider-input.json']
            launch([engine],*args)
            return json.loads((target/'telemetry.json').read_text())['frames'],target
        def invalid(message):
            assert message in launch([engine],'--validate',project,ok=False)
        def player(frames): return frames[-1]['entities'][0]
        def contacts(frames,name):
            return [f for f in frames if any(c.get('other')==name for c in f['collisions'])]
        wall,out=play('wall')
        assert wall[0]['entities'][-1]['aabb']==[110,112,1,22]
        assert contacts(wall,WALL) and abs(player(wall)['aabb'][0]+player(wall)['aabb'][2]-110)<.00001
        assert not player(wall)['velocity'][0]
        q=root/'query.json'
        write(q,{'version':1,'world':json.loads((out/'world.ecs.json').read_text()),'ops':[
            {'op':'query','all':['StaticCollider2D'],'select':['RuntimeEntity','RuntimeHandle2D','StaticCollider2D','Aabb2D']}]})
        rows=json.loads(launch([engine],'ecs','apply',q))['results'][0]['rows']
        assert len(rows)==1
        c=rows[0]
        assert c['entity']=={'slot':1,'generation':1}
        assert c['components']['StaticCollider2D']=={'layer':4,'mask':1}
        assert c['components']['RuntimeEntity']=={'id':WALL,'kind':'static_collider'}
        assert c['components']['Aabb2D']=={'x':110,'y':112,'w':1,'h':22}
        ghost=dict(data,player_collision={'mask':2})
        write(manifest,ghost)
        mask,_=play('mask');assert not contacts(mask,WALL)
        write(manifest,dict(data,player_collision={'layer':2,'mask':4}))
        layer,_=play('layer');assert layer==mask
        base={k:v for k,v in data.items() if k!='collision_scene'}
        write(manifest,base)
        plain,_=play('without')
        assert player(plain)==player(mask) and player(plain)['pivot'][0]>player(wall)['pivot'][0]+15
        write(manifest,data)
        before=hashlib.sha256(doc.read_bytes()).hexdigest()
        write(project/'ops.json',[{'op':'set_local','id':WALL,'local':{'position':[18,0]}}])
        edit=json.loads(launch(cli,'scene','apply',SCENE,'--expected-revision',before,'--ops','ops.json'))
        moved,_=play('moved')
        assert contacts(moved,WALL)[0]['frame']>contacts(wall,WALL)[0]['frame']
        assert abs(player(moved)['aabb'][0]-player(wall)['aabb'][0]-15)<.00002
        launch(cli,'scene','revert',SCENE,edit['transaction'],'--expected-revision',edit['after'])
        assert hashlib.sha256(doc.read_bytes()).hexdigest()==before
        assert play('undone')[0]==wall
        # Reuse the same graph in a side-scrolling player loop: falling onto
        # the static box must expose its ID and ground support, not terrain.
        side=dict(data,genre='platformer',map=['0'*24]*12+['2'*24]*4,goal=[220,120])
        write(manifest,side)
        write(doc,{'version':1,'nodes':[{'id':'Piso','local':{'position':[50,150]},
                   'collider2d':{'box':[0,0,70,1]}}]})
        falling,_=play('falling',False)
        assert any(c['type']=='land' and c['other']=='Piso' for f in falling for c in f['collisions'])
        b=player(falling)
        assert b['grounded'] and abs(b['aabb'][1]+b['aabb'][3]-150)<.00001
        # A moving platform uses its legacy layer 1 and cannot cross a static
        # collider that accepts layer 1, independent of the player's mask.
        platform={'id':'lift','box':[140,130,18,4],'travel':[40,0],'period':40,'color':1}
        write(manifest,dict(side,platforms=[platform],player_collision={'mask':0}))
        write(doc,{'version':1,'nodes':[{'id':'Pilar','collider2d':{'box':[170,126,2,16]}}]})
        lift,_=play('lift',False)
        assert any(c['type']=='platform_blocked' for f in lift for c in f['collisions'])
        assert max(f['entities'][1]['aabb'][0] for f in lift)==152
        # Rejected inputs are diagnosed before runtime or Web packing.
        write(manifest,data);write(doc,{'version':1,'nodes':[{'id':'spawn','collider2d':{'box':[76,117,12,8]}}]})
        invalid('player starts inside authored collider')
        write(doc,{'version':1,'nodes':[{'id':'player','collider2d':{'box':[110,110,1,8]}}]})
        invalid('duplicate entity id: player')
        write(doc,{'version':1,'nodes':[{'id':'outside','collider2d':{'box':[-1,110,1,8]}}]})
        invalid('authored collider outside map')
        write(root/'outside.json',level)
        doc.unlink();doc.symlink_to(root/'outside.json')
        invalid('MR_PROJECT_PATH')
        doc.unlink();write(doc,level)
        write(manifest,dict(data,genre='roguelike',actors=[]))
        # Ronda's spawn does not meet roguelike geometry rules, so assert
        # mode rejection with its own valid template instead.
        rog=root/'rogue'
        launch([engine],'--new',rog,'--template','roguelike')
        rog_manifest=rog/'project.json'; rd=json.loads(rog_manifest.read_text())
        write(rog_manifest,dict(rd,collision_scene=SCENE));write(rog/SCENE,level)
        assert 'collision_scene requires platformer or topdown-rpg' in launch([engine],'--validate',rog,ok=False)
        print('Runtime scene colliders: top-down hit/filter, platformer landing, moving-platform block, ECS, revision edit/revert, invalid manifest cases')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('engine',type=Path,nargs='?',default=Path('build/engine'))
    parser.add_argument('--fixture-dir',type=Path,help='Only create the top-down portable acceptance fixture.')
    a=parser.parse_args()
    if a.fixture_dir:fixture(a.fixture_dir)
    else:tests(a.engine.resolve())
