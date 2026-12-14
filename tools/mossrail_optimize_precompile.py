"""Measure dependency-keyed reuse with a real fixed native compilation."""
from pathlib import Path
from tempfile import TemporaryDirectory
from mossrail_build_execute import execute
from mossrail_build_profiles import plan
from mossrail_document import fail

def run(root,spec):
    if spec!={'profile':'release'}:
        fail('MR_OPTIMIZE_PRECOMPILE','Only the fixed native release probe may be precompiled.')
    chosen=plan('release',target='probe')
    with TemporaryDirectory(prefix='mossrail-precompile-') as d:
        p=Path(d)/'private'
        before=execute(chosen,p,mode='full',target='probe')
        after=execute(chosen,p,mode='incremental',target='probe')
    if before['sha256']!=after['sha256'] or not after['cache_hit'] or after['changed'] or not before['changed']:
        fail('MR_OPTIMIZE_PRECOMPILE','Cached compiler artifact differs or was recompiled.')
    def evidence(x):
        return {k:x[k] for k in ('cache_key','rebuilt_objects','cache_hit','changed','duration_ms','source_sha256','elf')}
    return {'schema':'mossrail.optimize-precompile/v1','artifact_equal':True,
            'sha256':before['sha256'],'baseline':evidence(before),'optimized':evidence(after)}
