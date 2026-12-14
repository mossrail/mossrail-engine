"""Black-box CLI regression for a winnable corridor with a recoverable-by-reset branch."""
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / 'build/engine'
FIXTURE = ROOT / 'fixtures/level-check/mission-door-softlock.json'
PROJ = ROOT / 'demos/portable/ronda-neon'
sys.path.insert(0, str(ROOT / 'tools'))
from mossrail_level_mission import explore  # noqa: E402


def write(path, value):
    path.write_text(json.dumps(value), encoding='utf-8')


with tempfile.TemporaryDirectory() as td:
    work = Path(td)
    shutil.copytree(PROJ, work / 'project')
    project = work / 'project/project.json'
    spec = json.loads(project.read_text())
    spec['map'] = ['111111111', '100000001', '111011111', '111011111', '111111111']
    spec['goal'] = [120, 24]
    spec['player']['at'] = [24, 24]
    spec['actors'] = []
    write(project, spec)
    subprocess.run([ENGINE, '--validate', project], check=True, capture_output=True, timeout=10)
    rules = json.loads(FIXTURE.read_bytes())
    def invoke(rules, status):
        write(work / 'rules.json', rules)
        cmd = [ROOT / 'mossrail', '--workspace', work, '--engine', ENGINE, 'level', 'check',
               '--project', 'project/project.json', '--rules', 'rules.json']
        result = subprocess.run(cmd, capture_output=True, timeout=15)
        assert result.returncode == status, result
        return json.loads(result.stdout if status in (0, 1) else result.stderr), result.stdout

    bad, raw = invoke(rules, 1)
    assert invoke(rules, 1)[1] == raw
    assert bad['checks'][0]['status'] == 'passed', 'ordinary tile path must miss the gate dependency'
    mission = bad['mission']
    assert mission['status'] == 'softlock' and mission['winning_states'] > 0 and mission['losing_states'] > 0
    assert bad['diagnostics'] == [{'code': 'MR_LEVEL_MISSION_SOFTLOCK', 'status': 'softlock'}]
    winning = mission['winnable']
    losing = mission['softlock']
    assert winning['steps'] == 7 and winning['end'] == [7, 1]
    assert losing['steps'] == 6 and losing['end'] == [3, 3] and losing['facts'] == ['trinket']
    assert [x['action'] for x in losing['trace'] if 'action' in x] == ['take-seal', 'trade-seal']
    assert [x['action'] for x in winning['trace'] if 'action' in x] == ['take-seal']

    fixed = copy.deepcopy(rules)
    fixed['mission']['actions'] = fixed['mission']['actions'][:1]
    good, _ = invoke(fixed, 0)
    assert good['mission']['status'] == 'solvable' and good['mission']['losing_states'] == 0

    rescued = copy.deepcopy(rules)
    rescued['mission']['actions'].append(
        {'id': 'return-trinket', 'at': [56, 56], 'requires': ['trinket'],
         'consume': ['trinket'], 'grant': ['seal']})
    recovery, _ = invoke(rescued, 0)
    assert recovery['mission']['status'] == 'solvable' and recovery['mission']['losing_states'] == 0

    impossible = copy.deepcopy(rules)
    impossible['mission']['actions'] = []
    stuck, _ = invoke(impossible, 1)
    assert stuck['mission']['status'] == 'impossible'
    assert stuck['mission']['blockers'] == {
        'goal_tile_reachable': False, 'goal_facts_never_available': [],
        'door_cells_never_entered': [[5, 1]],
    }
    invalid = copy.deepcopy(rules)
    invalid['mission']['actions'][1]['requires'] = []
    error, _ = invoke(invalid, 2)
    assert error['diagnostics'][0]['code'] == 'MR_LEVEL_SCHEMA'

    large = copy.deepcopy(spec)
    large['map'] = ['0' * 130] * 130
    large['goal'] = [129 * 16 + 8, 129 * 16 + 8]
    write(project, large)
    limited, _ = invoke({'version': 1, 'mission': {
        'facts': [], 'goal_requires': [], 'doors': [], 'actions': [],
    }}, 1)
    assert limited['diagnostics'] == [{'code': 'MR_LEVEL_MISSION_LIMIT', 'status': 'inconclusive'}]
    assert limited['mission']['states'] == limited['mission']['state_limit'] == 16384

budget = explore(['.'] * 8, [0, 0], [0, 7], {
    'facts': [], 'goal_requires': [], 'actions': [], 'doors': [],
}, state_limit=3)
assert budget == {'status': 'inconclusive', 'states': 3, 'state_limit': 3}
print(json.dumps({'mission_softlock_steps': losing['steps'], 'winning_steps': winning['steps'],
                  'states': mission['states'], 'losing_states': mission['losing_states'],
                  'recovery_solvable': True, 'impossible_door_reported': True, 'budget_inconclusive': True},
                 sort_keys=True))
