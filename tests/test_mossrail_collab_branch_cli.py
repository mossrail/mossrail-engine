#!/usr/bin/env python3
"""Verify the actual Mossrail branch lifecycle using isolated local Git fixtures."""
import concurrent.futures
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory(prefix='mossrail-branch-cli-') as temp:
        sandbox = Path(temp)
        home, source, bare = (sandbox / name for name in ('home','source','bare'))
        home.mkdir()
        env = {"PATH":os.environ["PATH"],"HOME":str(home),"LC_ALL":"C",
               "GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null"}
        def git(repo,*args):
            return subprocess.check_output(["git","-C",str(repo),"-c","core.hooksPath=/dev/null",
                                            "-c","user.name=Fixture","-c","user.email=fixture@example.invalid",
                                            *args], env=env, stderr=subprocess.PIPE, text=True,timeout=10).strip()
        source.mkdir()
        bare.mkdir()
        git(source,'init','--object-format=sha1','--initial-branch=main')
        git(bare,'init','--bare','--object-format=sha1','--initial-branch=main')
        def make_commit(text):
            (source/'scene.txt').write_text(text)
            git(source,'add','--','scene.txt')
            git(source,'commit','-m',text)
            return git(source,'rev-parse','HEAD')
        old=make_commit('base')
        left=make_commit('preview-one')
        git(source,'switch','-c','other',old)
        right=make_commit('preview-two')
        shutil.copytree(source/'.git/objects',bare/'objects',dirs_exist_ok=True)
        scoped=bare/'refs/heads/mossrail'
        scoped.mkdir()
        ref=scoped/'round'
        def cli(action,target,*,expected=None,commit=False,branch='round',repo=bare,operator='editor-um'):
            call=[str(ROOT/'mossrail'),'--workspace',str(repo),'collab',action,
                  '--branch',branch,'--target',target,'--operator',operator]
            if expected is not None:
                call+=['--expected',expected]
            if commit:
                call+=['--commit']
            p=subprocess.run(call,text=True,capture_output=True,check=False,timeout=15)
            if p.returncode:
                assert not p.stdout, p.stdout
                return False,json.loads(p.stderr)['diagnostics'][0]
            assert not p.stderr,p.stderr
            return True,json.loads(p.stdout)

        ok,plan=cli('branch-create',old)
        assert ok and plan['dry_run'] and plan['before'] is None and plan['after']==old and not ref.exists(),plan
        ok,receipt=cli('branch-create',old,commit=True)
        assert ok and receipt['operator_label']=='editor-um' and receipt['operator_authenticated'] is False,receipt
        assert not receipt['dry_run'] and receipt['changed'],receipt
        assert git(bare,'rev-parse','refs/heads/mossrail/round')==old
        bad=cli('branch-create',right,commit=True)
        assert not bad[0] and ref.read_text().strip()==old,bad
        ok,preview=cli('branch-advance',left,expected=old)
        assert ok and preview['dry_run'] and preview['after']==left and ref.read_text().strip()==old,preview
        # Actual separate operators competing against the same pinned revision.
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as threads:
            futures=[threads.submit(cli,'branch-advance',tip,expected=old,commit=True,
                                    operator=f'editor-{i}') for i,tip in enumerate((left,right))]
            results=[f.result() for f in futures]
        assert sum(ok for ok,_ in results)==1,results
        winner=next(x for ok,x in results if ok)
        actual=git(bare,'rev-parse','refs/heads/mossrail/round')
        assert actual==winner['after'] and actual in (left,right)
        other=right if actual==left else left
        for expected, target in ((old,other),(actual,other),(actual,old)):
            ok,fail=cli('branch-advance',target,expected=expected,commit=True)
            assert not ok and fail['code'].startswith(('MR_COLLAB_GIT_','MR_COLLAB_REF_')),fail
            assert ref.read_text().strip()==actual
        busy=scoped/'round.lock'
        busy.write_bytes(b'Git fixture lock')
        ok,denied=cli('branch-advance',actual,expected=actual,commit=True)
        assert not ok and denied['code']=='MR_COLLAB_REF_BUSY' and busy.read_bytes()==b'Git fixture lock',denied
        busy.unlink()
        ok,no_change=cli('branch-advance',actual,expected=actual,commit=True)
        assert ok and not no_change['changed'] and (no_change['before'],no_change['after'])==(actual,actual)
        assert not cli('branch-create',left,branch='other/name',commit=True)[0]
        assert not cli('branch-create',left,repo=source,commit=True)[0]
        assert not list(scoped.glob('*.lock'))
        assert (bare/'HEAD').read_text()=='ref: refs/heads/main\n'
    print('Branch CLI: preview, explicit create, exact-tip fast-forward, concurrent operators and no rewind/merge overwrite in real local Git.')


if __name__=='__main__':
    main()
