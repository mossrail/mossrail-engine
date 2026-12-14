"""Local desktop plans and exact pinned PE, ELF, or offline-player packages."""

import base64
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import platform
import re
import struct
import zipfile

from mossrail_build_artifacts import elf
from mossrail_build_profiles import plan as build_plan
from mossrail_document import address, fail
from mossrail_portable_wasi import verify as verify_wasi


BASE = Path(__file__).resolve().parent / 'portable_runtime'
TARGETS = {'linux','linux-headless','windows','windows-headless','steam-deck'}
ALIAS = {'x86_64':'x86_64','amd64':'x86_64','aarch64':'aarch64','arm64':'aarch64'}
PE = {0x8664:'x86_64',0xaa64:'aarch64'}
PIN = re.compile(r'[a-f0-9]{64}\Z')
WASM = re.compile(rb'<script id="oficina-wasm" type="application/octet-stream">([A-Za-z0-9+/=]+)</script>')
SAFE_NAME = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,79}\Z')
DEVICE = re.compile(r'(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])\Z',re.I)
BYTE_LIMIT = 64 * 1024 * 1024
REPLAY_UNITS = ('tools/portable_runtime/desktop.cpp','tools/portable_runtime/bridge.cpp','core/scene.cpp',
                'core/render.cpp','core/scene_effects.cpp','graphics/renderer.cpp','graphics/text.cpp',
                'graphics/utf8.cpp','audio/synth.cpp','physics/aabb.cpp','physics/dungeon.cpp')


def need(ok,message,code='MR_PLATFORM_DESKTOP'):
    if not ok:
        fail(code,message)


def plan(target,arch):
    need(type(target) is str and target in TARGETS and type(arch) is str and arch in ALIAS,
         'Expected a supported desktop target and architecture.')
    arch=ALIAS[arch]
    need(target!='steam-deck' or arch=='x86_64','The supported Steam Deck target is Linux x86_64.')
    native_os='windows' if target.startswith('windows') else 'linux'
    native=(native_os=='linux' and target!='steam-deck')
    b=None
    if native:
        tc='native' if arch==ALIAS.get(platform.machine().lower()) and platform.system()=='Linux' else 'linux-cross'
        p=build_plan('headless' if target.endswith('headless') else 'release',tc,arch,1)
        b={'argv':['./mossrail','build-system','run','--profile',p['profile'],'--toolchain',tc,'--arch',arch,'--jobs','1'],
           'compiler':p['compiler'],'compiler_present':Path(p['compiler']).is_file(),'artifact':p['artifact']}
    web=None if target.endswith('headless') else {
        'build_argv':['python3','tools/build_portable_runtime.py','<PROJECT>','--out','<NEW_BASE_DIR>',
                      '--wasi-cxx','<LOCAL_WASI_CLANG>','--wasi-sysroot','<LOCAL_WASI_SYSROOT>'],
        'controller_argv':['python3','tools/portable_runtime/package_accessibility.py','<VERIFIED_BASE_DIR>',
                           '--out','<NEW_HTML>'],
        'launch':'Open the exported index.html in a compatible offline browser.',
        'fallback':'CPU-rendered WASM; no DirectX, Vulkan, WebGPU or native Deck driver implied.'}
    window=None if web is None or native_os!='linux' else {
        'build_argv':[*web['build_argv'],'--native-window'],'dependencies':['local SDL2 development libraries','pkg-config'],
        'artifact':'oficina-player','controls':'Keyboard in the shipped SDL2 window. Browser Gamepad API adapter is separate.'}
    replay=None
    if native_os=='windows':
        compiler='x86_64-w64-mingw32-clang++' if arch=='x86_64' else 'aarch64-w64-mingw32-clang++'
        replay={'host_prepare':[
            ['make','-j1','BUILD_DIR=<NEW_HOST_BUILD_DIR>'],
            ['g++','-std=c++20','-I.','-isystem','third_party','tools/portable_runtime/pack_project.cpp',
             '<EXPAND_HOST_OBJECTS_EXCEPT_cli/main.o>','-lz','-o','<NEW_PACKER>'],
            ['<NEW_PACKER>','<PROJECT>','<PRIVATE_HEADERS_DIR>/portable_project.inc']],
            'cross_compile':[compiler,'-std=c++20','-O2','-DNDEBUG','-ffp-contract=off','-I.','-isystem','third_party',
                             '-I<PRIVATE_HEADERS_DIR>','-static',*REPLAY_UNITS,'-o','<NEW_REPLAY_EXE>'],
            'prerequisites':'Linux host toolchain plus separately installed LLVM-MinGW SDK for the selected CPU; expand the host object list into individual argv elements.',
            'scope':'Replay-only console executable; stdin is one existing portable control mask (0..63) per tick, stdout has per-tick JSON. Not the Windows authoring engine, native window, or a tested Windows executable.'}
    return {'schema':'mossrail.platform-desktop-plan/v1','target':target,'os':native_os,'arch':arch,
            'native_build':b,'native_import_format':'pe' if native_os=='windows' else 'elf','offline_web':web,
            'native_window_recipe':window,
            'portable_native_replay_recipe':replay,
            'native_limit':('Current complete engine needs Unix/Linux components; Windows accepts a separately built PE but no native compiler route is certified.'
                            if native_os=='windows' else 'ELF compatibility or physical Deck controls require a target-specific runtime test.'),
            'native_controller':'Not attested by an executable header; shipped SDL2 window currently handles keyboard.'}


def pe(raw):
    need(len(raw)>=64 and raw[:2]==b'MZ','Malformed PE DOS header.')
    start=struct.unpack_from('<I',raw,60)[0]
    need(64<=start<=len(raw)-24 and raw[start:start+4]==b'PE\0\0','PE signature or COFF header missing.')
    machine,nsections,_,_,_,optlen,flags=struct.unpack_from('<HHIIIHH',raw,start+4)
    pos=start+24
    end=pos+optlen
    need(machine in PE and 1<=nsections<=96 and 112<=optlen<=1024 and end+40*nsections<=len(raw)
         and flags&2 and not flags&0x2000,'Expected an executable PE32+ COFF header, not a DLL or object.')
    magic=struct.unpack_from('<H',raw,pos)[0]
    entry=struct.unpack_from('<I',raw,pos+16)[0]
    image,headers=struct.unpack_from('<II',raw,pos+56)
    subsystem=struct.unpack_from('<H',raw,pos+68)[0]
    need(magic==0x20b and subsystem in (2,3) and end+40*nsections<=headers<=len(raw) and
         0<entry<image<=2**31,'Expected a bounded Windows GUI or console PE32+ image.')
    executable=False
    for i in range(nsections):
        row=end+40*i
        virtual_size,rva,size,offset=struct.unpack_from('<IIII',raw,row+8)
        traits=struct.unpack_from('<I',raw,row+36)[0]
        need(rva+max(virtual_size,size)<=image and (not size or headers<=offset<=len(raw)-size),
             'PE section lies outside the file or its image.')
        executable|=bool(traits&0x20000000 and size and rva<=entry<rva+min(size,virtual_size or size))
    need(executable,'PE entry point does not land in a file-backed executable section.')
    return {'format':'pe','machine':PE[machine],'bits':64,'subsystem':'console' if subsystem==3 else 'gui',
            'machine_id':machine,'sections':nsections}


def elf_desktop(raw):
    need(len(raw)>=64 and raw[:6]==b'\x7fELF\x02\x01','Expected a little-endian ELF64 executable.')
    info=elf(raw)
    entry,off=struct.unpack_from('<QQ',raw,24)
    size,count=struct.unpack_from('<HH',raw,54)
    need(info['elf_type'] in (2,3) and 0<entry and count<=4096 and size==56 and off>0,
         'ELF does not have bounded executable program headers.')
    exec_load=False
    for i in range(count):
        kind,flags,_,vaddr,_,file_bytes,mem_bytes,_=struct.unpack_from('<IIQQQQQQ',raw,off+56*i)
        exec_load|=bool(kind==1 and flags&1 and vaddr<=entry<vaddr+min(file_bytes,mem_bytes))
    need(exec_load,'ELF entry point does not land in a file-backed executable segment.')
    return {k:info[k] for k in ('format','machine','bits','elf_type','interpreter','dependencies','build_id')}


def player(raw, require_controller):
    from binascii import Error

    player_js=(BASE/'player.js').read_bytes()
    need(len(raw)<=12*1024*1024 and raw.lower().startswith(b'<!doctype html') and
         raw.count(b'<script>'+player_js+b'</script>')==1,'Expected the pinned bundled offline-player wrapper.')
    payloads=WASM.findall(raw)
    need(len(payloads)==1,'Expected exactly one embedded WASM module.')
    try:
        wasm=base64.b64decode(payloads[0],validate=True)
    except Error:
        fail('MR_PLATFORM_DESKTOP','Malformed embedded WASM base64.')
    imports=verify_wasi(wasm,player_js.decode('utf-8'))
    template=(BASE/'player.html').read_bytes()
    title=re.search(rb'<title>([^<>\x00-\x1f]{1,600})</title>',raw)
    seed=re.search(rb'<meta name="mossrail-seed" content="([0-9]{0,10})">',raw)
    need(title is not None and seed is not None and (not seed[1] or int(seed[1])<=0xffffffff),
         'Invalid pinned wrapper title or seed.')
    values={b'TITLE':title[1],b'SEED':seed[1],b'WASM':payloads[0],b'JS':player_js}
    render=lambda source: re.sub(rb'@OF_(TITLE|SEED|WASM|JS)@', lambda m:values[m[1]],source)
    plain=render(template.replace(b'<!-- MR_GAME_UI -->',b'',1))
    controller=False
    if raw!=plain:
        transcript=re.search(rb'<script>globalThis\.MossrailA11yTranscripts = (\{[^<\r\n]{0,65536}\});</script>',raw)
        need(transcript is not None,'Unknown executable HTML wrapper extension.')
        try:
            text=json.loads(transcript[1])
        except (ValueError,RecursionError):
            fail('MR_PLATFORM_DESKTOP','Invalid accessibility transcript data.')
        need(type(text) is dict and len(text)<=32 and all(type(v) is str and len(v)<=240 for v in text.values())
             and json.dumps(text,ensure_ascii=True,sort_keys=True).replace('<','\\u003c').encode()==transcript[1],
             'Accessibility transcript must be inert canonical text data.')
        modules=[(BASE/name).read_bytes() for name in ('accessibility-prefs.js','accessibility-panel.js',
                                                      'accessibility-captions.js','accessibility-boot.js')]
        modules.insert(-1,b'globalThis.MossrailA11yTranscripts = '+transcript[1]+b';')
        extra=b'\n'.join(b'<script>'+j+b'</script>' for j in modules)
        with_accessibility=render(template.replace(b'<script>@OF_JS@</script>',extra+b'\n<script>@OF_JS@</script>'))
        need(raw==with_accessibility,'HTML differs from the shipped offline accessibility wrapper.')
        controller=True
    need(not require_controller or controller,'Steam Deck browser packaging requires the shipped Gamepad API bridge.')
    return {'format':'offline-html-wasm','machine':'wasm32','wasm_sha256':sha256(wasm).hexdigest(),
            'imports':len(imports),'keyboard_bridge':True,'gamepad_bridge':controller,
            'hardware_tested':False,'trust_scope':'Exact shipped wrapper and WASI imports; untrusted game WASM must not be executed merely because its hash matches.'}


def safe_arc(path):
    names=address(path)
    need(all(SAFE_NAME.fullmatch(n) and not n.endswith('.') and not DEVICE.fullmatch(n.split('.')[0]) for n in names),
         'Portable archive paths must be safe on Windows and Linux.')
    return '/'.join(names)


def pinned(workspace,row,limit):
    need(type(row) is dict and row.keys()=={'path','sha256'} and type(row['sha256']) is str and PIN.fullmatch(row['sha256']),
         'Artifact and project inputs require exact SHA-256 pins.')
    path=safe_arc(row['path'])
    raw=workspace.read(path,limit)[0]
    need(bool(raw) and sha256(raw).hexdigest()==row['sha256'],'Pinned artifact does not match selected bytes.')
    return path,raw


def prepare(workspace,spec):
    required={'target','arch','artifact'}
    need(type(spec) is dict and required<=spec.keys()<=required|{'mode','project','project_files'},'Invalid desktop plan fields.')
    p=plan(spec['target'],spec['arch'])
    mode=spec.get('mode','native')
    need(type(mode) is str and mode in ('native','offline-web'),'Unknown desktop package mode.')
    _,raw=pinned(workspace,spec['artifact'],BYTE_LIMIT)
    if mode=='offline-web':
        need(p['offline_web'] is not None and not {'project','project_files'}&spec.keys(),'Offline Web is an already embedded graphical game.')
        details=player(raw,p['target']=='steam-deck')
        entry='index.html'
    else:
        details=pe(raw) if p['native_import_format']=='pe' else elf_desktop(raw)
        need(details['machine']==p['arch'],'Native header architecture differs from the target.')
        if p['target']=='windows-headless':
            need(details['subsystem']=='console','Windows headless requires a console-subsystem executable.')
        if p['target']=='linux-headless':
            need(details['interpreter'] is None and not details['dependencies'],'Linux headless package requires a self-contained static ELF.')
        entry='engine.exe' if details['format']=='pe' else 'engine'
    details.update(bytes=len(raw),sha256=spec['artifact']['sha256'])
    files={entry:raw}
    project=spec.get('project')
    if 'project_files' in spec or project is not None:
        need(type(project) is str and project.endswith(('.json','.toml')) and type(spec.get('project_files')) is list and
             1<=len(spec['project_files'])<=64,'Expected an explicit native project entry and bounded pinned files.')
        total=len(raw)
        for row in spec['project_files']:
            path,data=pinned(workspace,row,8*1024*1024)
            path='project-files/'+path
            folded=path.casefold()
            need(not any(folded==q.casefold() or folded.startswith(q.casefold()+'/') or q.casefold().startswith(folded+'/') for q in files),
                 'Colliding package paths.')
            files[path]=data
            total+=len(data)
            need(total<=BYTE_LIMIT,'Desktop package exceeds its aggregate byte limit.')
        project='project-files/'+safe_arc(project)
        need(project in files,'Project entry is absent from the pinned file set.')
    report={'schema':'mossrail.platform-desktop/v1','ok':True,'plan':p,'mode':mode,'artifact':details,
            'entry':entry,'project':project,'package_files':sorted(files),
            'scope':'Format and exact bytes checked; no OS, GPU, controller hardware, license or signature attestation.'}
    return report,files


def run(workspace,spec):
    return prepare(workspace,spec)[0]


verify=run


def package(workspace,spec):
    """Return a deterministic ZIP and receipt without writing or executing the selected files."""
    report,files=prepare(workspace,spec)
    entry,project=report['entry'],report['project']
    if report['mode']=='offline-web':
        usage='Open index.html in a compatible local browser.\n'
    elif entry=='engine':
        usage='After extracting, ensure engine is executable.\n'
        usage+=f'./engine --project {project} --headless 1 --frames 120 --out ./preview\n' if project else './engine --help\n'
    else:
        usage='Use only a PE obtained from a trusted builder. No Authenticode, DLL or Windows launch test was performed.\n'
        usage+='Run engine.exe with the arguments documented by its builder.\n'
    files['RUN.txt']=usage.encode('utf-8')
    report['package_files']=sorted([*files,'MOSSRAIL-DESKTOP.json'])
    doc={**report,'contents':[{'path':k,'bytes':len(v),'sha256':sha256(v).hexdigest()} for k,v in sorted(files.items())]}
    files['MOSSRAIL-DESKTOP.json']=json.dumps(doc,ensure_ascii=True,sort_keys=True,separators=(',',':')).encode()+b'\n'
    dst=BytesIO()
    with zipfile.ZipFile(dst,'w') as z:
        for name,data in sorted(files.items()):
            zi=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0))
            zi.create_system=3
            zi.external_attr=(0o100755 if name=='engine' else 0o100644)<<16
            z.writestr(zi,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
    blob=dst.getvalue()
    return blob,{**doc,'archive_sha256':sha256(blob).hexdigest(),'archive_bytes':len(blob)}
