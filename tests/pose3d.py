#!/usr/bin/env python3
"""Check actual JSON CLI; a temporary standalone CLI can also dispatch pose3d."""
import copy
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

exe = Path(sys.argv[1]).resolve()
fixture = Path(__file__).resolve().parents[1] / 'demos/pose3d/arm.json'
doc = json.loads(fixture.read_text())

def run(path, times=(), valid=True, extra=()):
    args = [str(exe), 'pose3d', 'sample', '--in', str(path)]
    for t in times:
        args += ['--time', str(t)]
    p = subprocess.run(args+list(extra)+['--json'], capture_output=True, text=True)
    if valid:
        assert p.returncode == 0 and p.stdout, (p.returncode, p.stderr)
        return json.loads(p.stdout)
    assert p.returncode == 1 and p.stderr and not p.stdout, (p.returncode, p.stdout, p.stderr)
    return p.stderr

def close(got, expected):
    assert len(got) == len(expected) and all(abs(a-b)<1e-9 for a,b in zip(got,expected)), (got,expected)

a = run(fixture,[0,.5,1,2,2.5,-.5,-2])
assert a['matrix']=='column-major'
assert [j['id'] for j in a['joints']]==['hand','shoulder','root']
assert [s['time'] for s in a['samples']]==[0,.5,1,0,.5,1.5,0]
s0,smid,s1,*_ = a['samples']
close(s0['world'][0][12:15],[2,1,0])
close(smid['world'][0][12:15],[2+math.sqrt(2),1+math.sqrt(2),0])
close(s1['world'][0][12:15],[4,3,0])
close(smid['local'][1]['rotation'],[0,0,math.sin(math.pi/8),math.cos(math.pi/8)])
close(smid['local'][0]['scale'],[1,1,1])
close(s1['local'][0]['scale'],[.8,1,1])
close(s1['world'][0][:4],[0,.8,0,0])
close(a['samples'][-2]['world'][0][12:15],smid['world'][0][12:15])
for s in a['samples']:
    for w in s['world']:
        close(w[3:16:4], [0,0,0,1])
run(fixture, [], valid=False)
run(fixture, ['nan'], valid=False)
run(fixture, ['1e309'], valid=False)
run(fixture, [.2], valid=False, extra=['--in',str(fixture)])
run(fixture, [0]*257, valid=False)

with tempfile.TemporaryDirectory(prefix='oficina-pose3d-') as d:
    path = Path(d)/'proof.json'
    def test(value,times=(.5,),valid=True):
        path.write_text(json.dumps(value))
        return run(path,times,valid)
    variant = copy.deepcopy(doc)
    variant['loop']=False
    b=test(variant,[-1,4])
    assert [s['time'] for s in b['samples']]==[0,2]
    close(b['samples'][1]['world'][0][12:15], [2,1,0])
    # Opposite quaternion signs encode the same rotation. Verify shortest path
    # and normalized output; a bad interpolator flips/spins or reaches zero.
    variant['tracks'][1]['rotation']['keys'][1][1]=[0,0,-1e308,-1e308]
    c=test(variant)
    close(c['samples'][0]['world'][0][12:15],[2+math.sqrt(2),1+math.sqrt(2),0])
    q=c['samples'][0]['local'][1]['rotation']
    assert abs(sum(x*x for x in q)-1)<1e-12
    # Nested rotated, non-uniformly scaled parent; a matrix is not reconstructed
    # from world TRS (which would incorrectly discard the inherited shear).
    variant['joints'][2]['rest']={'scale':[2,1,3]}
    s=test(variant)['samples'][0]
    close(s['world'][0][12:15],[2+2*math.sqrt(2),1+math.sqrt(2),0])
    hand=s['world'][0]
    assert abs(sum(hand[i]*hand[4+i] for i in range(3)))>0.1
    # Untouched channels use rest, present channels hold endpoint keys, STEP
    # switches at the exact key (not just after it).
    variant['tracks'][0]['translation']['keys']=[[.8,[7,1,0]],[1.2,[9,1,0]]]
    s=test(variant,[0,.8,1,1.2,1.9])['samples']
    assert [e['local'][2]['translation'][0] for e in s]==[7,7,8,9,9]
    bad=[]
    for mutate in [
        lambda x: x['joints'][2].update(parent='hand'),
        lambda x: x['joints'][2].update(parent='unknown'),
        lambda x: x['joints'][2].update(id='hand'),
        lambda x: x['joints'][2].update(rest={'rotation':[0,0,0,0]}),
        lambda x: x['tracks'][1]['rotation'].update(interpolation='cubic'),
        lambda x: x['tracks'][1]['rotation']['keys'].append([2,[0,0,0,1]]),
        lambda x: x['tracks'][1]['rotation']['keys'].__setitem__(1,[3,[0,0,0,1]]),
        lambda x: x['tracks'][1].update(joint='root'),
        lambda x: x.update(duration=0),
        lambda x: x.update(loop=1),
        lambda x: x.update(typo=True),
        lambda x: x['tracks'][1]['rotation'].update(keys=[]),
    ]:
        b=copy.deepcopy(doc); mutate(b); bad.append(b)
    for b in bad: test(b,valid=False)
    # Deep unordered hierarchy uses an iterative walk, never recursion.
    deep={'version':1,'duration':1,'joints':[{'id':str(i),'parent':str(i+1),'rest':{'translation':[1,0,0]}} for i in range(900)]+[{'id':'900'}]}
    assert test(deep)['samples'][0]['world'][0][12]==900
    # Overflow in composition is rejected before JSON can substitute nulls.
    deep['joints']=[{'id':'a','rest':{'scale':[1e300,1,1]}},{'id':'b','parent':'a','rest':{'scale':[1e300,1,1]}}]
    assert 'overflow' in test(deep,valid=False)
print('pose3d: validated clip parsing, STEP/LERP/SLERP, local/world hierarchy, wrapping, edge cases and rejection')
