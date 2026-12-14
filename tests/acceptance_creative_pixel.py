"""Analytical native-grid tools and exact protection of unselected pixels."""
import argparse
import io
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import decode,encode,sha
from mossrail_creative_pixel import run
C='00000000';W='ffffffff';R='ff0000ff';G='00ff00ff';M='808080ff'
F=ROOT/'fixtures/studio-grade/mosspixel'
def op(name,**arg):return {'op':name,**arg}
def form(w,h,commands,pixels=None,selection=None):
    return dict(size=[w,h],pixels=pixels if pixels is not None else [C]*(w*h),selection=selection or ['1'*w]*h,commands=commands)
def palette(data):
    return [data[i:i+4].hex() for i in range(0,len(data),4)]
def expected(w,h,m):
    return [m.get((x,y),C) for y in range(h) for x in range(w)]
def chk(d,m):assert palette(run(d)[1])==expected(*d['size'],m)
def main():
    a=argparse.ArgumentParser();a.add_argument('--evidence',type=Path);a.add_argument('--write-fixture',action='store_true');a=a.parse_args()
    base=dict(color=R,mirror='none',wrap=False)
    chk(form(5,5,[op('line',a=[0,0],b=[4,2],**base)]),{p:R for p in ((0,0),(1,1),(2,1),(3,2),(4,2))})
    chk(form(5,5,[op('circle',center=[2,2],radius=2,**base)]),{p:R for p in (
        (0,1),(0,2),(0,3),(4,1),(4,2),(4,3),(1,0),(2,0),(3,0),(1,4),(2,4),(3,4))})
    chk(form(5,5,[op('polygon',points=[[1,1],[3,1],[3,3],[1,3]],filled=True,**base)]),{(x,y):R for x in range(1,4) for y in range(1,4)})
    chk(form(5,5,[op('pencil',points=[[1,1],[2,1],[2,2]],pixel_perfect=True,**base)]),{(1,1):R,(2,2):R})
    chk(form(5,4,[op('pencil',points=[[-1,1]],pixel_perfect=False,color=G,mirror='x',wrap=True)],
             selection=['11111','11110','11111','11111']),{(0,1):G})
    sep=expected(4,2,{(1,0):W,(1,1):W})
    chk(form(4,2,[op('fill',seed=[0,0],mode='contiguous',color=R)],sep),{(1,0):W,(1,1):W,(0,0):R,(0,1):R})
    chk(form(4,2,[op('fill',seed=[0,0],mode='global',color=R)],sep),{(x,y):W if x==1 else R for x in range(4) for y in range(2)})
    chk(form(3,3,[op('outline',color=R,diagonal=False)],expected(3,3,{(1,1):W})),
       {(1,1):W,(0,1):R,(2,1):R,(1,2):R,(1,0):R})
    chk(form(3,3,[op('aa',color=R,diagonal=False)],expected(3,3,{(1,1):W})),
       {(1,1):W,(0,1):'ff000040',(2,1):'ff000040',(1,2):'ff000040',(1,0):'ff000040'})
    for mode,indices in [('ordered',(0,1,0,1)),('diffusion',(1,0,1,0))]:
        colors=['000000ff',W]
        chk(form(4,1,[op('dither',mode=mode,palette=colors)],[M]*4),{(x,0):colors[v] for x,v in enumerate(indices)})
    protected_job=form(8,6,[op('pencil',points=[[-1,1],[0,2],[1,2],[1,3]],pixel_perfect=True,color=R,mirror='x',wrap=True),
        op('line',a=[0,5],b=[7,0],color=W,mirror='none',wrap=False),
        op('aa',color=G,diagonal=True),op('clusters')],selection=['11111110','11111110','11111110','11111110','11111110','11111110'])
    if a.write_fixture:(F/'exact-grid.json').write_bytes(encode(protected_job))
    assert (F/'exact-grid.json').read_bytes()==encode(protected_job)
    q=subprocess.run([sys.executable,'tools/mossrail_creative_pixel.py','--job',str(F/'exact-grid.json'),'--zip'],
                     cwd=ROOT,check=True,capture_output=True,timeout=12)
    z=ZipFile(io.BytesIO(q.stdout));assert z.testzip() is None
    r=decode(z.read('review.json')); pixels=palette(z.read('pixels.rgba'))
    assert r['protected_pixels']==6 and r['protected_before_sha256']==r['protected_after_sha256']
    assert all(pixels[i]==C for i in range(7,48,8)) and r['clusters']
    assert sum(k['pixels'] for k in r['clusters'])==sum(x!=C for x in pixels)
    if a.evidence:a.evidence.mkdir(parents=True,exist_ok=True);(a.evidence/'native-grid.zip').write_bytes(q.stdout)
    sys.stdout.buffer.write(encode({'verified':True,'fixture_operators':11,'protected_pixels':6,
                                   'all_analytical_pixels_matched':True,'rgba_sha256':r['rgba_sha256']}))
if __name__=='__main__':main()
