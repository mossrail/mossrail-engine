"""Real native level gate integration and negative regressions."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / 'build/engine'
GATE = ROOT / 'tools/mossrail_level_check.py'
PROJECT = ROOT / 'demos/portable/ronda-neon'
FIXTURE = ROOT / 'fixtures/level-check/ronda-neon.json'


def write(path, value):
    path.write_text(json.dumps(value), encoding='utf-8')


def check(root, project='game/project.json', rules='rules.json', expected=0, engine=ENGINE):
    args = [sys.executable, GATE, '--workspace', root, '--engine', engine, '--project', project]
    if rules is not None:
        args += ['--rules', rules]
    run = subprocess.run(args, capture_output=True, check=False, timeout=20)
    assert run.returncode == expected, run
    return json.loads(run.stdout if expected in (0, 1) else run.stderr), run.stdout


with tempfile.TemporaryDirectory() as test_root:
    root = Path(test_root)
    shutil.copytree(PROJECT, root / 'game')
    shutil.copyfile(FIXTURE, root / 'rules.json')
    project = root / 'game/project.json'
    spec = json.loads(project.read_text())
    rows = spec['map']
    rules = json.loads(FIXTURE.read_text())
    out, raw = check(root)
    assert check(root)[1] == raw
    assert out['sources']['project']['sha256'] == hashlib.sha256(project.read_bytes()).hexdigest()
    for route, cost in zip(out['checks'][:3], (10000, 14000, 4000)):
        witness = route['witness']
        path = witness['path']
        assert route['status'] == 'passed' and witness['cost_milli_tiles'] == cost
        assert path[0] == route['start'] and path[-1] == route['end']
        assert all(rows[y][x] == '0' for x, y in path)
        assert all(abs(x-u) + abs(y-v) == 1 for (x, y), (u, v) in zip(path, path[1:]))
    assert out['checks'][3]['actual'] == 'visible'
    assert out['checks'][4]['blocker'] == {'kind': 'solid', 'cells': [[5, 4]]}

    replay = root / 'replay'
    def native_replay(target):
        subprocess.run([ENGINE, '--project', project, '--frames', '200', '--input', project.parent / 'input.json',
                        '--out', target, '--headless', '1'], check=True, capture_output=True, timeout=25)
        return json.loads((target / 'telemetry.json').read_text())['frames']
    assert native_replay(replay)[-1]['goal'] is True

    # Real project remains valid: solid divider leaves endpoints on open cells.
    broken = [line[:10] + '2' + line[11:] for line in rows]
    write(project, {**spec, 'map': broken})
    out, _ = check(root, expected=1)
    assert out['checks'][1]['status'] == 'failed' and not out['checks'][1]['witness']['found']
    assert {'code': 'MR_LEVEL_UNREACHABLE', 'from': 'north-lookout', 'to': 'east-street'} in out['diagnostics']
    assert any(d['code'] == 'MR_LEVEL_SIGHT' and d['id'] == 'clear-street' for d in out['diagnostics'])
    assert not any(f['goal'] for f in native_replay(root / 'blocked-replay'))

    # Test external CRLF and array maps against same derived grid hash.
    (project.parent / 'terrain.txt').write_bytes(('\r\n'.join(rows) + '\r\n').encode())
    write(project, {**spec, 'map': 'terrain.txt'})
    external, _ = check(root)
    assert external['sources']['map']['path'] == 'game/terrain.txt'
    write(project, {**spec, 'map': [list(map(int, line)) for line in rows]})
    array, _ = check(root)
    assert array['model']['grid_sha256'] == external['model']['grid_sha256']

    write(project, spec)
    write(root / 'rules.json', {'version': 1, 'checkpoints': [{'id': 'solid', 'at': [0, 0]},
                                                             {'id': 'outside', 'at': [4095, 4095]}]})
    invalid, _ = check(root, expected=1)
    assert [d['reason'] for d in invalid['diagnostics']] == ['solid_tile', 'outside_map']
    assert all(r['status'] == 'skipped' for r in invalid['checks'])

    write(root / 'rules.json', {**rules, 'checkpoints': [{'id': 'spawn', 'at': [80, 120]}]})
    assert check(root, expected=2)[0]['diagnostics'][0]['code'] == 'MR_LEVEL_SCHEMA'
    (root / 'rules.json').write_text('{"version":1,"version":1}')
    assert check(root, expected=2)[0]['diagnostics'][0]['code'] == 'MR_JSON_DUPLICATE'
    write(project, {**spec, 'collision_scene': 'unmodeled.json'})
    assert check(root, rules=None, expected=2)[0]['diagnostics'][0]['code'] == 'MR_LEVEL_SCHEMA'
    write(project, {**spec, 'map': '../rules.json'})
    assert check(root, rules=None, expected=2)[0]['diagnostics'][0]['code'] == 'MR_PATH'
    write(project, {**spec, 'map': [rows[0].replace('2', '3'), *rows[1:]]})
    assert check(root, rules=None, expected=2)[0]['diagnostics'][0]['code'] == 'MR_LEVEL_SCHEMA'
    (root / 'unsafe.json').symlink_to(project)
    assert check(root, project='unsafe.json', rules=None, expected=2)[0]['diagnostics'][0]['code'] == 'MR_LEVEL_IO'
    write(project, spec)
    assert check(root, rules=None, expected=4, engine=root / 'not-built')[0]['diagnostics'][0]['code'] == 'MR_ENGINE_MISSING'

    # Same tile still produces a valid one-cell route, including visibility.
    write(project, {**spec, 'map': ['000'], 'player': {**spec['player'], 'at': [0, 0]}, 'goal': [8, 8]})
    one, _ = check(root, rules=None)
    assert one['checks'][0]['witness']['path'] == [[0, 0]]
    write(project, {**spec, 'map': ['0' * 256], 'player': {**spec['player'], 'at': [8, 8]}, 'goal': [4088, 8]})
    long, _ = check(root, rules=None)
    witness = long['checks'][0]['witness']
    assert witness['cost_milli_tiles'] == 255000 and witness['omitted'] == 208
    assert witness['head'][0] == [0, 0] and witness['tail'][-1] == [255, 0]
    assert witness['path_sha256'] == hashlib.sha256(
        (json.dumps([[x, 0] for x in range(256)], separators=(',', ':')) + '\n').encode()
    ).hexdigest()
    corner = ['020', '200', '000']
    write(project, {**spec, 'map': corner, 'player': {**spec['player'], 'at': [8, 8]}, 'goal': [24, 24]})
    write(root / 'rules.json', {'version': 1, 'sight': [
        {'id': 'corner', 'from': 'spawn', 'to': 'goal', 'expect': 'occluded'}
    ]})
    closed, _ = check(root, expected=1)
    assert closed['checks'][1]['blocker'] == {'kind': 'closed_corner', 'cells': [[1, 0], [0, 1]]}

print('Level Check: native A* witnesses, ordered checkpoints, LOS blockers, positive/blocked Ronda Neon replays, format and scope guards')
