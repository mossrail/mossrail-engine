"""Verify a paired benchmark and check that blind cards contain no labels."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
def run():
    with tempfile.TemporaryDirectory(prefix='studio-cert-reference-') as td:
        w=Path(td);rebuilt={}
        for src in ('core/render.cpp','graphics/renderer.cpp'):
            o=w/(Path(src).stem+'.o')
            subprocess.run(['g++','-I.','-isystem','third_party','-std=c++20','-DNDEBUG','-O0',
                            '-c',src,'-o',str(o)],cwd=ROOT,check=True,capture_output=True,timeout=45)
            rebuilt[Path(src).with_suffix('.o')]=o
        units=('audio','author','cli','core','game','graphics','navigation','parsers','physics','templates')
        objs=sorted(x.relative_to(ROOT).with_suffix('.o') for k in units for x in (ROOT/k).glob('*.cpp'))
        ref=w/'engine-reference'
        subprocess.run(['g++','-static','-o',str(ref),*(str(rebuilt.get(x,ROOT/'build'/x)) for x in objs),'-lz'],
                       check=True,capture_output=True,cwd=ROOT,timeout=30)
        return subprocess.run([sys.executable,'tools/mossrail_studio_certification.py','--plan',
                               'fixtures/studio-grade/certification/local-pair.json','--reference-engine',str(ref),
                               '--reference-sha256',sha256(ref.read_bytes()).hexdigest(),'--zip'],
                               cwd=ROOT,check=True,capture_output=True,timeout=100).stdout
def main():
    p=argparse.ArgumentParser();p.add_argument('--verified-run',type=Path);p.add_argument('--evidence',type=Path);a=p.parse_args()
    b=a.verified_run.read_bytes() if a.verified_run else run()
    z=ZipFile(BytesIO(b));assert z.testzip() is None;d=json.loads(z.read('report.json'))
    assert not d['external_certification'] and not d['subjective_assessment']['available'] and d['agent_resources'] is None
    assert d['local_controlled_gate'] and set(d['scenes'])=={'ronda-neon','platformer'}
    assert d['reference_build_sha256']!=d['candidate_build_sha256']
    m=d['reviewer_card_mapping'];blind=ZipFile(BytesIO(z.read('blind-art-packet.zip')))
    assert set(blind.namelist())=={f'{k}.png' for k in m}|{'rubric.json'} and len(m)==4
    rubric=json.loads(blind.read('rubric.json'));assert sorted(m)==rubric['cards']
    assert 'operator_decoding_key' not in json.dumps(rubric)
    for s,v in d['scenes'].items():
        assert v['controllable_stability']['native_goal_observed']
        assert v['controllable_stability']['telemetry_equivalent'] and v['controllable_stability']['art_pixels_equivalent']
        assert v['execution_order']==[['reference','candidate'],['candidate','reference']]
        zipped=[]
        for arm,run_set in v['raw_runs'].items():
            assert len(run_set)==2
            png=blind.read(v['operator_decoding_key'][arm]+'.png')
            assert not Image.open(BytesIO(png)).info and sha256(png).hexdigest()==run_set[0]['screenshot_sha256']
            for i,r in enumerate(run_set):
                t=z.read(f'raw/{s}-{i}-{arm}.telemetry.json');zipped.append(sha256(t).hexdigest())
                assert zipped[-1]==r['telemetry_sha256'] and len(r['timings_ns'])==220
        assert len(set(zipped))==1
    if a.evidence:
        a.evidence.mkdir(parents=True,exist_ok=True)
        (a.evidence/'benchmark.zip').write_bytes(b)
        (a.evidence/'blind-art-packet.zip').write_bytes(z.read('blind-art-packet.zip'))
    print(json.dumps({'verified':True,'paired_projects':2,'native_replays':8,'blind_art_cards':4,
                      'same_native_telemetry':True,'same_last_frame_pixels':True,
                      'human_ratings_collected':False,'spent_tokens_measured':False,'external_certification':False}))
if __name__=='__main__':main()
