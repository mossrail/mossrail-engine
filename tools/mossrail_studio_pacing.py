"""Separate authored blockout from measured native route and pacing evidence."""
import argparse,io,subprocess,sys,tempfile,zipfile
from pathlib import Path
from PIL import Image
from mossrail_document import Workspace,Fault,decode,encode,sha
from mossrail_studio_art_bible import require,keys
from mossrail_level_blockout import report as greybox
from mossrail_studio_pacing_review import review
ROOT=Path(__file__).resolve().parents[1]
def run(w,d,with_captures):
    require(keys(d,('project','blockout','routes','zones','main','optional','tutorial')),'Invalid level review job.')
    raw=w.read(d['project'],512*1024)[0]; project=decode(raw)
    block=greybox(w,d['blockout'])
    require(block['passed'],'Authoring blockout did not meet reachability.')
    screenshots={}; results={}
    with tempfile.TemporaryDirectory(prefix='studio-pacing-') as tmp:
        p=Path(tmp)
        for r in d['routes']:
            require(keys(r,('id','input','duration','captures')) and r['id'] in ('direct','detour')
                    and r['id'] not in results and type(r['duration']) is int and 1<=r['duration']<=240,'Route invalid.')
            input_data=w.read(r['input'],256*1024)[0]
            f=p/'input.json';f.write_bytes(input_data);result=p/r['id']
            flags=['--capture','1','--screenshots','9','--scale','1'] if with_captures else ['--headless','1']
            engine=subprocess.run([str(w.engine),'--project',str(w.path/d['project']),'--input',str(f),'--frames',str(r['duration']),
                '--out',str(result),*flags],cwd=w.path,stdin=subprocess.DEVNULL,capture_output=True,timeout=22)
            require(engine.returncode==0,'Native gameplay run failed.',detail=engine.stderr.decode(errors='replace')[:220])
            telemetry=(result/'telemetry.json').read_bytes(); game=decode(telemetry)
            widths=game['resolution']; frames=[]
            for row in game['frames']:
                a=next(e for e in row['entities'] if e['id']==project['player']['id'])
                x,y=row['camera']
                frames.append({'tick':row['frame'],'pos':a['pivot'],'camera':[x,y,x+widths[0],y+widths[1]],
                              'events':[e['type'] for e in row['events']]})
            z=review(frames,zones=d['zones'],required_order=d['main'],optional_order=d['optional'],
                     tutorial=d['tutorial'],fps=game['fps'])
            results[r['id']]={'review':z,'raw_telemetry_sha256':sha(telemetry),'input_sha256':sha(input_data),
                              'events':[{k:row[k] for k in ('tick','events')} for row in frames if row['events']]}
            if with_captures:
                for i in r['captures']:
                    name=f'frame_{i:05d}.png'
                    b=(result/name).read_bytes()
                    with Image.open(io.BytesIO(b)) as im:
                        require(im.size==tuple(widths),'Native frame size mismatch.')
                    screenshots[f'{r["id"]}-{i}.png']=b
        if with_captures:
            spot=p/'greybox.json';spot.write_bytes(encode(block['scene']))
            draw=subprocess.run([str(w.engine),'scene-visual','render',str(spot),'--out',str(p/'greybox')],
                                cwd=w.path,stdin=subprocess.DEVNULL,capture_output=True,timeout=12)
            require(draw.returncode==0,'Greybox render failed.')
            for f in (p/'greybox').glob('*.png'):
                screenshots['greybox-'+f.name]=f.read_bytes()
    return {'schema':'mossrail.studio-pacing/v1','project_sha256':sha(raw),
            'blockout':{k:block[k] for k in ('passed','routes','sight','distribution','replay')},
            'sessions':results,'scope':'Two native scripted Ronda Neon sessions; separate stand-alone blockout demo. Zones are design annotations, not added game content.'},screenshots
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',required=True);p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:r,files=run(w,decode(w.read(a.job,128*1024)[0]),a.zip)
        if a.zip:
            b=io.BytesIO()
            with zipfile.ZipFile(b,'w') as z:
                z.writestr(zipfile.ZipInfo('review.json'),encode(r))
                for k,v in files.items():z.writestr(zipfile.ZipInfo(k),v)
            sys.stdout.buffer.write(b.getvalue())
        else:sys.stdout.buffer.write(encode(r))
    except (Fault,OSError,ValueError) as e:p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())
if __name__=='__main__':main()
