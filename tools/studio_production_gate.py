"""Verify the six Studio production reference lanes and optionally rerun recipes."""
import argparse,hashlib,json,os,subprocess,sys,tempfile,time
from pathlib import Path
APP=Path(__file__).resolve().parents[1]
LANES={'pixel-animation','rpg-tileset','multilayer-illustration','textured-rig','procedural','hybrid-sequence'}
def need(c,m):
    if not c:raise ValueError(m)
def blob(base,p,d):
    rel=Path(p);need(not rel.is_absolute() and '..' not in rel.parts,'unsafe receipt path')
    f=base/rel
    need(f.is_file() and not f.is_symlink() and f.resolve().is_relative_to(base.resolve()),'proof missing')
    need(f.stat().st_size<=32*1024*1024 and hashlib.sha256(f.read_bytes()).hexdigest()==d,'proof checksum differs')
    return f
def audit(p,replay=False):
    b=p.resolve().parent;d=json.loads(p.read_text());need(d['schema']=='mossrail.production-proof/v1','wrong manifest')
    need(len(d['lanes'])==6 and set(d['lanes'])==LANES,'require all six distinct lanes')
    outcomes={}
    for k,r in d['lanes'].items():
        need(type(r['isolated_agent_execution']) is bool and r['isolated_agent_execution'],'no independent lane proof')
        need(r['game_export']=='native-replay','asset not tested in a game runtime: '+k)
        need(type(r['elapsed_ms']) in (int,float) and 0<r['elapsed_ms']<3_600_000,'invalid measured duration')
        need(bool(r['quality']) and isinstance(r['interventions'],list) and isinstance(r['limitations'],list) and
             isinstance(r['failures'],list) and isinstance(r['sources'],list) and r['sources'],'incomplete observations')
        for source in r['sources']:blob(APP,source['path'],source['sha256'])
        receipt=r['receipt'];raw=blob(b,receipt['path'],receipt['sha256']);json.loads(raw.read_text())
        recipe=r['recipe'];path=blob(b,recipe['path'],recipe['sha256'])
        for evidence in r.get('artifacts',[]):blob(b,evidence['path'],evidence['sha256'])
        inputs=[(blob(b,e['path'],e['sha256']),e['filename']) for e in r.get('inputs',[])]
        record={'receipt':receipt,'scope':r['scope'],'quality':r['quality'],'elapsed_ms':r['elapsed_ms']}
        if replay:
            with tempfile.TemporaryDirectory(prefix='mossrail-studio-production-') as ws:
                ws=Path(ws);script=ws/'reproduce.py';script.write_bytes(path.read_bytes())
                for f,name in inputs:
                    need(Path(name).name==name and name!='reproduce.py','invalid recipe input name')
                    (ws/name).write_bytes(f.read_bytes())
                then=time.perf_counter()
                cmd=[sys.executable,str(script),str(APP),str(ws/'out')]
                q=subprocess.run(cmd,cwd=ws,env={**os.environ,'ROOT':str(APP),'MOSSRAIL_ROOT':str(APP)},capture_output=True,text=True,timeout=120)
                need(q.returncode==0,'reference recipe '+k+' failed: '+q.stderr[-800:])
                record['replay_ms']=round((time.perf_counter()-then)*1000,1)
        outcomes[k]=record
    return {'section':152,'lanes':outcomes,'verified_game_exports':6,'replayed_here':replay,
            'scope':'technical acceptance; no human rating, production-art parity or physical hardware claim'}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--evidence',type=Path,required=True);p.add_argument('--replay',action='store_true');a=p.parse_args()
    try:
        d=audit(a.manifest,a.replay);a.evidence.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
        print(json.dumps({'lanes':len(d['lanes']),'replayed_here':d['replayed_here']}))
    except (KeyError,TypeError,ValueError,OSError,subprocess.SubprocessError) as e:p.exit(2,'Mossrail Studio production gate: '+str(e)+'\n')
