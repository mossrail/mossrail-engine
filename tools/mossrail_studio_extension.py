"""Versioned declarative extensions with verified offline import adapters."""
import argparse
from io import BytesIO
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import wave
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
from PIL import Image
from mossrail_document import Workspace, Fault, decode, encode, sha, write_new
from mossrail_art_blender import build as blender
from mossrail_studio_geometry import gltf,invoke
from mossrail_art_direction_compare import _decode as image_decode

ROOT=Path(__file__).resolve().parents[1]
ENGINE=ROOT/'build/engine'
SLUG=re.compile(r'[a-z][a-z0-9-]{0,47}\Z')
PIN=re.compile(r'[a-f0-9]{64}\Z')
LIC={'MIT','CC0-1.0','CC-BY-4.0','LicenseRef-Mossrail-Private-Generated'}
ADAPTERS={'image-png-v1','audio-wav-v1','blender-recipe-v1'}
def need(v,text):
    if not v:raise ValueError(text)
def exact(v,k):return type(v) is dict and v.keys()==set(k)
def word(v,n=100):return type(v) is str and 1<=len(v)<=n and v.isprintable()
def pin(v):return type(v) is str and PIN.fullmatch(v)
def ref(ws,d,max_):
    need(exact(d,('path','sha256','license','origin')) and pin(d['sha256'])
         and d['license'] in LIC and word(d['origin'],200),'Provide a pinned input, origin and declared asset license.')
    b=ws.read(d['path'],max_)[0];need(sha(b)==d['sha256'],'Asset hash mismatch.')
    return b
def read_local(p,cap):
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        s=os.fstat(f.fileno());need(stat.S_ISREG(s.st_mode) and s.st_nlink==1,'Not a regular local file.')
        b=f.read(cap+1);need(len(b)<=cap,'Local file exceeds size budget.');return b
def synth_audio(raw,folder):
    inp,out=folder/'input.wav',folder/'output.wav'
    try:
        with wave.open(BytesIO(raw),'rb') as f:
            need(f.getsampwidth()==2 and f.getnchannels() in (1,2) and 8000<=f.getframerate()<=96000
                 and 0<f.getnframes()<=8*f.getframerate(),'Expected a short PCM16 WAV.')
            data=f.readframes(f.getnframes())
            need(len(data)==f.getnframes()*f.getnchannels()*2,'Truncated WAV source.')
    except wave.Error as e:raise ValueError('Expected a fixed PCM WAV source.') from e
    inp.write_bytes(raw)
    run=subprocess.run(['/usr/bin/ffmpeg','-nostdin','-v','error','-protocol_whitelist','file',
                        '-f','wav','-i',str(inp),'-ac','1','-ar','24000','-c:a','pcm_s16le',str(out)],
                       cwd=folder,stdin=subprocess.DEVNULL,capture_output=True,check=True,timeout=10,
                       env={'PATH':'/usr/bin:/bin','LC_ALL':'C','HOME':'/nonexistent'})
    data=read_local(out,512*1024)
    with wave.open(BytesIO(data),'rb') as w:r={'sample_rate':w.getframerate(),'channels':w.getnchannels(),
                'samples':w.getnframes(),'sample_width':w.getsampwidth(),'adapter':'ffmpeg-fixed-wav'}
    need(r['sample_rate']==24000 and r['channels']==1 and r['sample_width']==2 and r['samples']>0,'Unexpected WAV conversion.')
    return data,r
def mesh(ws,recipe,folder):
    q=blender(recipe);m=q['high'];pos=[];uv=[];tri=[]
    for f,c in zip(m['triangles'],m['corners'],strict=True):
        n=len(pos);tri.append([n,n+1,n+2]);pos.extend(m['positions'][i] for i in f)
        uv.extend(x['uv'] for x in c)
    b=gltf({'positions':pos,'uv':uv,'triangles':tri})
    p=folder/'shape.gltf';p.write_bytes(b);out=folder/'native.maquette.json'
    nr=decode(invoke(ws,['mesh','import','--in',p,'--out',out,'--json']))
    need(nr['triangle_count']==len(tri),'Unexpected native imported triangle count.')
    return b,read_local(out,2*1024*1024),{'backend':q['backend'],'blender_version':q['blender_version'],
            'native_triangles':nr['triangle_count'],'volume_removed':q['removed_volume']}
def git_hint(folder):
    p=subprocess.run(['/usr/bin/git','-C',str(folder),'rev-parse','--show-toplevel'],
                     capture_output=True,timeout=4,stdin=subprocess.DEVNULL,
                     env={'PATH':'/usr/bin:/bin','LC_ALL':'C','GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null'})
    return p.returncode==0 and p.stdout.decode().strip()==str(folder)
def assemble(ws,d):
    need(exact(d,('api','id','version','engine_compat','code_license','inputs')) and type(d['api']) is int and d['api']==1
         and type(d['id']) is str and SLUG.fullmatch(d['id']) and d['engine_compat']=='mossrail-import-v1'
         and type(d['version']) is str and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+',d['version'])
         and d['code_license'] in ('MIT','CC0-1.0'),'Extension contract, compatibility or declared code license failed.')
    need(type(d['inputs']) is dict and d['inputs'].keys()==ADAPTERS,'Choose the three fixed data adapters.')
    refs=d['inputs'];out={}
    with tempfile.TemporaryDirectory(prefix='mossrail-extension-') as fd:
        work=Path(fd)
        im=ref(ws,refs['image-png-v1'],3*1024*1024)
        pic=image_decode(im,Image)
        need(pic.width<=2048 and pic.height<=2048,'Image exceeds import dimensions.')
        out['image.png']=im
        out['audio.wav'],audio=synth_audio(ref(ws,refs['audio-wav-v1'],3*1024*1024),work)
        recipe=decode(ref(ws,refs['blender-recipe-v1'],16384))
        out['shape.gltf'],out['shape.maquette.json'],geo=mesh(ws,recipe,work)
    review={'schema':'mossrail.studio-extension/v1','id':d['id'],'version':d['version'],
            'manifest_sha256':sha(encode(d)),'imports':refs,'declared_code_license':d['code_license'],
            'image':{'dimensions':list(pic.size),'source_pixels_preserved':True,'sha256':sha(im)},
            'audio':audio,'geometry':geo,'outputs':{k:sha(v) for k,v in sorted(out.items())},
            'local_only':True,'executed_extension_code':False}
    f=BytesIO()
    with ZipFile(f,'w',ZIP_DEFLATED) as z:
        for k,v in sorted({**out,'receipt.json':encode(review),'extension.json':encode(d)}.items()):
            ent=ZipInfo(k,(1980,1,1,0,0,0));ent.compress_type=ZIP_DEFLATED
            z.writestr(ent,v)
    return f.getvalue(),review
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--project-dir',type=Path,required=True);p.add_argument('--install',action='store_true');a=p.parse_args()
    try:
        folder=a.project_dir.absolute();need(folder.is_dir() and folder.resolve()==folder,'Expected canonical local project.')
        d=decode(read_local(a.manifest,65536));proj=read_local(folder/'project.json',2*1024*1024)
        with Workspace(ROOT,ENGINE,read_only=True) as w:b,r=assemble(w,d)
        need(read_local(folder/'project.json',2*1024*1024)==proj,'Project changed while staging adapter results.')
        name=f"mossrail-extension-{d['id']}.zip"
        git=git_hint(folder)
        if a.install:
            fd=os.open(folder,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:write_new(fd,name,b,mode=0o644)
            finally:os.close(fd)
        sys.stdout.buffer.write(encode({**r,'installed':a.install,'artifact':name,'artifact_sha256':sha(b),
                                        'git_review':{'repository_detected':git,'stage_only_after_review':name}}))
    except (Fault,ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError) as e:
        p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())
if __name__=='__main__':main()
