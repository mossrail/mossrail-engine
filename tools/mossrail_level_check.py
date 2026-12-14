#!/usr/bin/env python3
"""Static navigation and tile visibility gate for native Mossrail top-down projects."""
import argparse
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile

from mossrail_document import Fault, Workspace, address, decode, encode, fail, sha

TILE = 16
SCHEMA_CODE = 'MR_LEVEL_SCHEMA'
IDENT = re.compile(r'[A-Za-z][A-Za-z0-9_.-]{0,63}\Z')
MATERIALS = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz+/'


def require(test, message):
    if not test:
        fail(SCHEMA_CODE, message)


def fields(doc, required, optional=()):
    require(type(doc) is dict and set(required) <= doc.keys() <= set(required) | set(optional),
            'Unexpected or missing rule fields.')


def point(value, label):
    require(type(value) is list and len(value) == 2 and
            all(type(v) is int and 0 <= v < 256*TILE for v in value),
            f'{label} requires two non-negative world-pixel integers (0..4095).')
    return [v // TILE for v in value]


def derive_grid(source, material_count):
    require(type(source) is list and 1 <= len(source) <= 256, 'Map must have 1..256 rows.')
    grid = []
    for row in source:
        require(type(row) in (str, list) and 1 <= len(row) <= 256 and
                (not grid or len(row) == len(grid[0])), 'Invalid map row or ragged map.')
        if type(row) is list:
            require(all(type(cell) is int and 0 <= cell <= material_count for cell in row), 'Invalid numeric map material.')
            grid.append(''.join('#' if cell else '.' for cell in row))
        else:
            require(all(cell in MATERIALS[:material_count + 1] for cell in row), 'Invalid string map material.')
            grid.append(''.join('.' if cell == '0' else '#' for cell in row))
    return grid


def free(grid, cell):
    x, y = cell
    return 0 <= y < len(grid) and 0 <= x < len(grid[0]) and grid[y][x] == '.'


def native_path(engine, temp, grid, start, goal):
    args = {'grid': grid, 'start': start, 'goal': goal, 'diagonal': 'never'}
    temp.write_bytes(encode(args))
    try:
        out = subprocess.run([str(engine), 'navigation', 'path', str(temp)],
                             stdin=subprocess.DEVNULL, capture_output=True,
                             check=False, timeout=3)
    except OSError:
        fail('MR_ENGINE_MISSING', 'Build the native Mossrail engine or pass --engine.')
    except subprocess.TimeoutExpired:
        fail('MR_ENGINE_TIMEOUT', 'Native navigation path timed out.')
    if out.returncode:
        fail('MR_LEVEL_ENGINE', 'Native navigation rejected the derived grid.')
    result = decode(out.stdout)
    cells = result['cells']
    summary = {'found': result['found'], 'cost_milli_tiles': result['cost'],
               'cells': len(cells), 'path_sha256': sha(encode(cells))}
    if len(cells) <= 48:
        summary['path'] = cells
    else:
        summary.update(head=cells[:24], tail=cells[-24:], omitted=len(cells)-48)
    return summary


def sight_blocker(grid, start, end):
    """Trace the native physics/aabb.cpp tile visibility rule with blockers."""
    x, y = start
    ex, ey = end
    dx, dy = abs(ex-x), -abs(ey-y)
    sx, sy = (1 if x < ex else -1), (1 if y < ey else -1)
    err = dx + dy
    while (x, y) != (ex, ey):
        twice, oldx, oldy = 2*err, x, y
        if twice >= dy:
            err += dy
            x += sx
        if twice <= dx:
            err += dx
            y += sy
        corner = [[x, oldy], [oldx, y]]
        if x != oldx and y != oldy and all(not free(grid, c) for c in corner):
            return {'kind': 'closed_corner', 'cells': corner}
        if [x, y] != end and not free(grid, [x, y]):
            return {'kind': 'solid', 'cells': [[x, y]]}
    return None


def rule_id(value):
    require(type(value) is str and IDENT.fullmatch(value), 'Invalid checkpoint or sight-check ID.')
    return value


def run(workspace, project, rules=None):
    raw, _ = workspace.read(project, 2*1024*1024)
    spec = decode(raw)
    require(type(spec) is dict and type(spec.get('version')) is int and spec['version'] == 1,
            'Expected a native project.json version 1.')
    require(spec.get('genre') == 'topdown-rpg' and 'dungeon' not in spec and
            'collision_scene' not in spec and 'player_collision' not in spec and
            spec.get('platforms', []) == [],
            'This gate supports static topdown-rpg tile maps without additional collision bodies.')
    require(type(spec.get('player')) is dict, 'Native project requires a player.')
    start = point(spec['player'].get('at'), 'player.at')
    goal = point(spec.get('goal'), 'goal')
    sources = {'project': {'path': project, 'sha256': sha(raw)}}
    source = spec.get('map')
    if type(source) is str:
        address(source)
        map_path = str(PurePosixPath(project).parent / source)
        map_raw, _ = workspace.read(map_path, 128*1024)
        try:
            # Match getline: split LF, remove one CR, ignore empty rows.
            lines = [line.removesuffix('\r') for line in map_raw.decode('ascii').split('\n')]
        except UnicodeError:
            fail(SCHEMA_CODE, 'External native tile map must be ASCII.')
        source = [line for line in lines if line]
        sources['map'] = {'path': map_path, 'sha256': sha(map_raw)}
    materials = spec.get('materials')
    require(type(materials) is list and 1 <= len(materials) <= 16, 'Expected 1..16 native map materials.')
    grid = derive_grid(source, len(materials))
    records = {'version': 1}
    if rules is not None:
        raw, _ = workspace.read(rules, 128*1024)
        records = decode(raw)
        sources['rules'] = {'path': rules, 'sha256': sha(raw)}
    fields(records, ('version',), ('checkpoints', 'sight', 'mission'))
    require(type(records['version']) is int and records['version'] == 1, 'Expected level check rules version 1.')
    checkpoints, sightings = records.get('checkpoints', []), records.get('sight', [])
    require(type(checkpoints) is list and len(checkpoints) <= 16, 'Use at most 16 ordered checkpoints.')
    require(type(sightings) is list and len(sightings) <= 64, 'Use at most 64 sight checks.')
    waypoints = {'spawn': start, 'goal': goal}
    order = ['spawn']
    for checkpoint in checkpoints:
        fields(checkpoint, ('id', 'at'))
        name = rule_id(checkpoint['id'])
        require(name not in waypoints, 'Duplicate or reserved checkpoint ID.')
        waypoints[name] = point(checkpoint['at'], name)
        order.append(name)
    order.append('goal')
    sight_rules = []
    unique = set()
    for sight in sightings:
        fields(sight, ('id', 'from', 'to', 'expect'))
        name, a, b = (rule_id(sight[key]) for key in ('id', 'from', 'to'))
        require(name not in unique and a in waypoints and b in waypoints, 'Duplicate sight ID or unknown waypoint.')
        require(sight['expect'] in ('visible', 'occluded'), "Sight expect must be 'visible' or 'occluded'.")
        unique.add(name)
        sight_rules.append((name, a, b, sight['expect']))
    checks, diagnostics = [], []
    invalid = [name for name in order if not free(grid, waypoints[name])]
    for name in invalid:
        x, y = waypoints[name]
        reason = 'outside_map' if not (0 <= y < len(grid) and 0 <= x < len(grid[0])) else 'solid_tile'
        diagnostics.append({'code': 'MR_LEVEL_WAYPOINT', 'id': name, 'reason': reason, 'cell': [x, y]})
    with tempfile.TemporaryDirectory(prefix='mossrail-level-') as tmp:
        temporary_query = Path(tmp) / 'path.json'
        for a, b in zip(order, order[1:]):
            leg = {'kind': 'route', 'from': a, 'to': b,
                   'start': waypoints[a], 'end': waypoints[b]}
            if a in invalid or b in invalid:
                leg.update(status='skipped')
            else:
                witness = native_path(workspace.engine, temporary_query, grid, waypoints[a], waypoints[b])
                leg.update(witness=witness, status='passed' if witness['found'] else 'failed')
                if not witness['found']:
                    diagnostics.append({'code': 'MR_LEVEL_UNREACHABLE', 'from': a, 'to': b})
            checks.append(leg)
    for name, a, b, expected in sight_rules:
        check = {'kind': 'sight', 'id': name, 'from': a, 'to': b, 'expect': expected}
        if a in invalid or b in invalid:
            check.update(status='skipped')
        else:
            blocker = sight_blocker(grid, waypoints[a], waypoints[b])
            actual = 'occluded' if blocker else 'visible'
            check.update(actual=actual, blocker=blocker, status='passed' if actual == expected else 'failed')
            if actual != expected:
                diagnostics.append({'code': 'MR_LEVEL_SIGHT', 'id': name, 'expect': expected, 'actual': actual})
        checks.append(check)
    mission = {}
    if 'mission' in records:
        from mossrail_level_mission import explore
        result = explore(grid, start, goal, records['mission'])
        mission['mission'] = result
        if result['status'] != 'solvable':
            code = {'impossible': 'MR_LEVEL_MISSION_IMPOSSIBLE', 'softlock': 'MR_LEVEL_MISSION_SOFTLOCK',
                    'inconclusive': 'MR_LEVEL_MISSION_LIMIT'}[result['status']]
            diagnostics.append({'code': code, 'status': result['status']})
    return {'schema': 1, 'ok': not diagnostics,
            'model': {'kind': 'static_tile_topdown', 'tile_px': TILE, 'movement': 'cardinal',
                      'columns': len(grid[0]), 'rows': len(grid), 'grid_sha256': sha(encode(grid))},
            **mission, 'sources': sources, 'order': order, 'waypoints': waypoints, 'checks': checks, 'diagnostics': diagnostics}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', default='.')
    parser.add_argument('--engine', default=str(Path(__file__).resolve().parents[1] / 'build' / 'engine'))
    parser.add_argument('--project', required=True)
    parser.add_argument('--rules')
    args = parser.parse_args(argv)
    try:
        with Workspace(args.workspace, args.engine, read_only=True) as workspace:
            result = run(workspace, args.project, args.rules)
    except Fault as error:
        sys.stderr.buffer.write(encode({'ok': False, 'diagnostics': [error.data]}))
        return 4 if error.data['code'].startswith('MR_ENGINE') or error.data['code'] == 'MR_LEVEL_ENGINE' else 2
    except OSError:
        sys.stderr.buffer.write(encode({'ok': False, 'diagnostics': [{'code': 'MR_LEVEL_IO', 'message': 'Cannot read level check inputs.'}]}))
        return 2
    sys.stdout.buffer.write(encode(result))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
