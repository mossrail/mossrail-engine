"""Run a small deterministic native probe against authored static scene AABBs."""
from pathlib import Path
import subprocess
import tempfile

from mossrail_document import decode, encode, fail, obj, _num, RPC_LIMIT, isolated_native


def vector(value, bounds, field):
    if not isinstance(value, list) or len(value) != len(bounds) or any(
        type(v) not in (float, int) or not lo <= v <= hi
        for v, (lo, hi) in zip(value, bounds)
    ):
        fail('MR_ARGUMENT', f'Invalid {field} dimensions or values.')
    return value


def run(engine, world, probe, native_pin=None):
    obj(probe, ('box','velocity','layer','mask','ticks'), ('box','velocity'))
    box = vector(probe['box'], [(-1e7,1e7)]*2+[(.001,1e6)]*2, 'probe.box')
    velocity = vector(probe['velocity'], [(-10000,10000)]*2, 'probe.velocity')
    ticks = _num(probe.get('ticks',30), 1, 120, 'probe.ticks')
    layer = _num(probe.get('layer',1), 1, 0xffffffff, 'probe.layer')
    mask = _num(probe.get('mask',0xffffffff), 0, 0xffffffff, 'probe.mask')
    colliders = [(n['id'], n['collider2d_world']) for n in world if 'collider2d_world' in n]
    if len(colliders) > 63:
        fail('MR_LIMIT','Physics preview accepts at most 63 static colliders.')
    bodies = [{'id':1,'box':box,'velocity':velocity,'layer':layer,'mask':mask,
               'friction':0,'restitution':0,'mass':1}]
    ids = []
    for i,(node, collider) in enumerate(colliders, 2):
        bodies.append({'id':i,'mass':0,**collider})
        ids.append({'physics_id':i,'node':node})
    spec={'config':{'gravity':[0,0],'substeps':1,'hz':60,'speed_limit':20000},
          'bodies':bodies,'ticks':ticks,'sample_every':1}
    if native_pin is not None:
        native = isolated_native(engine,native_pin,'rigid-2d-preview',spec)
    else:
        with tempfile.TemporaryDirectory(prefix='mossrail-probe-') as tmp:
            file=Path(tmp)/'probe.json'
            file.write_bytes(encode(spec))
            try:
                p=subprocess.run([str(engine),'rigid-2d',str(file)],stdin=subprocess.DEVNULL,
                                 capture_output=True,timeout=10,check=False)
            except FileNotFoundError:
                fail('MR_ENGINE_MISSING','Build the native engine with make or supply --engine.')
            except subprocess.TimeoutExpired:
                fail('MR_ENGINE_TIMEOUT','Native rigid-2d probe exceeded ten seconds.')
        if p.returncode:
            fail('MR_PHYSICS_PREVIEW',p.stderr.decode('utf-8',errors='replace').strip()[:400])
        native = decode(p.stdout)
    samples = []
    for frame in native['samples']:
        character = next(body for body in frame['bodies'] if body['id']==1)
        samples.append({'tick':frame['tick'],'box':character['box'],'velocity':character['velocity'],
                        'contacts':[c for c in frame['contacts'] if c['a']==1 or c['b']==1],
                        'saturated':frame['saturated']})
    result={'schema':1,'hz':native['hz'],'probe_id':1,'collider_ids':ids,'samples':samples}
    # Keep the MCP envelope bounded too: the result is returned in both text
    # and structured form there. Do not silently truncate the replay.
    if len(encode(result))>RPC_LIMIT//3:
        fail('MR_LIMIT','Physics preview replay exceeded the report budget; use fewer ticks.')
    return result
