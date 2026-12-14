"""Dispatch host-controlled builds, binary receipts and signed source packages."""
from pathlib import Path
from mossrail_document import address,decode,encode,fail,Workspace
from mossrail_build_profiles import plan
from mossrail_build_identity import compare
from mossrail_build_artifacts import CAP, inspect_bytes,split_debug
from mossrail_build_package import MAX_ARCHIVE,MAX_DATA,MAX_FILES,build,verify

def need(ok,msg,diagnostic='MR_BUILD_ARGUMENT'):
    if not ok:fail(diagnostic,msg)

def run(root,engine,sub,**opt):
    with Workspace(root,engine,read_only=sub not in ('run','split-debug')) as ws:
        if sub in ('plan','run'):
            chosen=plan(opt['profile'],opt['toolchain'],opt['arch'],opt['jobs'],opt['target'])
            if sub=='plan':return encode({'schema':'mossrail.build-plan/v1',**chosen})
            from mossrail_build_execute import execute
            cache=ws.path.joinpath(*address(opt['cache']))
            r=execute(chosen,cache,mode=opt['mode'],target=opt['target'])
            path=r['artifact'].relative_to(ws.path).as_posix()
            meta=inspect_bytes(ws.read(path,CAP)[0])
            need(meta['sha256']==r['sha256'],'Artifact changed before inspection.','MR_BUILD_ARTIFACT_IO')
            return encode({**r,'artifact':path,'inspection':meta})
        if sub=='inspect':
            return encode(inspect_bytes(ws.read(opt['file'],CAP)[0]))
        if sub=='split-debug':
            def p(k):return ws.path.joinpath(*address(opt[k]))
            return encode(split_debug(p('file'),p('output'),p('debug')))
        if sub=='compare':
            left,right=(decode(ws.read(opt[k],128*1024)[0]) for k in ('left','right'))
            return encode(compare(left,right))
        if sub=='verify':
            return encode(verify(ws.read(opt['file'],MAX_ARCHIVE)[0],ws.read(opt['public_key'],4096)[0]))
        if sub=='package':
            pkg=decode(ws.read(opt['plan'],128*1024)[0])
            need(type(pkg) is dict and {'version','files'}<=pkg.keys()<={'version','files','executables'} and
                 type(pkg['files']) is list and 1<=len(pkg['files'])<=MAX_FILES and
                 all(type(p) is str for p in pkg['files']) and len(set(pkg['files']))==len(pkg['files']),
                 'Package plan must declare a version and unique files.')
            assets={};total=0
            for asset in pkg['files']:
                need(asset!=opt['private_key'],'Signing key may not be a package member.','MR_BUILD_PACKAGE_KEY')
                data=ws.read(asset,MAX_DATA-total)[0];total+=len(data)
                need(b'PRIVATE KEY-----' not in data[:2048],'Private keys may not be packaged.','MR_BUILD_PACKAGE_KEY')
                assets[asset]=data
            return build(assets,ws.read(opt['private_key'],4096)[0],version=pkg['version'],executables=pkg.get('executables',()))
    raise AssertionError(sub)
