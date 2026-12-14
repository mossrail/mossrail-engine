"""Compile an offline game UI from a bounded, inert component document."""
import base64
from hashlib import sha256
from pathlib import Path
import re

from mossrail_document import encode,decode,fail

SCHEMA='mossrail.game-ui/v1'
ID=re.compile(r'[A-Za-z][A-Za-z0-9_.-]{0,62}\Z')
COLOR=re.compile(r'#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?\Z')
ASSET_SHA=re.compile(r'[a-f0-9]{64}\Z')
FIELDS=set(('id type kind label text children direction layout columns gap padding margin anchor options rows min max step '
            'value target tooltip asset disabled hidden className drag drop draggable dropTarget tab tabs columnsDef '
            'virtual rowHeight height maxHeight width title open role href mask point world matrix reducedMotion transition '
            'droppable selected rich richText checked action name variants orientation items src placeholder key font atlas maxLength alt runs scale mode'
            ).split())
FONT={'system','mono','system-ui','sans-serif','serif','monospace'}
LAYOUT={'canvas','container','panel','flex','grid','row','column','section','stack','viewport','hud','scroll','modal','dialog','window','tabs','tab','diegetic','group'}
TYPES=set(('container canvas panel flex grid row column section stack viewport hud label text richtext rich-text atlas-text button input textarea '
           'checkbox radio slider select dropdown scroll progress bar tooltip modal dialog window tabs tab list virtual-list '
           'table icon image mask diegetic spacer group range number text-area virtualList img'
           ).split())

def need(ok,msg):
    if not ok: fail('MR_GAME_UI',msg)

def bounded(v,depth=0):
    need(depth<=10,'Widget data nesting is too deep.')
    if v is None or type(v) is bool: return
    if type(v) in (int,float):
        need(-1_000_000<=v<=1_000_000,'Widget number is out of range.')
    elif type(v) is str:
        need(len(v)<=2048 and not any(0xD800<=ord(c)<=0xDFFF or c=='\0' for c in v),'Invalid widget text.')
    elif type(v) is list:
        need(len(v)<=1024,'Widget table exceeds 1024 values.')
        for x in v: bounded(x,depth+1)
    elif type(v) is dict:
        need(len(v)<=64 and all(ID.fullmatch(k) and k not in {'prototype','constructor'} for k in v),
             'Invalid nested widget field.')
        for x in v.values(): bounded(x,depth+1)
    else: need(False,'Invalid widget value.')

def nums(xs,n):
    return type(xs) is list and len(xs)==n and all(type(x) in (int,float) and -1e6<=x<=1e6 for x in xs)

def prepare(workspace,path):
    d=decode(workspace.read(path,512*1024)[0])
    need(type(d) is dict and {'schema','components'}<=d.keys()<={'schema','components','theme','assets','title','camera','viewport','reducedMotion'},
         'Expected a versioned game UI component document.')
    need(d['schema']==SCHEMA,'Unsupported game UI schema.')
    theme=d.get('theme',{})
    need(type(theme) is dict and theme.keys()<={'background','surface','text','accent','font','scale','name','reducedMotion'},'Unknown theme field.')
    for key,value in theme.items():
        if key in {'background','surface','text','accent'}:
            need(type(value) is str and COLOR.fullmatch(value),'Theme colors must use hex RGB/RGBA.')
        elif key=='font': need(type(value) is str and value in FONT,'Use a supported generic typeface.')
        elif key=='scale': need(type(value) in (int,float) and .75<=value<=2,'Theme scale must be in [0.75, 2].')
        else: bounded(value)
    if 'title' in d: need(type(d['title']) is str and len(d['title'])<=160,'Invalid UI title.')
    if 'camera' in d: need((type(d['camera']) is dict and d['camera'].keys()=={'matrix'} and nums(d['camera']['matrix'],16)) or nums(d['camera'],16),'Expected column-major camera matrix.')
    if 'reducedMotion' in d: need(type(d['reducedMotion']) is bool,'Expected reduced-motion boolean.')
    if 'viewport' in d: bounded(d['viewport'])
    images={}
    assets=d.get('assets',{})
    need(type(assets) is dict and len(assets)<=16,'Expected at most 16 named, pinned PNG assets.')
    total=0
    for key,ref in assets.items():
        need(ID.fullmatch(key) and type(ref) is dict and ref.keys()=={'path','sha256'} and type(ref['path']) is str and
             type(ref['sha256']) is str and ASSET_SHA.fullmatch(ref['sha256']),'An asset must pin its local PNG and SHA-256.')
        raw=workspace.read(ref['path'],1024*1024)[0]
        total+=len(raw)
        need(total<=3*1024*1024 and sha256(raw).hexdigest()==ref['sha256'] and len(raw)>=33 and
             raw[:16]==b'\x89PNG\r\n\x1a\n\0\0\0\rIHDR' and
             1<=int.from_bytes(raw[16:20],'big')<=4096 and 1<=int.from_bytes(raw[20:24],'big')<=4096,
             'PNG pin, dimensions or aggregate asset size do not match.')
        images[key]='data:image/png;base64,'+base64.b64encode(raw).decode()
    ids={}
    def walk(rows,depth,parent=None):
        need(type(rows) is list and len(rows)<=128 and depth<=12,'Component subtree exceeds bounds.')
        for row in rows:
            need(type(row) is dict and row.keys()<=FIELDS and 'id' in row,'Invalid component fields.')
            key=row['id']; kind=row.get('type',row.get('kind'))
            need(type(key) is str and ID.fullmatch(key) and key not in ids and len(ids)<512,'Invalid, duplicate or excess component ID.')
            need(type(kind) is str and kind in TYPES,'Unknown component type.')
            ids[key]=kind
            need('children' not in row or kind in LAYOUT,'Leaf component cannot contain children.')
            need((parent=='tabs')==(kind=='tab'),'Tab panels must be direct children of tabs.')
            for field in ('label','text','title','tooltip','placeholder','alt'):
                if field in row: need(type(row[field]) is str,'Widget strings must be inert text.')
            for field in ('gap','padding','margin'):
                if field in row: need(type(row[field]) is int and 0<=row[field]<=160,'Invalid CSS spacing.')
            if 'direction' in row: need(row['direction'] in ('row','column'),'Invalid layout direction.')
            if 'anchor' in row: need(row['anchor'] in ('top-left','top-right','bottom-left','bottom-right','center'),'Invalid layout anchor.')
            if 'columns' in row:
                cols=row['columns']
                need((kind=='grid' and type(cols) is int and 1<=cols<=12) or
                     (kind=='table' and type(cols) is list and 1<=len(cols)<=24 and all(type(x) is str for x in cols)),
                     'Grid requires a bounded column count; table requires string headings.')
            if 'options' in row:
                opts=row['options']
                need(type(opts) is list and len(opts)<=256 and all(type(x) is str or
                     type(x) is dict and x.keys() in ({'id','label'},{'value','label'}) and
                     all(type(v) is str for v in x.values()) for x in opts),'Invalid option label or ID.')
            if 'rows' in row or 'items' in row:
                entries=row.get('rows',row.get('items'))
                scalar=lambda x:type(x) in (str,int,float,bool) or x is None
                need(type(entries) is list and all((type(x) is list and all(map(scalar,x))) if kind=='table' else
                     (scalar(x) or type(x) is dict and x.keys()=={'label'} and type(x['label']) is str or
                      type(x) is list and all(map(scalar,x))) for x in entries),'Invalid list or table row.')
            if kind in ('rich-text','richtext') and 'runs' in row:
                runs=row['runs']
                need(type(runs) is list and len(runs)<=128 and all(type(x) is dict and 'text' in x and
                     x.keys()<={'text','strong','emphasis'} and type(x['text']) is str and
                     all(type(v) is bool for k,v in x.items() if k!='text') for x in runs),'Invalid rich-text spans.')
            if kind=='diegetic' or {'world','point','matrix'}&row.keys():
                need(kind=='diegetic' and depth==0 and nums(row.get('point',row.get('world')),3) and
                     (nums(row.get('matrix'),16) or ('matrix' not in row and 'camera' in d)),
                     'Diegetic components need a root placement and finite world/camera values.')
            for k,v in row.items():
                if k not in {'children','atlas'}: bounded(v)
            if 'asset' in row: need(type(row['asset']) is str and row['asset'] in images,'Unknown local UI asset.')
            need(not ({'src','href'}&row.keys()),'Direct asset and navigation URLs are not accepted.')
            if kind=='atlas-text':
                atlas=row.get('atlas')
                need(type(atlas) is dict and atlas.keys()=={'glyphs','fallback','line_height'} and
                     type(atlas['glyphs']) is dict and 1<=len(atlas['glyphs'])<=64 and
                     type(atlas['fallback']) is str and atlas['fallback'] in atlas['glyphs'] and
                     type(atlas['line_height']) is int and 1<=atlas['line_height']<=48 and
                     type(row.get('text')) is str and 1<=len(row['text'])<=32 and
                     type(row.get('scale',1)) is int and 1<=row.get('scale',1)<=4 and
                     row.get('mode','bitmap') in ('bitmap','sdf') and 'asset' in row,'Invalid glyph atlas widget.')
                for char,glyph in atlas['glyphs'].items():
                    need(len(char)==1 and type(glyph) is dict and glyph.keys()=={'rect','advance','bearing'} and
                         type(glyph['rect']) is list and len(glyph['rect'])==4 and
                         all(type(x) is int and 0<=x<=4096 for x in glyph['rect']) and
                         all(1<=x<=48 for x in glyph['rect'][2:]) and type(glyph['advance']) is int and
                         glyph['rect'][2]<=glyph['advance']<=56 and type(glyph['bearing']) is list and
                         len(glyph['bearing'])==2 and all(type(x) is int and -2<=x<=2 for x in glyph['bearing']) and
                         glyph['rect'][3]+glyph['bearing'][1]<=atlas['line_height'],'Invalid glyph rectangle or metrics.')
            elif 'atlas' in row: need(False,'Gradients are not accepted as glyph atlases.')
            if 'children' in row: walk(row['children'],depth+1,kind)
    walk(d['components'],0)
    need(bool(ids),'UI requires at least one component.')
    for row in flatten(d['components']):
        if 'target' in row: need(type(row['target']) is str and ids.get(row['target']) in ('dialog','modal','window'),'Target must identify a declared dialog or window.')
    return d,images,ids

def flatten(rows):
    for row in rows:
        yield row
        yield from flatten(row.get('children',[]))

def inert(value):
    return encode(value).decode().strip().replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026').replace('\u2028','\\u2028').replace('\u2029','\\u2029')

def run(w,scene,action):
    d,images,ids=prepare(w,scene)
    if action=='inspect':
        return encode({'schema':'mossrail.game-ui-inspection/v1','nodes':ids,'assets':sorted(images),
                       'scene_sha256':sha256(encode(d)).hexdigest()})
    css,config,script=bundle(d,images)
    csp="'sha256-"+base64.b64encode(sha256(script.encode()).digest()).decode()+"'"
    return (f'''<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src {csp}; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">
<title>Mossrail Game UI</title><style>{css}</style></head><body class="mrui-standalone">{config}<script>{script}</script></body></html>''').encode()

def bundle(d,images):
    here=Path(__file__).resolve().parent
    scripts='\n'.join((here/('mossrail_game_ui'+suffix+'.js')).read_text(encoding='utf-8')
                     for suffix in ('_surface','_font','_widgets','_input',''))
    boot="""
const scene=JSON.parse(document.getElementById('mr-ui-config').textContent);
const images=JSON.parse(document.getElementById('mr-ui-assets').textContent);
const root=document.getElementById('mossrail-game-ui');
if(scene.title&&document.body.classList.contains('mrui-standalone')) document.title=scene.title;
const notify=(id,value)=>root.dispatchEvent(new CustomEvent('mossrail-action',{detail:{id,value},bubbles:true}));
window.mossrailGameUI=MossrailGameUI.mount(root,scene,{asset:id=>Object.hasOwn(images,id)?images[id]:null,action:notify,onDrop:(from,to)=>{notify(from,{drop:to});root.dispatchEvent(new CustomEvent('mossrail-drop',{detail:{from,to},bubbles:true}));}});
"""
    script=scripts+'\n'+boot
    need('</script' not in script.lower(),'Trusted UI runtime bundle cannot close its script tag.')
    css=(here/'mossrail_game_ui.css').read_text(encoding='utf-8')
    config=(f'<div id="mossrail-game-ui"></div><script type="application/json" id="mr-ui-config">{inert(d)}</script>'
            f'<script type="application/json" id="mr-ui-assets">{inert(images)}</script>')
    return css,config,script

def attach_portable(w,scene,markup):
    d,images,ids=prepare(w,scene)
    protected={'mossrail-game-ui','mr-ui-config','mr-ui-assets'}
    host_ids=set(re.findall(r'\bid="([A-Za-z0-9_.-]+)"',markup))
    need(not ((protected|set(ids))&host_ids) and not (protected&set(ids)),
         'A game UI component ID collides with the portable player.')
    need(markup.count('<!-- MR_GAME_UI -->')==1 and markup.count('</head>')==1,'Portable player integration point missing.')
    css,config,script=bundle(d,images)
    return (markup.replace('</head>',f'<style>{css}</style></head>',1)
            .replace('<!-- MR_GAME_UI -->',f'{config}<script>{script}</script>',1))
