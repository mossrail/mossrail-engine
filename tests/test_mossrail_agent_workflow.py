"""External clients agree on projected scene data, revision and rendered rollback."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / 'build/engine'
SCENE = 'clareira.json'
BASE = (ROOT / 'demos/scene-visual' / SCENE).read_bytes()
REV = hashlib.sha256(BASE).hexdigest()
INIT = {'protocolVersion': '2025-11-25', 'capabilities': {}, 'clientInfo': {'name': 'workflow-case'}}


def wire(value):
    return (json.dumps(value, ensure_ascii=False, separators=(',', ':')) + '\n').encode()


def request(method, params=None, call_id=1):
    row = dict(jsonrpc='2.0', method=method)
    if call_id is not None:
        row['id'] = call_id
    if params is not None:
        row['params'] = params
    return row


def main():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        scene = root / SCENE
        scene.write_bytes(BASE)
        cli = [ROOT / 'mossrail', '--workspace', root, '--engine', ENGINE]

        def direct(*args):
            process = subprocess.run([*cli, *args], capture_output=True, timeout=20, check=True)
            assert process.stderr == b''
            return json.loads(process.stdout), len(process.stdout)

        def stdio(channel, calls, write=False):
            packet = []
            if channel == 'mcp':
                packet.extend([request('initialize', INIT, 0), request('notifications/initialized', call_id=None)])
            for index, (method, params) in enumerate(calls, 1):
                if channel == 'mcp':
                    params = {'name': method.replace('.', '_'), 'arguments': params}
                    method = 'tools/call'
                packet.append(request(method, params, index))
            args = [*cli, channel, *(['--allow-write'] if write else [])]
            process = subprocess.run(args, input=b''.join(map(wire, packet)), capture_output=True,
                                     timeout=20, check=True)
            assert process.stderr == b''
            lines = process.stdout.splitlines(keepends=True)
            handshake_bytes = 0
            if channel == 'mcp':
                initialize = lines.pop(0)
                assert json.loads(initialize)['result']['protocolVersion'] == INIT['protocolVersion']
                handshake_bytes = len(initialize)
            assert len(lines) == len(calls)
            result = []
            for index, line in enumerate(lines, 1):
                message = json.loads(line)
                assert message['id'] == index
                data = message['result']
                if channel == 'mcp':
                    assert not data['isError'], data
                    assert json.loads(data['content'][0]['text']) == data['structuredContent']
                    data = data['structuredContent']
                result.append(data)
            return result, sum(map(len, lines)), handshake_bytes

        def render(label):
            path = root / label
            subprocess.run([ENGINE, 'scene-visual', 'render', scene, '--out', path, '--time-ms', '700'],
                           capture_output=True, timeout=20, check=True)
            png = (path / 'frame.png').read_bytes()
            assert png.startswith(b'\x89PNG\r\n\x1a\n')
            return hashlib.sha256(png).hexdigest()

        source = {'path': SCENE}
        q = {**source, 'has': 'sprite', 'fields': ['id', 'world'], 'limit': 2, 'expected_revision': REV}
        cli_inspect = direct('inspect', SCENE)
        cli_page1 = direct('query', SCENE, '--has', 'sprite', '--fields', 'id,world', '--limit', '2',
                           '--expected-revision', REV)
        offset = cli_page1[0]['next_offset']
        assert offset == 2
        cli_page2 = direct('query', SCENE, '--has', 'sprite', '--fields', 'id,world', '--limit', '2',
                           '--expected-revision', REV, '--offset', str(offset))
        expected = [r for r, _ in (cli_inspect, cli_page1, cli_page2)]
        assert expected[0]['revision'] == REV
        assert expected[1]['revision'] == expected[2]['revision'] == REV
        assert expected[2]['next_offset'] is None
        rows = expected[1]['rows'] + expected[2]['rows']
        assert [r['id'] for r in rows] == ['Fundo original', 'Onça', 'Batedora']
        assert all(set(r) == {'id', 'world'} for r in rows)
        calls = [('scene.inspect', source), ('scene.query', q), ('scene.query', {**q, 'offset': offset})]
        rpc_reads = stdio('rpc', calls)
        mcp_reads = stdio('mcp', calls)
        assert rpc_reads[0] == mcp_reads[0] == expected
        cli_bytes = sum(count for _, count in (cli_inspect, cli_page1, cli_page2))
        assert 0 < cli_bytes < rpc_reads[1] < mcp_reads[1] < len(BASE)

        original_image = render('baseline')
        ops = [{'op': 'set_local', 'id': 'Fundo original', 'local': {'position': [12, 0]}},
               {'op': 'set_local', 'id': 'Batedora', 'local': {'position': [322, 174]}}]
        (root / 'ops.json').write_bytes(wire(ops))
        edit = {**source, 'operations': ops, 'expected_revision': REV}
        dry = direct('scene', 'apply', SCENE, '--expected-revision', REV, '--ops', 'ops.json', '--dry-run')[0]
        rpc_plan = stdio('rpc', [('scene.apply', {**edit, 'dry_run': True})])[0][0]
        mcp_plan = stdio('mcp', [('scene.plan', edit)])[0][0]
        assert dry == rpc_plan == mcp_plan
        assert dry['changed'] and scene.read_bytes() == BASE and not (root / '.mossrail').exists()
        commit = stdio('mcp', [('scene.apply', edit)], write=True)[0][0]
        updated = commit['after']
        assert updated == dry['after'] == hashlib.sha256(scene.read_bytes()).hexdigest() != REV

        diff = {**source, 'base_revision': REV, 'expected_revision': updated, 'fields': ['local'],
                'kind': 'changed', 'limit': 1}
        diff_cli = ['scene', 'diff', SCENE, '--base-revision', REV, '--expected-revision', updated,
                    '--fields', 'local', '--kind', 'changed', '--limit', '1']
        first = direct(*diff_cli)[0]
        second_offset = first['next_offset']
        assert second_offset == 1
        second = direct(*diff_cli, '--offset', str(second_offset))[0]
        diff_calls = [('scene.diff', diff), ('scene.diff', {**diff, 'offset': second_offset})]
        assert stdio('rpc', diff_calls)[0] == stdio('mcp', diff_calls)[0] == [first, second]
        assert second['next_offset'] is None and first['revision'] == second['revision'] == updated
        changes = first['rows'] + second['rows']
        assert {r['id'] for r in changes} == {'Fundo original', 'Batedora'}
        assert all('data:image/' not in json.dumps(row) for row in changes)

        changed_image = render('edited')
        assert changed_image != original_image
        undo = stdio('rpc', [('scene.revert', {**source, 'transaction': commit['transaction'],
                                              'expected_revision': updated})], write=True)[0][0]
        assert undo['after'] == REV and scene.read_bytes() == BASE
        assert render('reverted') == original_image

        print(json.dumps({
            'read_scope': 'inspect plus 2 field-projected query pages; reply bytes, not tokens',
            'snapshot': {'bytes': len(BASE), 'reads': 1},
            'cli': {'bytes': cli_bytes, 'calls': len(calls)},
            'rpc': {'bytes': rpc_reads[1], 'calls': len(calls)},
            'mcp': {'bytes': mcp_reads[1], 'calls': len(calls), 'separate_handshake_reply_bytes': mcp_reads[2]},
            'scene_revision_before': REV, 'scene_revision_after': updated,
            'render_sha256_before_restored': original_image, 'render_sha256_edited': changed_image,
        }, sort_keys=True))


if __name__ == '__main__':
    main()
