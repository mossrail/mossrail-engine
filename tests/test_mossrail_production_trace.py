"""Requirement, artifact, regression and local Git integration for production traces."""
import copy
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from mossrail_production_trace import verify  # noqa: E402


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def init(root):
    for directory in ('docs', 'core', 'tests', 'scenes', 'assets'):
        (root / directory).mkdir()
    for path in ('docs/REQUIREMENTS.json', 'MOSSRAIL_SPECIFICATION.md'):
        shutil.copyfile(ROOT / path, root / path)
    for path, data in {
        'core/engine.cpp': b'int engine() { return 1; }\n',
        'tests/compile.py': b'raise AssertionError("This declared artifact must never run")\n',
        'scenes/village.json': b'{"scene":"village"}\n',
        'assets/leaf.json': b'{"sprite":"leaf"}\n',
        'unrelated.txt': b'unrelated\n',
    }.items():
        (root / path).write_bytes(data)

    common = {'milestone': 'trial', 'status': 'done', 'files': ['core/engine.cpp'], 'requirements': [66],
              'commits': [], 'tests': ['test-compile'], 'assets': ['asset-leaf'], 'scenes': ['scene-village']}
    tasks = [{'id': 'base', 'title': 'Base', 'depends_on': [], **copy.deepcopy(common)},
             {'id': 'follow', 'title': 'Follow-up', 'depends_on': ['base'], **copy.deepcopy(common)}]
    return {'tasks': tasks, 'regressions': [],
            'tests': [{'id': 'test-compile', 'path': 'tests/compile.py', 'status': 'pass',
                       'sha256': digest(root / 'tests/compile.py')}],
            'assets': [{'id': 'asset-leaf', 'path': 'assets/leaf.json', 'status': 'pass',
                        'sha256': digest(root / 'assets/leaf.json')}],
            'scenes': [{'id': 'scene-village', 'path': 'scenes/village.json', 'status': 'pass',
                        'sha256': digest(root / 'scenes/village.json')}]}


def codes(report):
    return {d['code'] for d in report['diagnostics']}


with tempfile.TemporaryDirectory(prefix='mossrail-production-trace-') as td:
    root = Path(td) / 'workspace'
    root.mkdir()
    plan = init(root)
    checked = verify(root, plan)
    assert checked['ok'] and checked['quality']['ready'] and checked['git'] == 'unchecked'
    assert checked['links'][0]['requirements'][0]['title'] == 'Produção'
    assert checked == verify(root, plan)
    assert checked['links'][0]['evidence']['assets'][0]['verified_pass']
    assert checked['links'][0]['files'][0]['actual']['sha256'] == digest(root / 'core/engine.cpp')
    assert 'MR_TRACE_GIT_REQUIRED' in codes(verify(root, plan, require_git=True))

    invalid = copy.deepcopy(plan)
    invalid['tasks'][0]['requirements'].append(200)
    invalid['tasks'][0]['tests'].append('absent')
    invalid['tasks'][0]['files'] = ['../outside']
    invalid['regressions'].append({'id': 'reg-link', 'task': 'base', 'test': 'foreign',
                                  'title': 'Unlinked', 'status': 'open'})
    report = verify(root, invalid)
    assert not report['ok']
    assert {'MR_TRACE_REQUIREMENT', 'MR_TRACE_REFERENCE', 'MR_TRACE_REGRESSION_LINK',
            'MR_TRACE_REGRESSION_OPEN', 'MR_ASSET_PATH'} <= codes(report), report
    assert report['affected_tasks'] == [{'id': 'base', 'direct': True}, {'id': 'follow', 'direct': False}]

    planning = copy.deepcopy(plan)
    for task in planning['tasks']:
        task['status'] = 'doing'
    planning['tests'][0].update(status='pending', path='tests/planned.py', sha256=None)
    planning['regressions'].append({'id': 'reg-active', 'task': 'base', 'test': 'test-compile',
                                   'title': 'Known regression', 'status': 'open'})
    ready = verify(root, planning)
    assert ready['ok'] and not ready['quality']['ready'] and ready['quality']['open_regressions'] == 1
    assert codes(ready) == {'MR_TRACE_FILE_MISSING', 'MR_TRACE_REGRESSION_OPEN'}

    dirty = copy.deepcopy(plan)
    dirty['regressions'].append({'id': 'reg-fixed', 'task': 'base', 'test': 'test-compile',
                                'title': 'Fixed regression', 'status': 'resolved'})
    assert verify(root, dirty)['ok']
    test = root / 'tests/compile.py'
    old = test.read_bytes()
    test.write_bytes(old + b'# Changed without new evidence\n')
    check = verify(root, dirty)
    assert not check['ok'] and {'MR_TRACE_HASH', 'MR_TRACE_REGRESSION_UNVERIFIED',
                               'MR_TRACE_ACCEPTANCE'} <= codes(check)
    test.write_bytes(old)
    stolen = Path(td) / 'outside'
    stolen.write_bytes(b'not for trace verifier')
    symlink = root / 'assets/stolen.json'
    symlink.symlink_to(stolen)
    dirty['assets'][0]['path'] = 'assets/stolen.json'
    assert 'MR_ASSET_NOT_PLAIN_FILE' in codes(verify(root, dirty))
    cycle = copy.deepcopy(plan)
    cycle['tasks'][0]['depends_on'] = ['follow']
    assert 'MR_TRACE_DEPENDENCY_CYCLE' in codes(verify(root, cycle))
    unknown_hash = copy.deepcopy(plan)
    unknown_hash['tests'][0]['sha256'] = None
    assert 'MR_TRACE_PIN_REQUIRED' in codes(verify(root, unknown_hash))

    git = shutil.which('git')
    assert git, 'test requires the local Git executable'
    def command(*args):
        return subprocess.check_output([git, '-C', root, *args], stderr=subprocess.DEVNULL, timeout=10).decode().strip()

    command('init', '--object-format=sha1')
    command('config', 'user.email', 'fixture@example.invalid')
    command('config', 'user.name', 'Local fixture')
    command('config', 'commit.gpgsign', 'false')
    command('add', 'core/engine.cpp', 'tests/compile.py')
    command('commit', '-m', 'Engine and test')
    code = command('rev-parse', 'HEAD')
    blob = command('rev-parse', 'HEAD:core/engine.cpp')
    command('add', 'unrelated.txt')
    command('commit', '-m', 'Independent file')
    other = command('rev-parse', 'HEAD')
    connected = copy.deepcopy(plan)
    for task in connected['tasks']:
        task['commits'] = [code]
    strict = verify(root, connected, require_git=True)
    assert strict['ok'] and strict['quality']['ready'] and strict['git'] == 'local_repository', strict
    assert strict['links'][0]['commits'] == [{'sha': code, 'status': 'verified',
                                             'matching_paths': ['core/engine.cpp', 'tests/compile.py']}]
    connected['tasks'][0]['commits'] += [other, blob, 'f'*40]
    failures = verify(root, connected, require_git=True)
    assert not failures['ok'] and {'MR_TRACE_COMMIT_UNRELATED', 'MR_TRACE_COMMIT_MISSING'} <= codes(failures)
    disconnected = Path(td) / 'archive'
    disconnected.mkdir()
    no_git = init(disconnected)
    no_git['tasks'][0]['commits'] = [code]
    trace = verify(disconnected, no_git)
    assert trace['ok'] and trace['git'] == 'unavailable' and 'MR_TRACE_GIT_UNAVAILABLE' in codes(trace)
    assert not verify(disconnected, no_git, require_git=True)['ok']
    (root / 'MOSSRAIL_SPECIFICATION.md').write_bytes(b'invalidated specification')
    assert 'MR_TRACE_LEDGER' in codes(verify(root, connected))

print(json.dumps({'trace': True, 'local_git': True, 'pinned_evidence': True, 'impact_propagation': True,
                  'regression_guards': True, 'archive_without_git': True}, sort_keys=True))
