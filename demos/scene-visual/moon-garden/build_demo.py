"""Assemble the original Moon Garden demo into the offline Mossrail editor."""
import argparse
import base64
import io
import json
from pathlib import Path
from PIL import Image, ImageDraw

HOME = Path(__file__).resolve().parent
ROOT = HOME.parents[2]
PALETTE = {
    'o': '#181325', 'h': '#291e3a', 'H': '#422740', 'r': '#9a2e58',
    'R': '#d96272', 'a': '#ffd3a3', 's': '#b76b68', 'w': '#fff0d5',
    'b': '#2c4263', 'B': '#4c6590', 'p': '#705496', 'g': '#607849',
}
PLAYER = (
    '..........oooo......',
    '........oohHHhoo....',
    '.......ohhHHHhho....',
    '.......ohHRRRhho....',
    '......ohHRHHHhho....',
    '......ohHHhhaaao....',
    '......ohHhaaowao....',
    '.....rrhhhaaaaso....',
    '....rRRRhhhaasoo....',
    '..orRRrroaaaao......',
    '.orrrrooobooo.......',
    'orrroo..ohbbo.......',
    'ooro....oBBbbo......',
    '..o.....oBbboao.....',
    '.......ooBBboao.....',
    '.......oBBBboaao....',
    '.......obbbbooo.....',
    '.......obbobbo......',
    '.......obo.obbo.....',
    '......oho...oho.....',
    '......oHo...oHo.....',
    '......ooo...ooo.....',
)
def png_data(img):
    f=io.BytesIO()
    img.save(f,format='PNG',optimize=True)
    return 'data:image/png;base64,'+base64.b64encode(f.getvalue()).decode('ascii')

def player():
    poses=[]
    for f in range(5):
        pic=Image.new('RGBA',(20,22))
        for y,row in enumerate(PLAYER):
            assert len(row)==20
            for x,c in enumerate(row):
                if c=='.': continue
                if y<17 and f in (1,2,3): yy=y-1
                else: yy=y
                if c in ('r','R') and x<8 and f in (1,3): yy+=1
                if c in ('r','R') and x<5 and f==2: yy-=1
                if yy>=0: pic.putpixel((x,yy),(*bytes.fromhex(PALETTE[c][1:]),255))
        poses.append(pic.resize((40,44),Image.Resampling.NEAREST))
    sheet=Image.new('RGBA',(40*len(poses),44))
    for i,pic in enumerate(poses): sheet.paste(pic,(40*i,0))
    return sheet

def crystal():
    sheet=Image.new('RGBA',(20*3,24))
    for i in range(3):
        im=Image.new('RGBA',(10,12)); d=ImageDraw.Draw(im)
        shift=(0,1,0)[i]
        d.polygon([(4,shift),(8,4+shift),(8,7+shift),(5,10+shift),(1,7+shift),(1,4+shift)],fill='#433480')
        d.polygon([(4,1+shift),(7,4+shift),(7,7+shift),(5,9+shift),(2,7+shift),(2,4+shift)],fill='#9a72ff')
        d.polygon([(4,2+shift),(4,8+shift),(2,6+shift),(2,4+shift)],fill='#e2c6ff')
        d.point((5,3+shift),fill='#fff0ff')
        sheet.paste(im.resize((20,24),Image.Resampling.NEAREST),(i*20,0))
    return sheet

def sign():
    im=Image.new('RGBA',(16,18)); d=ImageDraw.Draw(im)
    d.rectangle((6,3,9,17),fill='#241930')
    d.rectangle((7,4,8,16),fill='#7b4b47')
    d.polygon([(0,4),(11,3),(15,6),(11,9),(0,8)],fill='#21182e')
    d.polygon([(1,5),(11,4),(14,6),(11,8),(1,7)],fill='#ad7359')
    d.line([(2,6),(9,6)],fill='#654047')
    return im.resize((24,27),Image.Resampling.NEAREST)

def make_scene():
    def local(x,y): return {'position':[x,y],'rotation_degrees':0,'scale':[1,1]}
    def node(id,parent,x=0,y=0): return {'id':id,'parent':parent,'local':local(x,y)}
    def sprite(pic,w,h,frames,fps,p): return {'data':png_data(pic),'frame_width':w,'frame_height':h,'frames':frames,'fps':fps,'pivot':p}
    cover=Image.open(HOME/'limiar.png').convert('RGBA')
    return {
        'version':1,
        'nodes':[
            node('Jardim Lunar',None),node('Câmera','Jardim Lunar',288,129.5),node('Ambiente','Jardim Lunar'),
            node('Céu e penhascos','Ambiente'),node('Ponte de corda','Ambiente',333,209),
            node('Placa da trilha','Ambiente',132,195),node('Jogador','Jardim Lunar',212,196),
            node('Cristal','Jardim Lunar',471,143),
        ],
        'visual':{
            'camera':{'x':288,'y':129.5,'width':576,'height':259},
            'sprites':{
                'Céu e penhascos':sprite(cover,576,259,1,1,[0,0]),
                'Placa da trilha':sprite(sign(),24,27,1,1,[12,26]),
                'Jogador':sprite(player(),40,44,5,7,[20,43]),
                'Cristal':sprite(crystal(),20,24,3,6,[10,12]),
            },
            'motion':{'duration':2,'tracks':{
                'Jogador':[{'t':0,'local':local(212,196)},{'t':1,'local':local(228,196)},{'t':2,'local':local(212,196)}],
                'Cristal':[{'t':0,'local':local(471,143)},{'t':1,'local':local(471,137)},{'t':2,'local':local(471,143)}],
            }},
        },
    }

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--editor',type=Path,default=ROOT/'tools/scene-editor.html')
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--scene-json',type=Path)
    a=p.parse_args()
    doc=make_scene()
    spec=json.dumps(doc,ensure_ascii=True,separators=(',',':')).replace('<','\\u003c')
    src=a.editor.read_text()
    start=src.index('const sample=()=>')
    end=src.index('\n',start)
    if not src[start:end].endswith(';'): raise ValueError('Formato da função sample mudou.')
    src=src[:start]+'const sample=()=>('+spec+');'+src[end:]
    src=src.replace('<div class="viewport">','<div class="viewport" data-camera-fill>',1)
    src=src.replace("sel='Viga'","sel='Jogador'").replace('oficina-scene-editor-v1','mossrail-moon-garden-v1')
    a.out.write_text(src)
    if a.scene_json: a.scene_json.write_text(json.dumps(doc,ensure_ascii=False,separators=(',',':'))+'\n')

if __name__=='__main__':
    main()
