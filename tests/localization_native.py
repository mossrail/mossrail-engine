#!/usr/bin/env python3
"""Build/run C++ localization and verify Web export -> native -> Web."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import os
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SEED = r"""
const {catalog}=require('./tools/game-systems-web-runtime.js');
const seed={version:1,fallback:'pt-BR',locales:{
  'pt-BR':{hello:'Olá {name}',seeds:{one:'one {count}',other:'other {count}'},warn:'Aviso'},
  en:{hello:'Hello {name} {site}',extra:'Extra'},
  'en-GB':{regionalOnly:'Welcome {name}'},
  ar:{seeds:{zero:'zero',one:'one',two:'two',few:'few {count}',many:'many {count}',other:'other {count}'}},
  ru:{seeds:{one:'one {count}',few:'few {count}',many:'many {count}',other:'other {count}'}},
  'zh-Hant':{script:'繁體中文'},'zh-Hans':{script:'简体中文'},'sr-Latn':{script:'Latinica'},
  ja:{script:'こんにちは'}
},assets:{ar:{intro:'audio/ar/intro.ogg'},'pt-BR':{intro:'media/base.webm'}}};
process.stdout.write(catalog(seed).exportJSON());
"""
CHECK = r"""
const assert=require('node:assert/strict'),fs=require('node:fs');
const {importCatalog}=require('./tools/game-systems-web-runtime.js');
const a=importCatalog(fs.readFileSync(process.argv[1],'utf8'));
const b=importCatalog(fs.readFileSync(process.argv[2],'utf8'));
assert.equal(a.exportJSON(),b.exportJSON());
assert.equal(b.resolve('ar','seeds',{count:5}).locale,'ar');
assert.equal(b.text('zh-TW','script'),'繁體中文');
assert.equal(b.asset('en','intro'),'media/base.webm');
console.log('Web export -> native -> Web catalog: identical versioned data');
"""


def run():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cxx", default=os.environ.get("CXX", "g++"))
    args = p.parse_args()
    with TemporaryDirectory(prefix="mossrail-native-l10n-") as directory:
        here = Path(directory)
        web, native, exe = [here / x for x in ("web.json", "native.json", "native_localization")]
        web.write_bytes(subprocess.check_output(["node", "-e", SEED], cwd=ROOT, timeout=10))
        subprocess.run([
            args.cxx, "-I.", "-isystem", "third_party", "-std=c++20", "-O0", "-Wall",
            "-Wextra", "-Wpedantic", "tests/localization_native.cpp",
            "core/localization_native.cpp", "parsers/data.cpp", "-o", str(exe),
        ], cwd=ROOT, check=True, timeout=150)
        subprocess.run([exe, web, native], check=True, timeout=10)
        subprocess.run(["node", "-e", CHECK, web, native], cwd=ROOT, check=True, timeout=10)


if __name__ == "__main__":
    run()
