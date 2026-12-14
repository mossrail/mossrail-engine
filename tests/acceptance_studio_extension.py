"""Install real headless imports in a clean Git-backed project; verify isolation."""
import argparse
from copy import deepcopy
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import wave
from zipfile import ZipFile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_agent_sdk import RpcClient
from mossrail_document import encode
BASE=ROOT/'fixtures/studio-grade/extension'
ENGINE=ROOT/'build/engine'

def main():
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path);args=p.parse_args()
    with tempfile.TemporaryDirectory(prefix='studio-extension-') as td:
        r=Path(td);project=r/'project'
        subprocess.run([str(ENGINE),'--new',str(project),'--template','topdown-rpg'],
                       cwd=ROOT,check=True,capture_output=True,timeout=10)
        def git(*a):
            return subprocess.run(['git','-c','core.hooksPath=/dev/null','-c','user.name=Mossrail fixture',
                                   '-c','user.email=fixture@example.invalid','-C',str(project),*a],
                                  env={**os.environ,'GIT_CONFIG_GLOBAL':'/dev/null','GIT_CONFIG_NOSYSTEM':'1'},
                                  check=True,capture_output=True,timeout=10).stdout.decode().strip()
        git('init','-q','--initial-branch=main');git('add','--all');git('commit','-qm','clean native project')
        assert not git('status','--porcelain','--untracked-files=all')
        with RpcClient(project,engine=ENGINE,timeout=7) as c:
            api=c.call('mossrail.capabilities',{})
        assert 'jsonrpc-stdio' in api['transport'] and api['methods']['scene.inspect']['effect']=='read'
        def cmd(manifest):
            return subprocess.run([sys.executable,'tools/mossrail_studio_extension.py','--manifest',str(manifest),
                                   '--project-dir',str(project),'--install'],
                                  cwd=ROOT,capture_output=True,timeout=36)
        valid=json.loads((BASE/'manifest.json').read_bytes())
        faulty=deepcopy(valid);faulty['inputs']['blender-recipe-v1'].update(
            path='fixtures/studio-grade/extension/faulty-geometry-recipe.json',
            sha256=sha256((BASE/'faulty-geometry-recipe.json').read_bytes()).hexdigest())
        f=r/'bad.json';f.write_bytes(encode(faulty))
        failure=cmd(f);assert failure.returncode==2 and b'geometry dimensions' in failure.stderr
        assert not git('status','--porcelain','--untracked-files=all')
        receipt=json.loads(cmd(BASE/'manifest.json').stdout)
        artifact=project/receipt['artifact']
        assert receipt['git_review']['repository_detected'] and receipt['installed'] and not receipt['executed_extension_code']
        assert git('status','--porcelain','--untracked-files=all')=='?? '+artifact.name
        b=artifact.read_bytes();assert sha256(b).hexdigest()==receipt['artifact_sha256']
        z=ZipFile(io.BytesIO(b));assert z.testzip() is None
        assert receipt['geometry']['native_triangles']==32 and receipt['geometry']['volume_removed']>0
        assert z.read('image.png')==(ROOT/valid['inputs']['image-png-v1']['path']).read_bytes()
        with wave.open(io.BytesIO(z.read('audio.wav')),'rb') as wav:
            assert (wav.getnchannels(),wav.getframerate(),wav.getnframes())==(1,24000,192000)
        assert all(sha256(z.read(n)).hexdigest()==h for n,h in receipt['outputs'].items())
        failure=cmd(f);assert failure.returncode==2 and artifact.read_bytes()==b
        report={'verified':True,'sdk_protocol':api['protocol'],'imported_triangles':32,'blender':receipt['geometry']['blender_version'],
                'audio_24khz_mono':True,'generated_image_unmodified':True,'plugin_failure_git_clean':True,
                'artifact_pinned_after_failed_reinstall':True,'artifact_sha256':receipt['artifact_sha256'],
                'git_mutates_no_tracked_files':True}
        if args.evidence:
            args.evidence.mkdir(parents=True,exist_ok=True)
            (args.evidence/'receipt.json').write_bytes(encode(receipt))
            for n in ('shape.gltf','shape.maquette.json','audio.wav'):(args.evidence/n).write_bytes(z.read(n))
        sys.stdout.buffer.write(encode(report))
if __name__=='__main__':main()
