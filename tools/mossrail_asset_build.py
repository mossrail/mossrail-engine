"""Pinned offline asset build, reimport, dependency keys and chunk receipts."""
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path, PurePosixPath
import os
import json
import shutil
import subprocess
import sys

from mossrail_document import address, decode, encode, fail

SOURCE_MAX = 8 * 1024 * 1024
PLAN_MAX = 128 * 1024
BATCH_MAX = 64 * 1024 * 1024
OUTPUT_BATCH_MAX = 128 * 1024 * 1024
BLOCK = 64 * 1024
RECIPE_VERSION = 'mossrail.asset-build-converters/v1'
ROUTES = {
    'image': frozenset('png jpg jpeg webp bmp tga tiff tif dds'.split()),
    'media': frozenset('wav ogg flac mp3 opus mp4 webm ttf otf'.split()),
    'data': frozenset('json toml yaml yml csv tmx ldtk'.split()),
    'model': frozenset('obj gltf glb'.split()),
}


def need(ok, code, message):
    if not ok:
        fail(code, message)


def digest(raw):
    return sha256(raw).hexdigest()


def package(name):
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def converter_id(kind, ext):
    if kind == 'image':
        return {'pillow': package('Pillow')}
    if kind == 'data' and ext in ('yaml','yml'):
        return {'pyyaml': package('PyYAML')}
    if kind == 'media':
        if ext in ('ttf','otf','woff2'):
            return {'fonttools':package('fonttools'),'brotli':package('Brotli')}
        tools = {}
        for name in ('ffmpeg','ffprobe'):
            path = shutil.which(name, path='/usr/bin:/usr/local/bin:/bin')
            if path is None:
                return {name:None}
            try:
                marker=subprocess.run([path,'-version'],check=True,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                                      timeout=4,env={'LANG':'C','PATH':'/usr/bin:/bin'}).stdout
            except (OSError,subprocess.SubprocessError):
                fail('MR_ASSET_DEPENDENCY','Cannot inspect the local media converter.')
            tools[name]=digest(marker)
        return tools
    return {'python': '.'.join(map(str,sys.version_info[:3]))}


def convert(kind, ext, raw, profile):
    if kind == 'image':
        from mossrail_asset_image import build
    elif kind == 'media':
        from mossrail_asset_media import build
    elif kind == 'model':
        from mossrail_asset_models import build
    else:
        from mossrail_asset_data import build
    outputs, metadata = build(raw, ext, profile)
    return {'artifacts': {suffix.removeprefix('.'): data for suffix,data in outputs.items()}, 'meta': metadata}


def build(workspace, root, plan, cache, emit=None, artifact=None, *, max_entries=64):
    """Always verify inputs; reuse derivatives only for verified identical recipes."""
    from mossrail_asset_cache import Cache
    from mossrail_asset_plan import validate
    need((emit is None) == (artifact is None), 'MR_ASSET_SELECT', 'Choose both an asset ID and an artifact suffix.')
    place = address(cache)
    raw, _ = workspace.read(plan, PLAN_MAX if max_entries==64 else 512*1024)
    table = validate(decode(raw),max_entries=max_entries)
    profile = table['profile']
    inputs = {row['id']:row for row in table['assets']}
    if emit is not None:
        need(emit in inputs, 'MR_ASSET_SELECT', 'The requested asset ID is not in the plan.')
    for row in table['assets']:
        source_parts=address(row['path'])
        need(source_parts[:len(place)] != place, 'MR_ASSET_PATH', 'A source may not come from its build cache.')
    need(address(plan)[:len(place)] != place, 'MR_ASSET_PATH', 'The plan must remain outside the build cache.')

    source_total=0
    sources={}
    for row in table['assets']:
        raw, _ = workspace.read(row['path'],SOURCE_MAX)
        source_total += len(raw)
        need(source_total <= BATCH_MAX,'MR_ASSET_LIMIT','Asset batch exceeds 64 MiB of input.')
        if raw.startswith(b'version https://git-lfs.github.com/spec/v1\n'):
            fail('MR_ASSET_LFS','A Git LFS pointer is present instead of asset content.',asset=row['id'])
        need(digest(raw)==row['sha256'],'MR_ASSET_PIN','Source content does not match its pinned SHA-256.')
        suffix=PurePosixPath(row['path']).suffix[1:].lower()
        normalized={'jpeg':'jpg','tif':'tiff','yml':'yaml'}
        chosen=normalized.get(row.get('format',suffix),row.get('format',suffix))
        need(chosen == normalized.get(suffix,suffix),
             'MR_ASSET_UNSUPPORTED', 'Custom format must be an approved alias for the source suffix.')
        need(chosen in ROUTES[row['kind']],'MR_ASSET_UNSUPPORTED','This format has no enabled local importer.')
        sources[row['id']] = (chosen,raw)
    key_by_id={}
    evidence=[]
    chosen_payload=None
    tool_ids={}
    output_total=0
    adapter_files={'image':'image','media':'media','data':'data','model':'models'}
    with Cache(str(Path(os.path.abspath(root)).joinpath(*place))) as store:
        for row in table['assets']:
            name=row['id']
            ext,payload=sources.pop(name)
            kind=row['kind']
            if (kind,ext) not in tool_ids:
                adapter=Path(__file__).with_name('mossrail_asset_'+adapter_files[kind]+'.py')
                tool_ids[kind,ext]={'local':converter_id(kind,ext),'adapter':digest(adapter.read_bytes())}
            dependency_keys={dep:key_by_id[dep] for dep in sorted(row['deps'])}
            identity={'recipe':RECIPE_VERSION,'source_sha256':row['sha256'],'kind':kind,'format':ext,
                      'profile':profile,'tool':tool_ids[kind,ext],'dependencies':dependency_keys}
            key=digest(json.dumps(identity,sort_keys=True,separators=(',',':')).encode('utf-8'))
            key_by_id[name]=key
            result=store.get(key)
            hit=result is not None
            if not hit:
                result=convert(kind,ext,payload,profile)
            declared={PurePosixPath(inputs[d]['path']).as_posix() for d in row['deps']}
            parent=PurePosixPath(row['path']).parent
            references=result['meta'].get('declared_references',[])
            need(type(references) is list and all(type(ref) is str and
                 parent.joinpath(*address(ref)).as_posix() in declared for ref in references),
                 'MR_ASSET_REFERENCE','A referenced local file must be pinned as a direct asset dependency.')
            if not hit:
                store.put(key,result)
            artifacts=[]
            for suffix,data in sorted(result['artifacts'].items()):
                output_total+=len(data)
                need(output_total<=OUTPUT_BATCH_MAX,'MR_ASSET_LIMIT','Built batch exceeds 128 MiB of derivatives.')
                chunks=[{'offset':i,'bytes':len(data[i:i+BLOCK]),'sha256':digest(data[i:i+BLOCK])}
                        for i in range(0,len(data),BLOCK)]
                artifacts.append({'suffix':suffix,'bytes':len(data),'sha256':digest(data),'stream_chunks':chunks})
                if name==emit and suffix==artifact:
                    chosen_payload=data
            evidence.append({'id':name,'source_sha256':row['sha256'],'source_bytes':len(payload),'key':key,
                             'deps':dependency_keys,'cache_hit':hit,'artifacts':artifacts,'metadata':result['meta'],
                             'origin':row['origin'],'license':row['license'],'author':row['author']})
    if emit is not None:
        need(chosen_payload is not None,'MR_ASSET_SELECT','This derivative suffix does not exist for the chosen asset.')
        return chosen_payload
    return {'schema':'mossrail.asset-build-report/v1','profile':profile,'entries':evidence,
            'input_bytes':source_total,'chunk_bytes':BLOCK}
