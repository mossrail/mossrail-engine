"""Validate a portable build against the exact import surface of the shipped player."""
import re
from mossrail_build_artifacts import wasm
from mossrail_document import fail

def verify(raw,player):
    if type(player) is not str or len(player)>2*1024**2:
        fail('MR_PORTABLE_IMPORTS','Expected the shipped player source.')
    blocks=re.findall(r'\bconst wasi=\{\n(.*?)\n\s*\};',player,flags=re.S)
    if len(blocks)!=1:
        fail('MR_PORTABLE_IMPORTS','Could not locate the single player import table.')
    keys=[]
    for line in blocks[0].splitlines():
        m=re.fullmatch(r'\s*([a-z][a-z0-9_]*)\s*:[^,]+,\s*',line)
        if not m:
            fail('MR_PORTABLE_IMPORTS','Player import table needs one explicit name per line.')
        keys.append(m[1])
    if not keys or len(set(keys))!=len(keys):
        fail('MR_PORTABLE_IMPORTS','Player import names are empty or duplicated.')
    records=wasm(raw)['imports']
    for entry in records:
        if entry['module']!='wasi_snapshot_preview1' or entry['kind']!='function' or entry['name'] not in keys:
            fail('MR_PORTABLE_UNSUPPORTED_IMPORT','WASM import is not supported by the offline player.',
                 import_name=entry['name'],module=entry['module'],kind=entry['kind'])
    return records
