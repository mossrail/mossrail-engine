#!/usr/bin/env python3
"""Attach an optional campaign profile to a copy of the standalone Mossrail Web player."""
import argparse
import base64
from pathlib import Path
import re

from mossrail_document import Fault, decode, encode

TOOLS = Path(__file__).resolve().parent
SCRIPTS = ('game-inventory-runtime.js', 'quest-web-runtime.js', 'gameplay-quest-inventory.js',
           'mossrail-portable-gameplay.js')
LIMIT = 24 * 1024 * 1024
PROFILE_MAX = 256 * 1024
BOOT = """<script>
(() => {
  "use strict";
  const profile=JSON.parse(new TextDecoder().decode(Uint8Array.from(atob('%s'),c=>c.charCodeAt(0))));
  const previous=globalThis.MossrailPortableExtensions??[];
  if(!Array.isArray(previous)||previous.some(extension=>extension?.id==='gameplay'))
    throw new Error('Registro de extensões incompatível ou gameplay duplicado.');
  globalThis.MossrailPortableExtensions=Object.freeze([
    ...previous,Object.freeze({id:'gameplay',connect:()=>MossrailPortableGameplay.connect(profile)})
  ]);
})();
</script>
"""

def transform(entry, profile):
    template = (TOOLS / 'portable_runtime/player.js').read_text(encoding='utf-8')
    stock = f'<script>{template}</script>'
    # Attach only to the current audited portable host. Do not silently emit a
    # campaign for an older player that will never observe engine events.
    if ('MossrailPortableExtensions' not in template or len(entry) > LIMIT or
            entry.count(stock) != 1 or 'MossrailPortableGameplay' in entry):
        raise ValueError('Expected exactly one stock Mossrail portable player with the extension hook.')
    if len(profile) > PROFILE_MAX:
        raise ValueError('Gameplay profile exceeds 256 KiB.')
    doc = decode(profile)
    if type(doc) is not dict or type(doc.get('version')) is not int or doc['version'] != 1:
        raise ValueError('Expected a portable bridge profile version 1.')
    b64 = base64.b64encode(encode(doc)).decode('ascii')
    deps = []
    for name in SCRIPTS:
        js = (TOOLS / name).read_text(encoding='utf-8')
        if re.search(r'</script', js, re.IGNORECASE):
            raise ValueError('Unexpected script closing sequence in local runtime sources.')
        deps.append('<script>' + js + '</script>\n')
    return entry.replace(stock, ''.join(deps) + BOOT % b64 + stock)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--entry', type=Path, required=True)
    p.add_argument('--profile', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    try:
        if a.entry.stat().st_size > LIMIT or a.profile.stat().st_size > PROFILE_MAX:
            raise ValueError('Input exceeds file size limit.')
        result = transform(a.entry.read_text(encoding='utf-8'), a.profile.read_bytes())
        with a.out.open('x', encoding='utf-8') as out:
            out.write(result)
    except (OSError, UnicodeError, ValueError, Fault) as e:
        p.exit(2, f'Portable gameplay: {e}\n')


if __name__ == '__main__':
    main()
