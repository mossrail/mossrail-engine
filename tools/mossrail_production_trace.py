"""Read-only integrity and impact report for a Mossrail production plan."""
from collections import defaultdict, deque
import hashlib
import os
from pathlib import Path
import re
import selectors
import shutil
import subprocess
import time

from asset_inventory import InventoryError, descend, file_fd, project_root
from scene_dependencies import ref_path, strict_json

LEDGER = 'docs/REQUIREMENTS.json'
SPEC = 'MOSSRAIL_SPECIFICATION.md'
REPORT_SCHEMA = 'mossrail.production-trace/v1'
MAX_ROWS = 512
MAX_PATHS = 2048
MAX_LINKS = 4096
MAX_FILE = 32 * 1024 * 1024
MAX_BYTES = 128 * 1024 * 1024
MAX_GIT = 128
MAX_GIT_BYTES = 512 * 1024
TASK_STATUS = {'todo', 'doing', 'blocked', 'done'}
EVIDENCE_STATUS = {'pending', 'pass', 'fail', 'review'}
REGRESSION_STATUS = {'open', 'resolved'}
ID = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}\Z')
HASH = re.compile(r'[a-f0-9]{64}\Z')
COMMIT = re.compile(r'[a-f0-9]{40}\Z')
KINDS = ('tests', 'assets', 'scenes')


class TraceError(ValueError):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code


def need(condition, text, code='MR_TRACE_PLAN'):
    if not condition:
        raise TraceError(code, text)


def conforms(value, pattern):
    return type(value) is str and pattern.fullmatch(value) is not None


def enum(value, choices):
    return type(value) is str and value in choices


def collection(plan, kind):
    rows = plan.get(kind)
    need(type(rows) is list and len(rows) <= MAX_ROWS, f'Expected up to {MAX_ROWS} {kind}.')
    result = {}
    for row in rows:
        need(type(row) is dict and conforms(row.get('id'), ID), f'Invalid {kind} identifier.')
        ident = row['id']
        need(ident not in result, f'Duplicate {kind} identifier: {ident}')
        result[ident] = row
    return result


def vector(row, name, item):
    value = row.get(name)
    need(type(value) is list and len(value) <= 128 and all(item(v) for v in value) and
         len(value) == len(set(value)), f'Invalid or repeated {name} in {row["id"]}.')
    return value


def parse_plan(plan):
    need(type(plan) is dict, 'Expected a production plan object.')
    all_rows = {name: collection(plan, name) for name in ('tasks', *KINDS, 'regressions')}
    identifiers = set()
    for rows in all_rows.values():
        need(not identifiers.intersection(rows), 'Task, artifact and regression identifiers must be distinct.')
        identifiers.update(rows)
    for ident, row in all_rows['tasks'].items():
        need(enum(row.get('status'), TASK_STATUS) and type(row.get('title')) is str and
             conforms(row.get('milestone'), ID), f'Invalid task status, title or milestone: {ident}')
        vector(row, 'requirements', lambda n: type(n) is int and 1 <= n <= 999999)
        vector(row, 'files', lambda p: type(p) is str and 0 < len(p) <= 1024)
        vector(row, 'commits', lambda h: conforms(h, COMMIT))
        for name in ('depends_on', *KINDS):
            vector(row, name, lambda rid: conforms(rid, ID))
    total = sum(len(t[k]) for t in all_rows['tasks'].values()
                for k in ('requirements', 'files', 'commits', 'depends_on', *KINDS))
    need(total <= MAX_LINKS, 'Too many production links.', 'MR_TRACE_LIMIT')
    for kind in KINDS:
        for ident, row in all_rows[kind].items():
            need(enum(row.get('status'), EVIDENCE_STATUS) and type(row.get('path')) is str and 'sha256' in row,
                 f'Invalid {kind} status or path: {ident}')
            digest = row.get('sha256')
            need(digest is None or conforms(digest, HASH), f'Expected lowercase SHA-256: {ident}')
    for ident, row in all_rows['regressions'].items():
        need(enum(row.get('status'), REGRESSION_STATUS) and type(row.get('title')) is str and
             all(conforms(row.get(k), ID) for k in ('task', 'test')), f'Invalid regression: {ident}')
    return all_rows


class Inputs:
    def __init__(self, root):
        self.root = root
        self.bytes = 0
        self.cache = {}

    def inspect(self, path, retain=False):
        if path in self.cache:
            return self.cache[path]
        need(len(self.cache) < MAX_PATHS, 'Too many source references.', 'MR_TRACE_LIMIT')
        workflow = '.github/workflows/'
        pieces = (['.github', 'workflows'] + ref_path(path[len(workflow):])
                  if path.startswith(workflow) else ref_path(path))
        with descend(self.root, pieces[:-1]) as parent, file_fd(parent, pieces[-1]) as (fd, info):
            size = info.st_size
            need(0 <= size <= MAX_FILE and self.bytes + size <= MAX_BYTES, 'File byte budget exceeded.',
                 'MR_TRACE_LIMIT')
            self.bytes += size
            count = 0
            digest = hashlib.sha256()
            payload = bytearray()
            while True:
                blob = os.read(fd, min(128 * 1024, size - count + 1))
                if not blob:
                    break
                count += len(blob)
                need(count <= size, 'File changed during digest read.', 'MR_TRACE_PATH')
                digest.update(blob)
                if retain:
                    payload.extend(blob)
            need(count == size, 'File changed during digest read.', 'MR_TRACE_PATH')
        result = {'sha256': digest.hexdigest(), 'bytes': size}
        if retain:
            result['_raw'] = bytes(payload)
        self.cache[path] = result
        return result

    def requirement_index(self):
        try:
            l = self.inspect(LEDGER, retain=True)
            s = self.inspect(SPEC)
            ledger = strict_json(l['_raw'])
            need(type(ledger) is dict and type(ledger.get('version')) is int and ledger['version'] == 1
                 and ledger.get('specification') == SPEC and
                 ledger.get('specification_sha256') == s['sha256'] and
                 type(ledger.get('requirements')) is list and 1 <= len(ledger['requirements']) <= 1024,
                 'Requirement ledger is unrecognized or no longer matches the official specification.',
                 'MR_TRACE_LEDGER')
            by_id = {}
            for row in ledger['requirements']:
                need(type(row) is dict and type(row.get('id')) is int and row['id'] > 0 and
                     row['id'] not in by_id and type(row.get('title')) is str and row['title'].strip() and
                     type(row.get('status')) is str and row['status'].strip(),
                     'Invalid or duplicate requirement ledger record.', 'MR_TRACE_LEDGER')
                by_id[row['id']] = {'id': row['id'], 'title': row['title'], 'status': row['status']}
            return by_id, l['sha256']
        except (OSError, InventoryError, UnicodeError, ValueError, RecursionError) as e:
            if isinstance(e, TraceError):
                raise
            raise TraceError('MR_TRACE_LEDGER', 'Cannot read a valid local requirements ledger.') from e


def git_command(executable, root, sub, deadline):
    # Discard inherited repository, aliases, credential and transport settings.
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT='0',
               GIT_NO_LAZY_FETCH='1', GIT_OPTIONAL_LOCKS='0', GIT_NO_REPLACE_OBJECTS='1',
               GIT_ALLOW_PROTOCOL='', LC_ALL='C')
    args = [executable, '--no-pager', '-C', str(root), '-c', 'protocol.allow=never',
            '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false', *sub]
    with subprocess.Popen(args, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as proc:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                output = bytearray()
                while True:
                    remaining = min(deadline - time.monotonic(), 3)
                    need(remaining > 0 and selector.select(remaining), 'Local Git command timed out.', 'MR_TRACE_GIT_LIMIT')
                    block = os.read(proc.stdout.fileno(), 65536)
                    if not block:
                        break
                    need(len(output) + len(block) <= MAX_GIT_BYTES, 'Local Git output budget exceeded.', 'MR_TRACE_GIT_LIMIT')
                    output.extend(block)
            remaining = min(deadline - time.monotonic(), 3)
            return proc.wait(timeout=max(remaining, .001)), bytes(output)
        finally:
            if proc.poll() is None:
                proc.kill()


class Git:
    def __init__(self, root, needed):
        self.root = root
        self.cache = {}
        self.binary = shutil.which('git') if needed else None
        marker = root / '.git'
        self.mode = 'unchecked'
        self.deadline = time.monotonic() + 12
        if not needed:
            return
        self.mode = 'unavailable'
        # Do not discover a parent repo or follow foreign worktree metadata.
        if (not self.binary or marker.is_symlink() or not marker.is_dir() or
            any(os.path.lexists(marker / p) for p in ('objects/info/alternates', 'objects/info/http-alternates',
                                                      'commondir'))):
            return
        ok, top = git_command(self.binary, root, ['rev-parse', '--show-toplevel'], self.deadline)
        if ok == 0 and os.fsdecode(top.rstrip(b'\n')) == str(root):
            self.mode = 'local_repository'

    def inspect(self, commit):
        if commit in self.cache:
            return self.cache[commit]
        need(len(self.cache) < MAX_GIT, 'Too many Git commits in this trace.', 'MR_TRACE_GIT_LIMIT')
        status, object_type = git_command(self.binary, self.root, ['cat-file', '-t', commit], self.deadline)
        if status or object_type != b'commit\n':
            self.cache[commit] = None
            return None
        status, output = git_command(self.binary, self.root,
            ['diff-tree', '--root', '-m', '-r', '--no-commit-id', '--name-only', '--no-renames',
             '--no-ext-diff', '--no-textconv', '--ignore-submodules=all', '-z', commit, '--'], self.deadline)
        need(status == 0, 'Cannot inspect paths changed by this commit locally.', 'MR_TRACE_GIT')
        paths = frozenset(chunk for chunk in output.split(b'\0') if chunk)
        self.cache[commit] = paths
        return paths


def verify(root, plan, require_git=False):
    """Verify validated plan links without running tests, scripts or network calls."""
    diagnostics = []
    links = []
    impacted = set()
    quality = {'ready': False, 'task_counts': {}, 'evidence_counts': {}, 'open_regressions': 0}
    report = {'schema': REPORT_SCHEMA, 'ok': False, 'links': links, 'diagnostics': diagnostics,
              'quality': quality, 'affected_tasks': [], 'git': 'unchecked', 'ledger_sha256': None}
    owners = defaultdict(set)
    downstream = defaultdict(set)

    def issue(code, message, *, subjects=(), severity='error', **where):
        ids = sorted(set(subjects))
        impacted.update(ids)
        diagnostics.append({'code': code, 'severity': severity, 'message': message, 'tasks': ids, **where})

    try:
        need(type(require_git) is bool, 'require_git must be Boolean.')
        rows = parse_plan(plan)
        tasks, regressions = rows['tasks'], rows['regressions']
        commits = {h for t in tasks.values() for h in t['commits']}
        need(len(commits) <= MAX_GIT, 'Too many commits referenced.', 'MR_TRACE_GIT_LIMIT')
        for tid, task in tasks.items():
            for kind in KINDS:
                for ref in task[kind]:
                    owners[kind, ref].add(tid)
            for dependency in task['depends_on']:
                downstream[dependency].add(tid)
        for rid, reg in regressions.items():
            tid, test = reg['task'], reg['test']
            if tid not in tasks or test not in rows['tests'] or test not in tasks[tid]['tests']:
                issue('MR_TRACE_REGRESSION_LINK', 'Regression must reference a test linked by its task.',
                      subjects=[tid] if tid in tasks else [], regression=rid, test=test)
        quality.update(
            task_counts={s: sum(t['status'] == s for t in tasks.values()) for s in sorted(TASK_STATUS)},
            evidence_counts={k: {s: sum(t['status'] == s for t in rows[k].values())
                                 for s in sorted(EVIDENCE_STATUS)} for k in KINDS},
            open_regressions=sum(r['status'] == 'open' for r in regressions.values()))
        root_path = Path(os.path.abspath(os.fspath(root)))
        with project_root(root_path) as descriptor:
            files = Inputs(descriptor)
            ledger, report['ledger_sha256'] = files.requirement_index()
            git = Git(root_path, bool(commits) or require_git)
            report['git'] = git.mode
            if git.mode == 'unavailable' and require_git:
                issue('MR_TRACE_GIT_REQUIRED', 'A supported local Git checkout is required.', subjects=tasks)

            def artifact(path, subjects, missing_is_warning=False):
                try:
                    result = files.inspect(path)
                    return {k: result[k] for k in ('sha256', 'bytes')}
                except FileNotFoundError:
                    issue('MR_TRACE_FILE_MISSING', 'Referenced file does not exist.', subjects=subjects,
                          severity='warning' if missing_is_warning else 'error', path=path)
                except (InventoryError, OSError, TraceError) as e:
                    issue(getattr(e, 'code', 'MR_TRACE_FILE'), 'Referenced file is unsafe, over budget or unreadable.',
                          subjects=subjects, path=path)
                return None

            verified = {}
            for kind in KINDS:
                for ident, row in rows[kind].items():
                    subjects = owners[kind, ident]
                    status, raw = row['status'], row['path']
                    proof = artifact(raw, subjects, missing_is_warning=status == 'pending' and row['sha256'] is None)
                    pinned = row['sha256']
                    if pinned and proof and pinned != proof['sha256']:
                        issue('MR_TRACE_HASH', 'Current bytes do not match the declared artifact hash.',
                              subjects=subjects, kind=kind, artifact=ident, path=raw)
                    if status == 'pass' and not pinned:
                        issue('MR_TRACE_PIN_REQUIRED', 'A passing artifact must include its SHA-256.',
                              subjects=subjects, kind=kind, artifact=ident, path=raw)
                    passed = status == 'pass' and pinned is not None and proof is not None and proof['sha256'] == pinned
                    if status in {'fail', 'review'}:
                        issue('MR_TRACE_QUALITY', 'Artifact failed or awaits review.', subjects=subjects,
                              severity='warning', kind=kind, artifact=ident, status=status)
                    verified[kind, ident] = {'id': ident, 'path': raw, 'status': status, 'expected_sha256': pinned,
                                             'actual': proof, 'verified_pass': passed}
            task_regressions = defaultdict(list)
            for rid, reg in regressions.items():
                tid, test = reg['task'], reg['test']
                if tid not in tasks:
                    continue
                task_regressions[tid].append({'id': rid, 'test': test, 'status': reg['status'], 'title': reg['title']})
                if reg['status'] == 'open':
                    issue('MR_TRACE_REGRESSION_OPEN', 'Known regression is still open.', subjects=[tid],
                          severity='error' if tasks[tid]['status'] == 'done' else 'warning', regression=rid, test=test)
                elif not verified.get(('tests', test), {}).get('verified_pass'):
                    issue('MR_TRACE_REGRESSION_UNVERIFIED', 'Resolved regression needs a passing pinned test.',
                          subjects=[tid], regression=rid, test=test)
            for tid, task in tasks.items():
                completed = task['status'] == 'done'
                requirements = []
                for rid in task['requirements']:
                    if rid in ledger:
                        requirements.append(ledger[rid])
                    else:
                        issue('MR_TRACE_REQUIREMENT', 'Requirement does not exist in the local ledger.',
                              subjects=[tid], requirement=rid)
                codefiles = []
                for path in task['files']:
                    proof = artifact(path, [tid])
                    codefiles.append({'path': path, 'actual': proof})
                evidence = {}
                for kind in KINDS:
                    evidence[kind] = []
                    for ident in task[kind]:
                        found = verified.get((kind, ident))
                        if found is None:
                            issue('MR_TRACE_REFERENCE', 'Task links an unknown artifact.', subjects=[tid], kind=kind,
                                  artifact=ident)
                        else:
                            evidence[kind].append(found)
                for dependency in task['depends_on']:
                    if dependency not in tasks:
                        issue('MR_TRACE_DEPENDENCY', 'Task links an unknown dependency.', subjects=[tid],
                              dependency=dependency)
                    elif completed and tasks[dependency]['status'] != 'done':
                        issue('MR_TRACE_DEPENDENCY_OPEN', 'Done task has an unfinished dependency.', subjects=[tid],
                              dependency=dependency)
                if completed:
                    if not requirements or not codefiles or not evidence['tests']:
                        issue('MR_TRACE_ACCEPTANCE', 'Done task requires a known requirement, a file and a verified test.',
                              subjects=[tid])
                    if any(not p['verified_pass'] for group in evidence.values() for p in group):
                        issue('MR_TRACE_ACCEPTANCE', 'Done task has evidence that is not a verified pass.', subjects=[tid])
                    if require_git and not task['commits']:
                        issue('MR_TRACE_COMMIT_REQUIRED', 'Done task needs a linked commit in strict Git mode.', subjects=[tid])
                commit_links = []
                known_paths = sorted(set(task['files']) | {p['path'] for group in evidence.values() for p in group})
                for commit in task['commits']:
                    match = []
                    commit_status = 'unverified'
                    if git.mode != 'local_repository':
                        issue('MR_TRACE_GIT_UNAVAILABLE', 'Commit link cannot be verified without an ordinary local checkout.',
                              subjects=[tid], severity='error' if require_git else 'warning', commit=commit)
                    else:
                        changed = git.inspect(commit)
                        if changed is None:
                            commit_status = 'missing'
                            issue('MR_TRACE_COMMIT_MISSING', 'Object is not an available local commit.',
                                  subjects=[tid], commit=commit)
                        else:
                            match = [p for p in known_paths if p.encode('utf-8', 'surrogatepass') in changed]
                            commit_status = 'verified' if match else 'unrelated'
                            if not match:
                                issue('MR_TRACE_COMMIT_UNRELATED', 'Commit changes none of the task files or evidence paths.',
                                      subjects=[tid], commit=commit)
                    commit_links.append({'sha': commit, 'status': commit_status, 'matching_paths': match})
                links.append({'id': tid, 'title': task['title'], 'milestone': task['milestone'],
                              'status': task['status'], 'requirements': requirements, 'files': codefiles,
                              'depends_on': list(task['depends_on']), 'commits': commit_links,
                              'evidence': evidence, 'regressions': task_regressions[tid]})

            # An acyclic plan must be schedulable. This check works even for
            # direct API callers that didn't run the full plan validator first.
            indegree = {i: sum(d in tasks for d in t['depends_on']) for i, t in tasks.items()}
            available = deque(i for i, degree in indegree.items() if degree == 0)
            while available:
                provider = available.popleft()
                for consumer in downstream[provider]:
                    indegree[consumer] -= 1
                    if not indegree[consumer]:
                        available.append(consumer)
            dead = [i for i, degree in indegree.items() if degree]
            if dead:
                issue('MR_TRACE_DEPENDENCY_CYCLE', 'Task dependencies contain a cycle or depend on one.', subjects=dead)
    except (TraceError, InventoryError, OSError, subprocess.SubprocessError) as e:
        issue(getattr(e, 'code', 'MR_TRACE_IO'), str(e) if isinstance(e, TraceError)
              else 'Cannot inspect production references in the pinned local workspace.')

    direct = set(impacted)
    queue = deque(impacted)
    while queue:
        for task in downstream[queue.popleft()]:
            if task not in impacted:
                impacted.add(task)
                queue.append(task)
    report['affected_tasks'] = [{'id': tid, 'direct': tid in direct} for tid in sorted(impacted)]
    report['ok'] = not any(d['severity'] == 'error' for d in diagnostics)
    quality['ready'] = report['ok'] and not diagnostics and bool(links) and all(t['status'] == 'done' for t in links)
    return report
