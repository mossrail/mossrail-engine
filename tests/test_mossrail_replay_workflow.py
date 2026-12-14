#!/usr/bin/env python3
"""Whole offline replay chain through official public CLI commands."""
import argparse
import base64
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
DEMO=ROOT/'demos/portable/ronda-neon'

def test(engine):
    with tempfile.TemporaryDirectory(prefix='mossrail-replay-workflow-') as tmp:
        root=Path(tmp);p=root/'game';shutil.copytree(DEMO,p)
        def command(work,*argv,rc=0):
            r=subprocess.run([ROOT/'mossrail','--workspace',work,'--engine',engine,*map(str,argv)],
                             capture_output=True,text=True,timeout=40)
            assert r.returncode==rc,(r.returncode,r.stdout,r.stderr,argv)
            return json.loads(r.stdout)
        command(p,'project','migrate','--id','replay-workflow')
        ctl=p/'input.json'
        capsule=root/'private.json'
        assert command(p,'replay','capture','--frames',200,'--input',ctl,'--out',capsule)['ok']
        assert command(p,'replay','reproduce','--capsule',capsule)['ok']
        plan=root/'timeline.json'
        plan.write_text(json.dumps({'schema':'mossrail.replay-cursor/v1','operations':[
            {'op':'seek','tick':175},{'op':'seek','tick':19},{'op':'step','ticks':1},
            {'op':'play','direction':'backward','count':2,'stride':1},{'op':'inspect'}]}))
        travel=command(p,'replay','travel','--capsule',capsule,'--plan',plan)
        assert travel['last_tick']==18 and travel['ok'],travel
        trace=root/'old.json'
        trace.write_bytes(base64.b64decode(json.loads(capsule.read_text())['baseline']['base64']))
        trace2=root/'new.json'
        other=json.loads(trace.read_text());other['frames'][120]['goal']=not other['frames'][120]['goal']
        trace2.write_text(json.dumps(other))
        comp=command(root,'replay','compare','--baseline',trace,'--current',trace2,rc=1)
        assert comp['first_difference']['tick']==120,comp
        shared=root/'share.json'
        assert command(root,'replay','share','--capsule','private.json','--out','share.json')['ok']
        capsule.unlink();trace.unlink();trace2.unlink()
        share_hash=__import__('hashlib').sha256(shared.read_bytes()).hexdigest()
        assert command(root,'replay','verify-share','--share','share.json','--expect-sha256',share_hash)['ok']
        assert command(root,'replay','unpack-share','--share','share.json','--out','unpacked.json')['ok']
        assert command(root,'replay','reproduce-share','--share','share.json','--project',p)['ok']
        receipt=root/'receipt.json';retry=root/'retry.json'
        command(p,'replay','crash','--input',ctl,'--frames',200,'--out',receipt)
        command(p,'replay','reproduce-crash','--receipt',receipt,'--out',retry)
        assert receipt.read_bytes()==retry.read_bytes()
        print(json.dumps({'capture_reproduce_compare_tick':120,'native_cursor_last_tick':18,
                          'minimal_bundle_reproduced':True,'privacy_safe_receipt_matched':True}))
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('engine',type=Path,default=Path('build/engine'),nargs='?')
    test(parser.parse_args().engine.resolve())
