import argparse,json,sys,tempfile,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_grid import sha
from mossrail_art_tileset import run
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
with tempfile.TemporaryDirectory() as z:
    root=Path(z)
    def tile(k,color,tag,defect=False):
        pix=np.zeros((8,8,4),np.uint8);pix[:]=color
        if defect:pix[3,0,0]=255
        f=root/(k+'.png');Image.fromarray(pix).save(f)
        return dict(id=k,path=f.name,sha256=sha(f.read_bytes()),edges=dict.fromkeys('nesw',tag),
          collision=['10000000' if i==3 and defect else '00000000' for i in range(8)],occlusion=['00000000']*8)
    t=[tile('land',[37,70,65,255],'grass'),tile('pool',[20,60,125,255],'water')]
    d=dict(asset='tile-fixture',size=[8,8],tiles=t,seeds=[11,25,89],required_combinations=[['grass']*4,['water']*4],
        connectors={k:dict(max_delta=0,collision_continuous=True,occlusion_continuous=True) for k in ['grass','water']},layouts=[dict(id='control',grid=[['land','land'],['land','land']])])
    f=root/'job.json';f.write_text(json.dumps(d));g=run(f,root/'good.zip')
    assert g['checked_legal_pairs']==4 and not g['issues'] and len(g['layouts'])==4
    with zipfile.ZipFile(root/'good.zip') as o:assert o.read('previews/0.png').startswith(b'\x89PNG')
    d['layouts'].append(dict(id='bad',grid=[['pool','land']]))
    d['tiles'].append(tile('badgrass',[37,70,65,255],'grass',True))
    d['required_combinations'].append(['grass','water','water','grass'])
    f.write_text(json.dumps(d));b=run(f,root/'bad.zip')
    kinds={i['kind'] for i in b['issues']}
    assert {'pixel-seam','collision-seam','missing-tile','incompatible-neighbors'}<=kinds,b
    assert any(i.get('offsets')==[3] for i in b['issues'] if i['kind']=='pixel-seam')
    assert g['layouts'][1:]==b['layouts'][-3:] or all(len(x['grid'])==3 for x in b['layouts'][-3:])
a.evidence.write_text(json.dumps({'section':182,'valid_pairs':g['checked_legal_pairs'],'seeds':d['seeds'],'detected':sorted(kinds),'bad_cases':len(b['issues'])},indent=2)+'\n')
