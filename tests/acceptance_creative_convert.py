import argparse,json,subprocess,sys,tempfile
from pathlib import Path
from PIL import Image
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
tool=ROOT/'tools/mossrail_creative_convert.py'
with tempfile.TemporaryDirectory() as t:
    tmp=Path(t)
    cells=np.zeros((16,10,14),bool);cells[3:13,2:8,3:11]=True;cells[5:11,3:7,11:13]=True
    hidden=cells.copy();hidden[7,5,7]=False
    front=np.any(hidden,axis=1).T[::-1];right=np.any(hidden,axis=0).T[::-1]
    top=np.any(hidden,axis=2).T[::-1];back=front[:,::-1]
    for k,m in zip(('front','right','top','back'),(front,right,top,back)):Image.fromarray(np.uint8(m)*255).save(tmp/(k+'.png'))
    spec={'shape':[16,10,14],'voxel_size':.1,'silhouettes':{k:k+'.png' for k in ('front','right','top','back')}}
    def run(name,d,dir=False):
        src=tmp/(name+'-job.json');src.write_text(json.dumps(d));out=tmp/(name+('' if dir else '.json'))
        subprocess.run([sys.executable,str(tool),name,str(src),str(out)],check=True)
        return out,json.loads((out/'manifest.json' if dir else out).read_text())
    _,vh=run('hull',spec)
    assert set(vh['reprojection_iou'].values())=={1.0}
    assert vh['occupied_voxels']==cells.sum() and vh['occupied_voxels']>hidden.sum() and 'unknown' in vh['assumption']
    _,extruded=run('extrude',dict(spec,silhouettes={'front':'front.png'}))
    assert extruded['occupied_voxels']==front.sum()*10 and extruded['occupied_voxels']>vh['occupied_voxels']
    vert=[[-.5,-.3,-.6],[.5,-.3,-.6],[.5,.3,-.6],[-.5,.3,-.6],[-.5,-.3,.6],[.5,-.3,.6],[.5,.3,.6],[-.5,.3,.6]]
    indices=[[0,2,1],[0,3,2],[4,5,6],[4,6,7],[0,1,5],[0,5,4],[1,2,6],[1,6,5],[2,3,7],[2,7,6],[3,0,4],[3,4,7]]
    def frame(h,ms):
        return {'duration_ms':ms,'meshes':[{'vertices':[[x,y,z*h] for x,y,z in vert],'triangles':indices,'rgba':[.82,.46,.29,1]}]}
    args={'size':[64,64],'directions':8,'pixels_per_unit':24,'pivot':[0,0,0],'elevation_deg':0,
          'palette_size':5,'outline':1,'frames':[frame(1,90),frame(.7,140),frame(1,90)]}
    output,r=run('sprites',args,True)
    z=np.asarray(Image.open(output/'depth.png'));png=np.asarray(Image.open(output/'sprites.png'));nor=np.asarray(Image.open(output/'normals.png'))
    assert png.shape==(512,192,4) and np.array_equal(nor[:,:,3]>0,z>0)
    assert len(np.unique(png[png[:,:,3]>0,:3],axis=0))<=5 and r['outline_pixels']>0
    assert [(s['time_ms'],s['duration_ms']) for s in r['slots'][:3]]==[(0,90),(90,140),(230,90)]
    assert all(s['pivot']==[32,32] for s in r['slots'])
    assert np.array_equal(png[:,0:64],png[:,128:192]) and not np.array_equal(png[:,0:64],png[:,64:128])
    a0=z[:64,:64]>0;rows,columns=np.where(a0)
    assert (int(columns.max()-columns.min()+1),int(rows.max()-rows.min()+1))==(24,28)
    assert np.array_equal(a0,z[256:320,:64]>0)
    assert np.all(nor[:64,:64][a0]==[128,0,128,255])
    evidence={'section':143,'directions':8,'temporal_frames':3,'reference_front_size':[24,28],'palette_colors':len(r['palette']),
              'hull_voxels':vh['occupied_voxels'],'extruded_voxels':extruded['occupied_voxels'],
              'reprojection_iou':vh['reprojection_iou'],'hidden_hole_ambiguity':True,'loop_pose_equal':True}
a.evidence.write_text(json.dumps(evidence,indent=2)+'\n');print(evidence)
