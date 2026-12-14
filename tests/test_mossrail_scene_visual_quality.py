#!/usr/bin/env python3
"""Exercise native quality gates against owned fixtures and isolated mutations."""
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / 'build/engine'
TOOL = ROOT / 'tools/mossrail_scene_visual_quality.py'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(path, doc):
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')


def command(root, filename, status):
    cmd = [sys.executable, TOOL, '--workspace', root, '--engine', ENGINE, '--contract', filename]
    result = subprocess.run(cmd, capture_output=True, timeout=40, check=False)
    assert result.returncode == status, result
    assert not result.stderr, result.stderr
    return json.loads(result.stdout)


def codes(result):
    return {r['code'] for r in result['diagnostics']}


def check(root, contract, status):
    write(root / 'contract.json', contract)
    return command(root, 'contract.json', status)


ronda = read(ROOT / 'fixtures/visual-quality/ronda-neon.json')
mesa = read(ROOT / 'fixtures/visual-quality/clareira.json')
base = command(ROOT, 'fixtures/visual-quality/ronda-neon.json', 0)
assert base['backend'] == 'native_cpu' and base['shader_support'] == 'not_supported'
assert base['samples'][0]['resolution'] == [320, 180]
assert {r['id'] for r in base['samples'][0]['entities']} == {'player', 'keeper'}
assert base['dependencies']['textures'] >= 3
assert command(ROOT, 'fixtures/visual-quality/clareira.json', 0)['samples'][0]['resolution'] == [480, 270]

with tempfile.TemporaryDirectory(prefix='mossrail-visual-quality-test-') as temp:
    temp = Path(temp)
    p = temp / ronda['scene']
    p.parent.parent.mkdir(parents=True)
    shutil.copytree(ROOT / ronda['scene'].rsplit('/', 1)[0], p.parent)
    project = read(p)
    mirror = copy.deepcopy(project)
    mirror['player'].pop('amplitude', None)
    mirror['player'].pop('effect', None)
    mirror['actors'].append({'id': 'mirror', 'at': mirror['player']['at'], 'sprite': mirror['player']['sprite']})
    write(p, mirror)
    shadow = copy.deepcopy(ronda)
    shadow['expectations'].append({'entity': 'mirror', 'sample': 0, 'max_overlap_permille': 0})
    obscured = check(temp, shadow, 1)
    assert codes(obscured) == {'MR_VQ_INVISIBLE', 'MR_VQ_OVERLAP'}
    assert all(d['entity'] == 'mirror' for d in obscured['diagnostics'])
    assert next(r for r in obscured['diagnostics'] if r['code'] == 'MR_VQ_INVISIBLE')['reason'] == 'occluded'

    clipped = copy.deepcopy(project)
    clipped['actors'][0]['at'] = [320, 120]
    write(p, clipped)
    edge = check(temp, ronda, 1)
    assert codes(edge) == {'MR_VQ_CLIPPING'}
    assert edge['diagnostics'][0]['entity'] == 'keeper'
    assert edge['diagnostics'][0]['observed_pixels'] > 0
    assert edge['diagnostics'][0]['total_pixels'] > edge['diagnostics'][0]['observed_pixels']

    invisible = copy.deepcopy(project)
    actor_sprite = read(p.parent / project['sprites']['keeper'])
    for frame in actor_sprite['frames']:
        frame['pixels'] = ['.' * len(row) for row in frame['pixels']]
    invisible['sprites']['keeper'] = actor_sprite
    write(p, invisible)
    empty = check(temp, ronda, 1)
    assert codes(empty) == {'MR_VQ_INVISIBLE'} and empty['diagnostics'][0]['reason'] == 'empty_silhouette'

    missing_atlas = copy.deepcopy(project)
    missing_atlas['materials'][0]['atlas'] = 'unavailable-atlas.json'
    write(p, missing_atlas)
    texture = check(temp, ronda, 1)
    assert codes(texture) == {'MR_VQ_TEXTURE_MISSING'} and texture['diagnostics'][0]['pointer'] == '/materials/0/atlas'
    assert not texture['samples']

    material = copy.deepcopy(project)
    material['materials'][0]['ramp'] = 'nonexistent'
    write(p, material)
    error = check(temp, ronda, 1)
    assert codes(error) == {'MR_VQ_MATERIAL_INVALID'} and 'unknown material art ramp' in error['diagnostics'][0]['message']

    material['materials'][0]['shader'] = 'uncompiled.wgsl'
    write(p, material)
    unsupported = check(temp, ronda, 1)
    assert codes(unsupported) == {'MR_VQ_SHADER_UNSUPPORTED'}
    assert unsupported['diagnostics'][0]['pointer'] == '/materials/0/shader'

    p = temp / mesa['scene']
    p.parent.mkdir(parents=True)
    clareira = read(ROOT / mesa['scene'])
    shifted = copy.deepcopy(clareira)
    shifted['nodes'][0]['local']['position'] = [1800, 0]
    write(p, shifted)
    misses = check(temp, mesa, 1)
    assert codes(misses) == {'MR_VQ_VIEWPORT_MISS'}
    assert {d['entity'] for d in misses['diagnostics']} == {'Onça', 'Batedora'}
    del clareira['visual']['sprites']['Onça']['data']
    write(p, clareira)
    embedded = check(temp, mesa, 1)
    assert codes(embedded) == {'MR_VQ_TEXTURE_MISSING'}
    clareira['visual']['sprites']['Onça']['data'] = 'data:image/png;base64,A===B'
    write(p, clareira)
    corrupt = check(temp, mesa, 1)
    assert codes(corrupt) == {'MR_VQ_TEXTURE_INVALID'}

    # Compose an existing owned pixel asset, without producing new art.
    studio_file = temp / 'study.scene.json'
    shutil.copyfile(ROOT / 'fixtures/workshop/paper.png', temp / 'paper.png')
    study = {'version': 1, 'id': 'paper-qa', 'size': [11, 11], 'base': 'paper.png',
             'materials': [{'id': 'paper', 'role': 'paper', 'color': '#dddddd',
                            'polygons': [[[0, 0], [11, 0], [11, 11], [0, 11]]]}]}
    studio = {'schema': ronda['schema'], 'mode': 'studio', 'scene': studio_file.name, 'samples': [0]}
    write(studio_file, study)
    painted = check(temp, studio, 0)
    assert painted['samples'][0]['material_roles'][0]['id'] == 'paper'
    assert painted['dependencies']['textures'] == 1
    invalid = copy.deepcopy(study)
    invalid['materials'].append(copy.deepcopy(invalid['materials'][0]))
    write(studio_file, invalid)
    assert codes(check(temp, studio, 1)) == {'MR_VQ_MATERIAL_INVALID'}
    write(studio_file, {**study, 'base': 'absent.png'})
    assert codes(check(temp, studio, 1)) == {'MR_VQ_TEXTURE_MISSING'}
    write(studio_file, {**study, 'base': 'wrong.png'})
    (temp / 'wrong.png').write_bytes(b'not a png')
    assert codes(check(temp, studio, 1)) == {'MR_VQ_TEXTURE_INVALID'}

print(json.dumps({'runtime_coverage': True, 'studio_materials': True, 'mesa_viewport': True,
                  'missing_invalid_textures': True, 'shader_support': 'not_supported',
                  'fixture_assets': 'existing'}, sort_keys=True))
