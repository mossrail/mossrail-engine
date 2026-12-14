import argparse,json,sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_temporal import evaluate
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
f=[];meta=[]
for i in range(7):
    d=np.zeros((24,28,4),np.uint8);u=7+i
    d[5:15,u:u+8]=[220,228,229,255] if i in (2,5) else [56,92,121,255]
    f.append(d);meta.append({'pivot':[u,15],'ms':60,'landmarks':{'hip':[u+3+(8 if i==4 else 0),11]},'kind':'smear' if i==5 else 'normal'})
j={'size':[32,32],'anchor':[12,22],'regions':[{'id':'torso','box':[11,11,11,12],'intentional':[5]}]}
x,r=evaluate(f,meta,j)
assert [(v['frame'],v['kind']) for v in r['violations']]==[(4,'landmark-jump'),(2,'luma-flicker')],r['violations']
assert np.array_equal(x[0],x[1])
e={'section':177,'detected':r['violations'],'intentional_smear_ignored':5,'native_aligned_translation_control':True}
a.evidence.write_text(json.dumps(e,indent=2)+'\n');print(e)
