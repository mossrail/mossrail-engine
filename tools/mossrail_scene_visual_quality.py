#!/usr/bin/env python3
"""Bounded checks using native CPU scene and runtime render receipts."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from asset_inventory import InventoryError, descend, file_fd, project_root
from scene_dependencies import Audit, pointer, ref_path, strict_json

SCHEMA = 'mossrail.scene-visual-quality/v1'
MAX_FILE = 16 * 1024 * 1024
MAX_BYTES = 64 * 1024 * 1024
MAX_INPUT = 128 * 1024
MODE_MAX = {'runtime': 239, 'studio': 3599, 'mesa': 120_000}
TEXTURES = {'image-png', 'runtime-atlas', 'runtime-sprite', 'runtime-sprite-ascii'}
SHADERS = {'shader', 'shaders', 'shader_graph', 'shaderGraph', 'vertex_shader', 'fragment_shader', 'wgsl', 'glsl'}


class Invalid(ValueError):
    pass


class NativeError(ValueError):
    def __init__(self, code, message, sample=None):
        super().__init__(message)
        self.code, self.sample = code, sample


def need(valid, msg):
    if not valid:
        raise Invalid(msg)


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def read(root, path, maximum):
    parts = ref_path(path)
    with descend(root, parts[:-1]) as parent, file_fd(parent, parts[-1]) as (fd, stat):
        need(0 < stat.st_size <= maximum, 'Input file is empty or exceeds its byte budget.')
        result = bytearray()
        while len(result) < stat.st_size:
            data = os.read(fd, min(256 * 1024, stat.st_size - len(result)))
            need(bool(data), 'Input changed during read.')
            result.extend(data)
    return bytes(result)


def validate(contract):
    base = {'schema', 'mode', 'scene', 'samples'}
    need(type(contract) is dict and base <= contract.keys() <= base | {'input', 'expectations'},
         'Unexpected or missing visual contract fields.')
    mode = contract['mode']
    need(contract['schema'] == SCHEMA and type(mode) is str and mode in MODE_MAX,
         'Unsupported visual contract version or mode.')
    need(type(contract['scene']) is str and contract['scene'].lower().endswith('.json'),
         'Scene must be a workspace-relative JSON document.')
    ref_path(contract['scene'])
    need('input' not in contract or mode == 'runtime', 'Replay input is only valid in runtime mode.')
    if 'input' in contract:
        ref_path(contract['input'])
    samples = contract['samples']
    need(type(samples) is list and 1 <= len(samples) <= 4 and
         all(integer(t, 0, MODE_MAX[mode]) for t in samples) and len(set(samples)) == len(samples),
         'Use one to four distinct samples in the supported range.')
    need(mode != 'runtime' or sum(t + 1 for t in samples) <= 400, 'Aggregate replay exceeds 400 frames.')
    expectations = contract.get('expectations', [])
    need(type(expectations) is list and len(expectations) <= 128 and (mode != 'studio' or not expectations),
         'Use up to 128 runtime/Mesa expectations; Studio has no per-sprite coverage contract.')
    seen = set()
    for rule in expectations:
        required = {'sample', 'entity'}
        options = ({'min_visible_pixels', 'max_clipped_permille', 'max_overlap_permille', 'allow_fog'}
                   if mode == 'runtime' else set())
        need(type(rule) is dict and required <= rule.keys() <= required | options and
             type(rule['sample']) is int and rule['sample'] in samples and type(rule['entity']) is str and
             1 <= len(rule['entity']) <= 128 and rule['entity'].isprintable(), 'Invalid sprite expectation.')
        key = (rule['sample'], rule['entity'])
        need(key not in seen, 'Duplicate sprite expectation.')
        seen.add(key)
        for key in ('max_clipped_permille', 'max_overlap_permille'):
            need(key not in rule or integer(rule[key], 0, 1000), 'Expected per-mille budget in the range 0..1000.')
        need('min_visible_pixels' not in rule or integer(rule['min_visible_pixels'], 1, 57600),
             'Minimum visible pixels must be in 1..57600.')
        need('allow_fog' not in rule or type(rule['allow_fog']) is bool, 'allow_fog must be Boolean.')
    return mode, samples, expectations


def shader_fields(document):
    # Recognize explicit shader requests, not user text or arbitrary metadata.
    locations = [('', document)]
    visual = document.get('visual')
    if type(visual) is dict:
        locations.append(('/visual', visual))
    for prefix, owner in list(locations):
        for section in ('materials', 'sprites', 'layers'):
            collection = owner.get(section)
            rows = (enumerate(collection) if type(collection) is list else
                    collection.items() if type(collection) is dict else ())
            for label, row in rows:
                if type(row) is dict:
                    locations.append((prefix + pointer((section, label)), row))
        tiles = owner.get('map')
        if type(tiles) is dict:
            locations.append((prefix + '/map', tiles))
    return [prefix + pointer((key,)) for prefix, owner in locations for key in sorted(SHADERS.intersection(owner))]


def runtime_dependencies(graph, root, scene, doc, input_path):
    def visit(value, loc, role, external=False):
        if type(value) is str:
            if external:
                graph.visit(value, role, scene, loc)
            else:
                graph.target(scene, loc, value, role)

    def sprite(source, location):
        if type(source) is str:
            visit(source, location, 'runtime-sprite')
            prefix = scene.rpartition('/')[0]
            target = '/'.join(filter(bool, (prefix, source)))
            if target not in graph.nodes:
                return
            try:
                source = strict_json(read(root, target, MAX_FILE))
            except (ValueError, OSError, InventoryError, UnicodeError, RecursionError):
                # A versioned atlas/sprite can only be JSON in this gate.
                # Native validation will reject any copied malformed data.
                return
        if type(source) is dict and 'cels' not in source and type(source.get('frames')) is list:
            for idx, frame in enumerate(source['frames'][:256]):
                if type(frame) is dict:
                    visit(frame.get('ascii'), (*location, 'frames', idx, 'ascii'), 'runtime-sprite-ascii')

    for field in ('map', 'visual_map', 'collision_scene', 'loot'):
        visit(doc.get(field), (field,), 'runtime-data')
    materials = doc.get('materials')
    if type(materials) is list:
        for idx, obj in enumerate(materials[:16]):
            if type(obj) is dict:
                visit(obj.get('atlas'), ('materials', idx, 'atlas'), 'runtime-atlas')
    sprites = doc.get('sprites')
    if type(sprites) is dict:
        for name, source in list(sprites.items())[:64]:
            sprite(source, ('sprites', name))
    sfx = doc.get('sfx')
    if type(sfx) is dict:
        for name, value in list(sfx.items())[:32]:
            visit(value, ('sfx', name), 'runtime-data')
    music = doc.get('music')
    if type(music) is dict and type(music.get('tracks')) is list:
        for idx, value in enumerate(music['tracks'][:4]):
            visit(value, ('music', 'tracks', idx), 'runtime-data')
    if input_path is not None:
        visit(input_path, ('input',), 'runtime-input', external=True)


def native(engine, args, staging, sample=None):
    try:
        result = subprocess.run([str(engine), *map(str, args)], cwd=staging, stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=25, check=False)
    except subprocess.TimeoutExpired:
        raise NativeError('MR_VQ_NATIVE_TIMEOUT', 'Native quality probe exceeded its runtime budget.', sample) from None
    except OSError:
        raise NativeError('MR_VQ_ENGINE', 'Trusted local Mossrail executable could not be started.', sample) from None
    if result.returncode:
        detail = (result.stderr or result.stdout).decode('utf-8', 'replace').replace(str(staging) + '/', '')
        folded = detail.casefold()
        if 'material' in folded or 'tile frame:' in folded:
            code = 'MR_VQ_MATERIAL_INVALID'
        elif 'png' in folded or 'base64' in folded or 'folha não comporta' in folded:
            code = 'MR_VQ_TEXTURE_INVALID'
        else:
            code = 'MR_VQ_NATIVE_REJECTED'
        raise NativeError(code, ' '.join(detail.split())[:350] or 'Native engine rejected the document.', sample)
    return result.stdout


def receipt(path):
    need(path.is_file() and 0 < path.stat().st_size <= MAX_FILE, 'Missing or oversized native receipt.')
    return strict_json(path.read_bytes())


def runtime_metrics(result, rules, sample, emit):
    need(type(result) is dict and result.get('version') == 1 and result.get('frame') == sample and
         type(result.get('entities')) is list, 'Unexpected native visual probe receipt.')
    rows = {row['id']: row for row in result['entities']}
    counts = ('drawn_pixels_in_canvas', 'topmost_sprite_pixels', 'covered_by_other_sprites', 'clipped_pixels')
    for rule in rules:
        entity = rule['entity']
        if entity not in rows:
            emit('MR_VQ_ENTITY_MISSING', 'Expected actor missing from native probe.', sample=sample, entity=entity)
            continue
        row = rows[entity]
        need(all(integer(row.get(k), 0, 100_000_000) for k in counts) and
             type(row.get('filtered_by_fog_of_war')) is bool, 'Malformed native raster coverage.')
        inside, visible, overlap, clip = (row[k] for k in counts)
        need(inside == visible + overlap, 'Inconsistent native raster coverage.')
        if row['filtered_by_fog_of_war']:
            if not rule.get('allow_fog', False):
                emit('MR_VQ_UNEXPECTED_FOG', 'Expected actor filtered by fog of war.', sample=sample, entity=entity)
            continue
        if visible < rule.get('min_visible_pixels', 1):
            why = 'occluded' if inside else 'offscreen_or_clipped' if clip else 'empty_silhouette'
            emit('MR_VQ_INVISIBLE', 'Unexpected loss of visible sprite pixels.', sample=sample, entity=entity,
                 visible=visible, reason=why)
        limit = rule.get('max_clipped_permille')
        if limit is not None and clip * 1000 > limit * (inside + clip):
            emit('MR_VQ_CLIPPING', 'Native silhouette clipping exceeds the expected budget.', sample=sample, entity=entity,
                 observed_pixels=clip, total_pixels=inside + clip, limit_permille=limit)
        limit = rule.get('max_overlap_permille')
        if limit is not None and overlap * 1000 > limit * inside:
            emit('MR_VQ_OVERLAP', 'Other actor sprites obscure too many pixels.', sample=sample, entity=entity,
                 observed_pixels=overlap, total_pixels=inside, limit_permille=limit)
    return {'sample': sample, 'resolution': result.get('resolution'), 'entities': result['entities']}


def mesa_metrics(result, rules, sample, emit):
    need(type(result) is dict and result.get('schema') == 1 and result.get('time_ms') == sample and
         type(result.get('layers')) is list, 'Unexpected Mesa render receipt.')
    layers = {row['id']: row for row in result['layers']}
    for rule in rules:
        entity = rule['entity']
        if entity not in layers:
            emit('MR_VQ_ENTITY_MISSING', 'Expected node has no rendered Mesa sprite.', sample=sample, entity=entity)
        elif layers[entity].get('intersects_view') is not True:
            emit('MR_VQ_VIEWPORT_MISS', 'Expected sprite does not intersect the Mesa camera viewport.',
                 sample=sample, entity=entity)
    return {'sample': sample, 'resolution': [result.get('width'), result.get('height')], 'layers': result['layers']}


def run(workspace, engine, contract):
    diagnostics = []
    result = {'schema': SCHEMA, 'ok': False, 'mode': None, 'scene': None, 'backend': 'native_cpu',
              'shader_support': 'not_supported', 'samples': [], 'source_sha256': None,
              'dependencies': {'files': 0, 'references': 0, 'textures': 0, 'embedded_textures': 0}, 'diagnostics': diagnostics}

    def emit(code, message, **where):
        diagnostics.append({'code': code, 'severity': 'error', 'message': message, **where})

    try:
        mode, samples, expectations = validate(contract)
        scene = contract['scene']
        result.update(mode=mode, scene=scene)
        engine = Path(engine).resolve()
        with project_root(workspace) as root, tempfile.TemporaryDirectory(prefix='mossrail-vq-') as td:
            staging = Path(td)
            original = read(root, scene, MAX_FILE)
            doc = strict_json(original)
            need(type(doc) is dict, 'Scene document must be an object.')
            result['source_sha256'] = hashlib.sha256(original).hexdigest()
            for path in shader_fields(doc):
                emit('MR_VQ_SHADER_UNSUPPORTED', 'This native CPU renderer has no authored shader contract.', pointer=path)
            deps = Audit(root, 384, 768, MAX_BYTES)
            deps.visit(scene, 'studio' if mode == 'studio' else 'vq-document', scene, ())
            embedded_textures = 0
            if mode == 'runtime':
                runtime_dependencies(deps, root, scene, doc, contract.get('input'))
            elif mode == 'mesa':
                visual = doc.get('visual')
                sprites = visual.get('sprites') if type(visual) is dict else None
                if type(sprites) is dict:
                    for name, sprite in sprites.items():
                        data = sprite.get('data') if type(sprite) is dict else None
                        if type(data) is not str or not data.startswith('data:image/png;base64,') or data.endswith(','):
                            emit('MR_VQ_TEXTURE_MISSING', 'Mesa sprite needs an embedded PNG source.',
                                 pointer=pointer(('visual', 'sprites', name, 'data')))
                        else:
                            embedded_textures += 1
            by_location = {(edge['source'], edge['pointer']): edge for edge in deps.edges}
            result['dependencies'] = {'files': len(deps.nodes), 'references': len(deps.edges),
                                      'textures': sum(edge['kind'] in TEXTURES for edge in deps.edges),
                                      'embedded_textures': embedded_textures}
            for error in deps.errors:
                edge = by_location.get((error['file'], error['pointer']), {})
                texture = edge.get('kind') in TEXTURES
                code = ('MR_VQ_TEXTURE_MISSING' if texture and error['code'] == 'MR_DEP_MISSING' else
                        'MR_VQ_TEXTURE_INVALID' if texture and error['code'] == 'MR_DEP_TYPE' else 'MR_VQ_DEPENDENCY')
                emit(code, error['message'], cause=error['code'], file=error['file'], pointer=error['pointer'],
                     target=edge.get('target'))
            if not diagnostics:
                # Run the native renderer on verified immutable copies, never
                # on mutable path references from the input workspace.
                total = 0
                for path, (metadata, _) in sorted(deps.nodes.items()):
                    data = read(root, path, MAX_FILE)
                    total += len(data)
                    need(total <= MAX_BYTES, 'Native staging exceeds the byte budget.')
                    digest = hashlib.sha256(data).hexdigest()
                    need(digest == metadata['sha256'] and (path != scene or digest == result['source_sha256']),
                         'Dependency changed between audit and native staging.')
                    staged = staging / path
                    staged.parent.mkdir(parents=True, exist_ok=True)
                    staged.write_bytes(data)
                if mode == 'runtime':
                    args = ['--validate', staging / scene]
                    if 'input' in contract:
                        args += ['--input', staging / contract['input']]
                    native(engine, args, staging)
                for sample in sorted(samples):
                    rules = [r for r in expectations if r['sample'] == sample]
                    # The native API requires a new output directory. Reserve
                    # it outside the staged input tree in case of name collisions.
                    with tempfile.TemporaryDirectory(prefix='mossrail-vq-output-') as output:
                        out = Path(output) / 'render'
                        if mode == 'runtime':
                            args = ['--project', staging / scene, '--frames', sample + 1, '--out', out, '--capture', 1,
                                    '--scale', 1, '--visual-frame', sample]
                            if 'input' in contract:
                                args += ['--input', staging / contract['input']]
                            native(engine, args, staging, sample)
                            item = runtime_metrics(receipt(out / 'visual.json'), rules, sample, emit)
                        elif mode == 'mesa':
                            native(engine, ['scene-visual', 'render', staging / scene, '--out', out, '--time-ms', sample],
                                   staging, sample)
                            item = mesa_metrics(receipt(out / 'render.json'), rules, sample, emit)
                        else:
                            native(engine, ['scene', 'paint', '--in', staging / scene, '--out', out, '--tick', sample],
                                   staging, sample)
                            meta = receipt(out / 'scene.json')
                            item = {'sample': sample, 'resolution': meta['size'], 'material_roles': meta['material_roles']}
                        result['samples'].append(item)
    except NativeError as e:
        emit(e.code, str(e), sample=e.sample)
    except InventoryError as e:
        emit('MR_VQ_PATH', str(e), cause=e.code)
    except OSError as e:
        emit('MR_VQ_SOURCE', 'Cannot read or stage an audited local source.', errno=e.errno)
    except (Invalid, ValueError, RecursionError, KeyError, TypeError) as e:
        emit('MR_VQ_INPUT', str(e)[:250])
    result['ok'] = not diagnostics
    return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workspace', default='.')
    p.add_argument('--engine', default=str(Path(__file__).resolve().parents[1] / 'build/engine'))
    p.add_argument('--contract', required=True, help='Workspace-relative contract JSON.')
    a = p.parse_args(argv)
    try:
        with project_root(a.workspace) as fd:
            contract = strict_json(read(fd, a.contract, MAX_INPUT))
    except (InventoryError, ValueError, OSError, RecursionError):
        print(json.dumps({'schema': SCHEMA, 'ok': False,
                          'diagnostics': [{'code': 'MR_VQ_INPUT', 'severity': 'error',
                                           'message': 'Cannot read strict visual contract JSON.'}]}))
        return 2
    result = run(a.workspace, a.engine, contract)
    print(json.dumps(result, sort_keys=True, separators=(',', ':')))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
