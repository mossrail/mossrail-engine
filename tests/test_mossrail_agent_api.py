"""Real process-boundary checks for the local Mossrail agent API."""
import concurrent.futures
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else ROOT / 'build/engine'
NAME = 'clareira.json'
BASE = (ROOT / 'demos/scene-visual' / NAME).read_bytes()
REV = hashlib.sha256(BASE).hexdigest()
sys.path.insert(0, str(ROOT / 'tools'))
from mossrail_agent_events import watch
from mossrail_agent_sdk import RpcClient, SDKError, UnixClient


def edit(x):
    return dict(path=NAME, expected_revision=REV, operations=[
        {'op': 'set_local', 'id': 'Batedora', 'local': {'position': [x, 174]}}
    ])


class AgentAPI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='mr-api-')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.scene = self.root / NAME
        self.scene.write_bytes(BASE)
        self.cli = [ROOT / 'mossrail', '--workspace', self.root, '--engine', ENGINE]

    @contextmanager
    def session(self, *methods, allow_write=False):
        parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        with parent, child:
            args = [*self.cli, 'api', 'session-fd', '--fd', str(child.fileno()), '--actor', 'editor']
            for method in methods:
                args.extend(['--method', method])
            if allow_write:
                args.append('--allow-write')
            with subprocess.Popen(args, pass_fds=(child.fileno(),), stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE) as process:
                child.close()
                try:
                    with UnixClient.from_socket(parent) as client:
                        yield client
                finally:
                    try:
                        out, err = process.communicate(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.communicate()
                        self.fail('FD session did not finish after client closed')
                    self.assertEqual((process.returncode, out, err), (0, b'', b''))

    @contextmanager
    def server(self, *methods, allow_write=False):
        path = self.root / 'agent.sock'
        args = [*self.cli, 'api', 'serve', '--socket', path, '--actor', 'editor']
        for method in methods:
            args.extend(['--method', method])
        if allow_write:
            args.append('--allow-write')
        with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as server:
            try:
                deadline = time.monotonic() + 8
                while not path.is_socket():
                    if server.poll() is not None:
                        self.fail(server.communicate())
                    if time.monotonic() >= deadline:
                        self.fail('Unix listener did not become ready')
                    time.sleep(0.015)
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
                yield path
            finally:
                if server.poll() is None:
                    server.terminate()
                    try:
                        server.wait(5)
                    except subprocess.TimeoutExpired:
                        server.kill()
                        server.wait(5)

    def test_real_stdio_matches_unix_and_denies_ungranted_method(self):
        source = dict(path=NAME)
        with RpcClient(self.root, cli=ROOT / 'mossrail', engine=ENGINE) as client:
            expected = client.call('scene.inspect', source)
        self.assertEqual(expected['revision'], REV)
        with self.session('scene.inspect') as client:
            self.assertEqual(client.call('scene.inspect', source), expected)
            with self.assertRaises(SDKError) as denied:
                client.call('scene.apply', edit(318))
            self.assertEqual((denied.exception.code, denied.exception.rpc_code), ('MR_AGENT_IPC_METHOD', -32601))
            self.assertEqual(client.call('scene.inspect', source), expected)
        self.assertEqual(self.scene.read_bytes(), BASE)

    def test_discovery_describes_live_methods_and_locality(self):
        report = subprocess.run([*self.cli, 'api', 'describe'], capture_output=True,
                                timeout=10, check=True)
        result = json.loads(report.stdout)
        self.assertEqual(result['schema'], 'mossrail.agent-api/v1')
        self.assertEqual(result['scope'], 'local-workspace')
        self.assertFalse(result['session_write_enabled'])
        self.assertEqual(result['methods']['scene.watch']['required'], ['path', 'after_revision'])
        self.assertTrue(result['methods']['scene.apply']['requires_write_opt_in'])
        self.assertIn('jsonrpc-unix', {r['id'] for r in result['transports']})

    def test_two_connections_only_one_commit_and_real_watch_event(self):
        methods = ('scene.inspect', 'scene.watch', 'scene.apply', 'scene.history')
        with self.session(*methods, allow_write=True) as reader:
            with self.assertRaises(SDKError) as wrong_actor:
                reader.call('scene.apply', {**edit(315), 'actor': 'other-editor'})
            self.assertEqual((wrong_actor.exception.code, wrong_actor.exception.rpc_code), ('MR_AGENT_IPC_ACTOR', -32602))
            self.assertEqual(self.scene.read_bytes(), BASE)
            barrier = threading.Barrier(2, timeout=5)

            def writer(x):
                with self.session(*methods, allow_write=True) as client:
                    barrier.wait()
                    try:
                        return client.call('scene.apply', edit(x))
                    except SDKError as error:
                        return error

            entered = threading.Event()

            def next_event():
                with self.session('scene.watch') as client:
                    baseline = client.call('scene.watch', dict(path=NAME, after_revision=REV, timeout_ms=0))
                    self.assertFalse(baseline['changed'])
                    entered.set()
                    return list(watch(client, NAME, REV, max_events=1, timeout=4))

            with concurrent.futures.ThreadPoolExecutor(max_workers=3) as workers:
                waiting = workers.submit(next_event)
                self.assertTrue(entered.wait(4))
                a = workers.submit(writer, 315)
                b = workers.submit(writer, 321)
                replies = [a.result(8), b.result(8)]
                event = waiting.result(8)

            self.assertEqual(sum(isinstance(row, dict) for row in replies), 1, replies)
            winner = next(row for row in replies if isinstance(row, dict))
            loser = next(row for row in replies if isinstance(row, SDKError))
            self.assertIn(loser.code, ('MR_BUSY', 'MR_CONFLICT'))
            with self.assertRaises(SDKError) as stale:
                reader.call('scene.apply', {**edit(319), 'operations': 'invalid-not-an-array'})
            self.assertEqual(stale.exception.code, 'MR_CONFLICT')
            revision = hashlib.sha256(self.scene.read_bytes()).hexdigest()
            self.assertEqual(winner['after'], revision)
            self.assertNotEqual(revision, REV)
            self.assertEqual(reader.call('scene.inspect', dict(path=NAME))['revision'], revision)
            history = reader.call('scene.history', dict(path=NAME))
            self.assertEqual(len(history['rows']), 1)
            self.assertEqual(history['rows'][0]['actor'], 'editor')
            self.assertEqual(event, [dict(schema=1, path=NAME, after_revision=REV,
                                          revision=revision, changed=True)])

    def test_named_listener_when_host_permits_bind(self):
        import errno
        probe = self.root / 'probe.sock'
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as channel:
                channel.bind(str(probe))
        except OSError as error:
            if error.errno not in (errno.EPERM, errno.EACCES):
                raise
            self.skipTest('Host policy denies AF_UNIX pathname bind; FD transport tested separately')
        probe.unlink()
        with self.server('scene.inspect') as path, UnixClient(path) as client:
            self.assertEqual(client.call('scene.inspect', {'path': NAME})['revision'], REV)
        self.assertFalse(path.exists())

    def test_idle_watch_cancels_without_event_or_workspace_change(self):
        cancel = threading.Event()
        with self.session('scene.watch') as client:
            entered = threading.Event()
            def idle():
                self.assertFalse(client.call('scene.watch', dict(
                    path=NAME, after_revision=REV, timeout_ms=0))['changed'])
                entered.set()
                return list(watch(client, NAME, REV, poll_ms=100, cancel=cancel, timeout=4))

            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as worker:
                future = worker.submit(idle)
                self.assertTrue(entered.wait(4))
                time.sleep(0.15)
                self.assertFalse(future.done())
                cancel.set()
                self.assertEqual(future.result(1.5), [])
        self.assertEqual(self.scene.read_bytes(), BASE)
        self.assertFalse((self.root / '.mossrail').exists())


if __name__ == '__main__':
    unittest.main()
