import argparse,copy,json,subprocess,sys,tempfile,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_grid import sha
from mossrail_art_palette_registry import canonical
from mossrail_art_provenance import run
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
with tempfile.TemporaryDirectory() as t:
    root=Path(t)
    def pin(k,d):
        f=root/k;f.write_bytes(d);return {'path':k,'sha256':sha(d)}
    # Synthetic inventory data, not a claimed third-party license.
    s=pin('source.bin',b'Diagnostic source fixture');o=pin('edit.bin',b'Diagnostic optimized representation')
    policy={'usages':{'release':['fixture-owned'],'private-test':['fixture-owned','fixture-private']},'approval_required':False}
    d=dict(policy_sha256=sha(canonical(policy)),usage='release',release=['edit'],records=[
      dict(id='source',artifact=s,origin='generated',tool={'name':'fixture-generator','version':None},license='fixture-owned',allowed_uses=['release']),
      dict(id='edit',artifact=o,origin='derived',tool={'name':'fixture-transform','version':'1.0'},license='fixture-owned',allowed_uses=['release'],
         sources=['source'],transformations=[{'operation':'canonical-encode','tool':'fixture-transform'}])])
    r=run(root,policy,d,root/'valid.zip');assert r['publishable'] and r['artifacts']['edit']['ancestors']==['source']
    assert r['artifacts']['source']['tool']['version'] is None
    d['records'][0]['origin']='unknown'
    j=root/'job.json';j.write_text(json.dumps(d));pfile=root/'policy.json';pfile.write_text(json.dumps(policy))
    dest=root/'blocked.zip';x=subprocess.run([sys.executable,str(ROOT/'tools/mossrail_art_provenance.py'),str(root),str(pfile),str(j),str(dest)])
    assert x.returncode==1
    with zipfile.ZipFile(dest) as z:bad=json.loads(z.read('rights-inventory.json'))
    assert bad['blockers']=={'edit':['blocked-dependency:source'],'source':['origin-unknown']}
    d['records'][0]['sources']=['edit']
    try:run(root,policy,d,root/'cycle.zip');raise AssertionError('cycle accepted')
    except ValueError as e:assert 'cyclic' in str(e)
a.evidence.write_text(json.dumps({'section':191,'trace':r['artifacts']['edit']['ancestors'],'unknown_version_retained':True,'policy_blockers':bad['blockers'],'cycle_rejected':True},indent=2)+'\n')
