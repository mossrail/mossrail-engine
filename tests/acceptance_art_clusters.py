import argparse,hashlib,json,subprocess,sys,tempfile,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_clusters import cluster
p=argparse.ArgumentParser();p.add_argument('--evidence',required=True,type=Path);a=p.parse_args()
im=np.zeros((12,12,4),np.uint8);red=[225,56,76,255];green=[57,229,82,255];gold=[250,201,64,255]
im[1:6,1:6]=red;im[2:5,2:5]=0
im[7,7]=green;im[8,8]=green;im[7,8]=gold
d,l=cluster(im)
ring=next(c for c in d['clusters'] if c['rgba']==red)
assert (ring['area'],ring['perimeter'],ring['holes'])==(16,32,1)
assert len(ring['boundary_edges'])==32
assert len(d['clusters'])==4 and l[7,7]!=l[8,8]
e,k=cluster(im,8);assert len(e['clusters'])==3 and k[7,7]==k[8,8]
pairs={(p['a'],p['b']):p for p in e['adjacency']};A=tuple(sorted([int(k[7,7]),int(k[7,8])]))
assert pairs[A]['shared_edges']==2
roi,v=cluster(im,4,[7,7,2,2]);assert roi['region']==[7,7,2,2] and all(r['bbox'][0]>=7 for r in roi['clusters'])
with tempfile.TemporaryDirectory() as t:
    t=Path(t);s=t/'src.png';Image.fromarray(im).save(s);b=s.read_bytes()
    j=t/'job.json';j.write_text(json.dumps({'asset':'courier','expect':hashlib.sha256(b).hexdigest(),'connectivity':8}))
    z=t/'out.zip'
    subprocess.run([sys.executable,str(ROOT/'tools/mossrail_art_clusters.py'),str(s),str(j),str(z)],check=True,capture_output=True)
    with zipfile.ZipFile(z) as q:assert len(json.loads(q.read('report.json'))['clusters'])==3
    assert s.read_bytes()==b
r={'section':157,'ring_area_px':16,'ring_perimeter_segments':32,'ring_holes':1,'clusters_connect4':4,'clusters_connect8':3,'shared_edges':2}
a.evidence.write_text(json.dumps(r,indent=2)+'\n');print(r)
