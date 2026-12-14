"""Review a native-size masked correction with independently protected pixels."""
import argparse
from collections import Counter
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
from PIL import Image, ImageChops, ImageDraw
from mossrail_document import Fault, Workspace, decode, encode, sha
from mossrail_studio_art_bible import keys, integer, words
from mossrail_studio_vfx_combat import source

ROOT=Path(__file__).resolve().parents[1]
CRITERIA={'sprite':{'max_colors':256,'max_changed_ppm':300000,'preserve_alpha':True},
          'environment':{'max_colors':65536,'max_changed_ppm':120000,'preserve_alpha':True},
          'fx':{'max_colors':65536,'max_changed_ppm':450000,'preserve_alpha':False}}
MODES=('sprite','environment','fx')

def need(condition,message):
    if not condition:raise Fault('MR_LOCAL_ART_REVIEW_INVALID',message)

def png(im):
    f=BytesIO();im.save(f,format='PNG');return f.getvalue()

def select(im, cells):
    a=im.tobytes();return b''.join(a[i*4:i*4+4] for i in cells)

def run(workspace,d):
    need(keys(d,('before','proposal','mask','protected','depth','roi','zoom','profile','comment','reviewer','history')),
         'Expected the complete review job.')
    need(d['profile'] in MODES and words(d['comment']) and words(d['reviewer']),
         'Choose a discipline, named reviewer, and concrete review comment.')
    a,b,m,p=[source(workspace,d[k]).convert('RGBA') for k in ('before','proposal','mask','protected')]
    w,h=a.size
    need(w*h<=1_048_576 and all(i.size==a.size for i in (b,m,p)),'Native frames or masks have different dimensions.')
    roi=d['roi'];z=d['zoom']
    need(type(roi) is list and len(roi)==4 and all(type(i) is int for i in roi)
         and 0<=roi[0]<roi[2]<=w and 0<=roi[1]<roi[3]<=h and integer(z,1,8)
         and (roi[2]-roi[0])*(roi[3]-roi[1])*z*z<=1_048_576,'Invalid native ROI or integer zoom.')
    def mask(im):
        q=im.tobytes()
        need(all(q[i:i+4] in (b'\x00\x00\x00\xff',b'\xff\xff\xff\xff') for i in range(0,len(q),4)),
             'Only opaque black/white masks are accepted.')
        return q[0::4]
    allowed,protect=mask(m),mask(p); ar,br=a.tobytes(),b.tobytes()
    x0,y0,x1,y1=roi
    active=[i for i,v in enumerate(allowed) if v and not protect[i] and x0<=i%w<x1 and y0<=i//w<y1]
    need(active,'Mask permits no unprotected pixel inside the ROI.')
    active_set=set(active); out=bytearray(ar)
    changed=[i for i in active if ar[i*4:i*4+4]!=br[i*4:i*4+4]]
    for i in changed:out[i*4:i*4+4]=br[i*4:i*4+4]
    c=Image.frombytes('RGBA',a.size,bytes(out))
    immutable=[i for i in range(w*h) if i not in active_set]
    imm_before,imm_after=sha(select(a,immutable)),sha(select(c,immutable))
    need(imm_before==imm_after,'Immutable pixel verification failed.')
    alpha_before,alpha_after=ar[3::4],out[3::4]
    silhouette=sum(bool(x)!=bool(y) for x,y in zip(alpha_before,alpha_after))
    colors=lambda r: Counter(tuple(r[i:i+3]) for i in range(0,len(r),4) if r[i+3])
    ca,cb=colors(ar),colors(out); rules=CRITERIA[d['profile']]
    ppm=len(changed)*1_000_000//(w*h)
    alpha_changes=sum(x!=y for x,y in zip(alpha_before,alpha_after))
    need(changed and ppm<=rules['max_changed_ppm'] and len(cb)<=rules['max_colors']
         and (not rules['preserve_alpha'] or alpha_changes==0),'Correction failed discipline limits (size, colors, or alpha).')
    depth=None
    if d['depth'] is not None:
        im=source(workspace,d['depth']).convert('RGBA')
        need(im.size==a.size,'Depth plate must use the exact same native coordinates.')
        depth=im.tobytes()
        need(all(depth[i]==depth[i+1]==depth[i+2] and depth[i+3]==255 for i in range(0,len(depth),4)),
             'Depth plate must be opaque grayscale.')
        depth=depth[0::4]
    def depth_metrics(seq):
        if depth is None:return None
        ds=Counter(depth[i] for i in seq)
        return {'planes':sorted(ds.items()),'encoding':'0 near, 255 far; supplied review plane, not inferred depth'}
    dims=((x1-x0)*z,(y1-y0)*z)
    enlarge=lambda im:im.crop(roi).resize(dims,Image.Resampling.NEAREST)
    pair=Image.new('RGBA',(dims[0]*2,dims[1]));pair.paste(enlarge(a),(0,0));pair.paste(enlarge(c),(dims[0],0))
    overlay=c.copy()
    draw=ImageDraw.Draw(overlay)
    for i in changed:draw.point((i%w,i//w),fill=(255,22,130,255))
    for i,v in enumerate(protect):
        if v:draw.point((i%w,i//w),fill=(29,236,223,255))
    hst=d['history'];need(type(hst) is list and len(hst)<=32,'History must contain at most 32 local entries.')
    parent=None;last=None
    for rec in hst:
        need(keys(rec,('revision','parent','before_rgba','after_rgba','reviewer','comment','profile')),
             'Unknown history entry schema.')
        body={k:v for k,v in rec.items() if k!='revision'}
        need(body['parent']==parent and rec['revision']==sha(encode(body))
             and (last is None or last==rec['before_rgba']),'History links are inconsistent.')
        parent,last=rec['revision'],rec['after_rgba']
    need(last is None or last==sha(ar),'Before image does not match the last reviewed revision.')
    entry={'parent':parent,'before_rgba':sha(ar),'after_rgba':sha(out),
           'reviewer':d['reviewer'],'comment':d['comment'],'profile':d['profile']}
    entry['revision']=sha(encode(entry))
    return {'schema':'mossrail.local-art-review/v1','roi':roi,'zoom':z,'native_dimensions':[w,h],
            'editable_pixels':len(active),'changed_pixels':len(changed),'protected_mask_pixels':sum(x==255 for x in protect),
            'immutable_pixels':len(immutable),'immutable_before_sha256':imm_before,'immutable_after_sha256':imm_after,
            'changed_ppm':ppm,'color':{'before':len(ca),'after':len(cb),'added':len(cb.keys()-ca.keys()),
                 'removed':len(ca.keys()-cb.keys()),'rgb_abs_channel_total':sum(abs(ar[i*4+k]-out[i*4+k]) for i in changed for k in range(3))},
            'silhouette_changed_pixels':silhouette,'alpha_changed_pixels':alpha_changes,
            'depth_changed':depth_metrics(changed),'depth_protected':depth_metrics(i for i,v in enumerate(protect) if v),
            'rules':rules,'history':[ *hst,entry],'pins':{k:d[k] for k in ('before','proposal','mask','protected','depth')},
            'overlay_legend':{'magenta':'pixel changed','cyan':'explicitly protected'}}, {
                'before.png':png(a),'after.png':png(c),'comparison.png':png(pair),'overlay.png':png(enlarge(overlay))}

def main():
    q=argparse.ArgumentParser(description=__doc__);q.add_argument('--job')
    q.add_argument('--zip',action='store_true');q.add_argument('--criteria',action='store_true');a=q.parse_args()
    if a.criteria:print(encode(CRITERIA).decode(),end='');return
    if a.job is None:q.error('--job is required unless using --criteria')
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as ws:
            r,files=run(ws,decode(ws.read(a.job,192*1024)[0]))
        if not a.zip:print(encode(r).decode(),end='');return
        f=BytesIO()
        with ZipFile(f,'w') as z:
            for name,blob in sorted({**files,'review.json':encode(r)}.items()):z.writestr(name,blob)
        import sys
        sys.stdout.buffer.write(f.getvalue())
    except (Fault,OSError,ValueError,TypeError) as e:
        q.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())
if __name__=='__main__':main()
