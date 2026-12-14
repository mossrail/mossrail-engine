#!/usr/bin/env python3
"""Compile a validated Oficina project to a native replay and standalone WebAssembly page."""
import argparse
import base64
import hashlib
import html
import json
import os
from pathlib import Path
import shutil
import shlex
import subprocess
import sys
import tempfile

from mossrail_document import Fault, Workspace
from mossrail_game_ui import attach_portable
from mossrail_portable_wasi import verify as verify_player_imports

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'tools' / 'portable_runtime'
COMMON = ['core/scene.cpp','core/render.cpp','core/scene_effects.cpp','graphics/renderer.cpp','graphics/text.cpp',
          'graphics/utf8.cpp','audio/synth.cpp','physics/aabb.cpp','physics/dungeon.cpp']
API = 'reset step rgba audio audio_samples report report_size frame width height'.split()

def execute(args):
    subprocess.run([str(a) for a in args],cwd=ROOT,check=True,timeout=420)

def objects(compiler, args, sources, where):
    # No cross-compiler invocation through a shell; each translation unit may be compiled separately.
    out = []
    for i, source in enumerate(sources):
        target = where / f'tu{i}.o'
        execute([compiler,*args,'-c',source,'-o',target])
        out.append(target)
    return out

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project',type=Path,help='Directory, project.json or project.toml.')
    parser.add_argument('--out',type=Path,required=True,help='New directory for index.html, game.json and native replay.')
    parser.add_argument('--game-ui',help='Optional UI scene path relative to --ui-workspace.')
    parser.add_argument('--ui-workspace',type=Path,default=Path.cwd(),help='Workspace root for the optional UI scene and PNGs.')
    parser.add_argument('--title',default='Projeto da Oficina')
    parser.add_argument('--build-dir',type=Path,default=ROOT/'build')
    parser.add_argument('--native-cxx',default=os.getenv('CXX','g++'))
    parser.add_argument('--wasi-cxx',default=os.getenv('WASI_CXX','clang++'))
    parser.add_argument('--wasi-sysroot',type=Path,required=True,help='WASI SDK sysroot containing libc++.')
    parser.add_argument('--native-window',action='store_true',help='Build playable SDL2 desktop host as well.')
    parser.add_argument('--sdl-cflags',help='Override SDL2 development include flags (default: pkg-config).')
    parser.add_argument('--sdl-libs',help='Override SDL2 linker flags (default: pkg-config).')
    a = parser.parse_args()
    try:
        dest = a.out.absolute()
        if dest.exists():
            raise ValueError('output already exists')
        if not a.title.strip() or len(a.title)>80 or any(ord(c)<32 for c in a.title):
            raise ValueError('title must contain 1–80 visible characters')
        for name in [a.native_cxx,a.wasi_cxx]:
            if not shutil.which(name): raise ValueError(f'compiler not found: {name}')
        build = a.build_dir.absolute()
        execute(['make','-j2',f'BUILD_DIR={build}',f'CXX={a.native_cxx}'])
        with tempfile.TemporaryDirectory(prefix='oficina-portable-',dir=dest.parent) as tmp:
            tmp = Path(tmp)
            result = tmp/'result'
            result.mkdir()
            pack = tmp/'pack_project'
            flags = ['-std=c++20','-O2','-DNDEBUG','-I.','-isystem','third_party',f'-I{tmp}']
            # The packer is native and uses the exact original Project parser (including art & music).
            # Link only supporting modules as needed; native engine compilation above owns compatibility.
            native_objects = sorted(p for p in build.glob('*/*.o') if p != build/'cli'/'main.o')
            execute([a.native_cxx,*flags,SRC/'pack_project.cpp',*native_objects,'-lz','-o',pack])
            seed_text = subprocess.check_output([pack, a.project.absolute(), tmp/'portable_project.inc'],
                                                cwd=ROOT, timeout=45, text=True).strip()
            if not seed_text.isascii() or not seed_text.isdecimal() or not 0 <= int(seed_text) <= 0xffffffff:
                raise ValueError('portable project seed invalid')
            seed = int(seed_text)
            exe = result/'oficina-replay'
            execute([a.native_cxx,*flags,'-ffp-contract=off',SRC/'desktop.cpp',SRC/'bridge.cpp',*COMMON,'-o',exe])
            if a.native_window:
                def sdl(explicit,group):
                    return shlex.split(explicit or subprocess.check_output(
                        ['pkg-config',group,'sdl2'],text=True,timeout=30))
                execute([a.native_cxx,*flags,'-ffp-contract=off',*sdl(a.sdl_cflags,'--cflags'),
                         SRC/'window.cpp',SRC/'bridge.cpp',*COMMON,*sdl(a.sdl_libs,'--libs'),
                         '-o',result/'oficina-player'])
            wasm = tmp/'runtime.wasm'
            wasm_flags = ['--target=wasm32-wasi',f'--sysroot={a.wasi_sysroot.absolute()}',*flags,
                          '-ffp-contract=off','-fno-exceptions','-ffunction-sections','-fdata-sections']
            units = objects(a.wasi_cxx,wasm_flags,[SRC/'bridge.cpp',*COMMON],tmp)
            execute([a.wasi_cxx,*wasm_flags,'-mexec-model=reactor','-Wl,--gc-sections',
                     '-Wl,--export-memory','-Wl,--max-memory=134217728',
                     *[f'-Wl,--export=oficina_{api}' for api in API],*units,'-o',wasm])
            wasm_bytes = wasm.read_bytes()
            player_js = (SRC/'player.js').read_text(encoding='utf-8')
            verify_player_imports(wasm_bytes, player_js)
            source = (SRC/'player.html').read_text(encoding='utf-8')
            markup = (source.replace('@OF_JS@',player_js)
                      .replace('@OF_WASM@',base64.b64encode(wasm_bytes).decode('ascii'))
                      .replace('@OF_TITLE@',html.escape(a.title))
                      .replace('@OF_SEED@',str(seed)))
            if a.game_ui:
                with Workspace(a.ui_workspace.absolute(),build/'engine',read_only=True) as workspace:
                    markup=attach_portable(workspace,a.game_ui,markup)
            else:
                markup=markup.replace('<!-- MR_GAME_UI -->','',1)
            (result/'index.html').write_text(markup,encoding='utf-8')
            (result/'game.json').write_text(json.dumps({'version':1,'title':a.title,'entry':'index.html',
                 'files':['index.html']},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            (result/'IDENTIDADE.json').write_text(json.dumps({'runtime':'Oficina C++/WASM',
                'wasm_sha256':hashlib.sha256(wasm_bytes).hexdigest(),'seed':seed,
                'project_snapshot_inc_sha256':hashlib.sha256((tmp/'portable_project.inc').read_bytes()).hexdigest(),
                'index_sha256':hashlib.sha256(markup.encode('utf-8')).hexdigest()},indent=2)+'\n',encoding='utf-8')
            result.rename(dest)
            print(f'Built {dest}; WASM {len(wasm_bytes):,} bytes')
    except (Fault,OSError,ValueError,subprocess.SubprocessError) as e:
        print(f'build-portable: {e}',file=sys.stderr)
        return 1
    return 0

if __name__ == '__main__':
    sys.exit(main())
