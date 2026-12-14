#!/usr/bin/env python3
"""Embed editor extensions and the reviewed portable player in the offline editor."""
import argparse
import json
from pathlib import Path
import re

TOOLS = Path(__file__).resolve().parent
BEGIN = '<!-- mossrail-workbench:begin -->'
END = '<!-- mossrail-workbench:end -->'
CSS_BEGIN = '<!-- mossrail-workbench-style:begin -->'
CSS_END = '<!-- mossrail-workbench-style:end -->'
MODULES = ('editor-game-view', 'editor-workspace', 'editor-command-workbench', 'editor-scene-history', 'editor-specialized')


EARLY_MODULES = ('editor-scene-snap', 'editor-scene-arrange', 'editor-scene-selection',
                 'editor-scene-geometry', 'editor-scene-gizmos', 'editor-scene-effects', 'editor-scene-terrain', 'editor-scene-prefab-plan',
                 'editor-collab-review', 'editor-collab-handoff', 'editor-collab-live')
 
def js_data(value):
    # A literal embedded in an HTML script, not a document interpreted as code.
    return json.dumps(value, ensure_ascii=True).replace("<", "\\u003c").replace(">", "\\u003e")


def strip(source, begin, end):
    return re.sub(re.escape(begin) + r'.*?' + re.escape(end) + r'\n?', '', source, flags=re.S)


def build(source):
    source = strip(strip(source, BEGIN, END), CSS_BEGIN, CSS_END)
    js = []
    styles = []
    early = []
    for name in (*EARLY_MODULES, *MODULES):
        code = TOOLS / (name + '.js')
        style = TOOLS / (name + '.css')
        if code.is_file():
            raw = code.read_text(encoding='utf-8')
            if re.search(r'</script', raw, re.I):
                raise ValueError(f'{code.name}: raw closing script tag in embeddable source.')
            if name == 'editor-game-view':
                template = (TOOLS / 'portable_runtime/player.html').read_text(encoding='utf-8')
                player = (TOOLS / 'portable_runtime/player.js').read_text(encoding='utf-8')
                raw = ('const PLAYER_TEMPLATE=' + js_data(template) + ';\nconst PLAYER_JS='
                       + js_data(player) + ';\n' + raw)
            if name == 'editor-specialized':
                from mossrail_specialized import catalog
                raw = 'const SPECIALIZED_CATALOG=' + js_data(catalog()) + ';\n' + raw
            (early if name in EARLY_MODULES else js).append('<script>\n{\n' + raw + '\n}\n</script>')
        if style.is_file():
            raw = style.read_text(encoding='utf-8')
            if re.search(r'</style', raw, re.I):
                raise ValueError(f'{style.name}: raw closing style tag in embeddable source.')
            styles.append(raw)
    if source.count('</body>') != 1 or source.count('</head>') != 1:
        raise ValueError('Invalid editor template boundary.')
    return source.replace('</head>', CSS_BEGIN+'\n<style>\n'+'\n'.join(styles)+'\n</style>\n'+'\n'.join(early)+'\n'+CSS_END+'\n</head>').replace(
        '</body>', BEGIN+'\n'+'\n'.join(js)+'\n'+END+'\n</body>')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--editor', type=Path, default=TOOLS/'scene-editor.html')
    p.add_argument('--check', action='store_true')
    a = p.parse_args()
    original = a.editor.read_text(encoding='utf-8')
    expected = build(original)
    if a.check:
        if original != expected:
            p.exit(1, 'Editor workbench HTML is out of date.\n')
    else:
        a.editor.write_text(expected, encoding='utf-8')
