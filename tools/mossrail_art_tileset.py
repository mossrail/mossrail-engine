"""Art 182: verify declared tile combinations, pixel seams and physical edges."""
import argparse,io,itertools,json,random
from pathlib import Path
import numpy as np
from PIL import Image
from mossrail_art_grid import need,rawzip
from mossrail_art_identity import image
from mossrail_art_palette_registry import name

SIDES=('n','e','s','w')
def edge(a,k):
    return (a[0],a[:,-1],a[-1],a[:,0])[SIDES.index(k)]
def run(job,out):
    d=json.loads(job.read_text());w,h=d['size']
    need(all(type(v) is int and 2<=v<=128 for v in (w,h)),'size restriction')
    rules=d['connectors'];need(1<=len(rules)<=64,'connector quota')
    for k,v in rules.items():
        name(k);need(type(v['max_delta']) is int and 0<=v['max_delta']<=255,'max channel delta')
    tiles={};issues=[]
    def issue(s,**kw):issues.append(dict(kind=s,**kw))
    for q in d['tiles']:
        k=name(q['id']);need(k not in tiles and len(tiles)<128,'duplicate or too many tiles')
        connectors=q['edges'];need(set(connectors)==set(SIDES) and set(connectors.values())<=set(rules),'bad edges')
        im=image(job.resolve().parent,q);need(im.shape==(h,w,4),'tile size mismatch')
        masks={}
        for field in ('collision','occlusion'):
            b=q[field];need(len(b)==h and all(len(row)==w and set(row)<={'0','1'} for row in b),'invalid '+field+' mask')
            masks[field]=np.array([list(row) for row in b])=='1'
        pixels=im.astype(np.int16);alpha=pixels[:,:,3:4]
        tiles[k]=(q,np.concatenate([(pixels[:,:,:3]*alpha.astype(np.int32)+127)//255,alpha],axis=2),masks,im)
    need(bool(tiles),'no tiles')
    combos={}
    for k,(q,*_) in tiles.items():combos.setdefault(tuple(q['edges'][s] for s in SIDES),[]).append(k)
    required=d['required_combinations'];need(1<=len(required)<=512,'combination quota')
    for combo in required:
        need(len(combo)==4 and set(combo)<=set(rules),'unknown required connector')
        if tuple(combo) not in combos:issue('missing-tile',connectors=combo)
    pairs={};tested=0
    for side,reverse in [('e','w'),('s','n')]:
        for a,b in itertools.product(tiles,repeat=2):
            A,P,M,_=tiles[a];B,Q,N,_=tiles[b];k=A['edges'][side];z=B['edges'][reverse]
            if k!=z:continue
            if a in B.get('forbid_'+reverse,[]) or b in A.get('forbid_'+side,[]):continue
            tested+=1;diff=np.max(np.abs(edge(P,side)-edge(Q,reverse)),axis=1)
            cols=np.flatnonzero(diff>rules[k]['max_delta']).tolist();bad=bool(cols)
            if cols:issue('pixel-seam',first=a,second=b,side=side,offsets=cols)
            for field in ('collision','occlusion'):
                if rules[k].get(field+'_continuous',False):
                    cols=np.flatnonzero(edge(M[field],side)!=edge(N[field],reverse)).tolist()
                    if cols:issue(field+'-seam',first=a,second=b,side=side,offsets=cols);bad=True
            pairs[(a,b,side)]=not bad
    maps=[]
    def layout(source,grid):
        need(1<=len(grid)<=8 and 1<=len(grid[0])<=8 and all(len(row)==len(grid[0]) for row in grid),'grid limits')
        for y,row in enumerate(grid):
            for x,k in enumerate(row):
                if k not in tiles:issue('unknown-layout-tile',layout=source,at=[x,y],tile=k);continue
                for xx,yy,s in [(x+1,y,'e'),(x,y+1,'s')]:
                    if yy<len(grid) and xx<len(row) and (k,grid[yy][xx],s) not in pairs:
                        issue('incompatible-neighbors',layout=source,at=[x,y],side=s,tiles=[k,grid[yy][xx]])
        maps.append({'id':source,'grid':grid})
    for q in d.get('layouts',[]):layout(name(q['id']),q['grid'])
    seeds=d['seeds'];need(1<=len(seeds)<=32 and all(type(s) is int and -2**53<s<2**53 for s in seeds),'invalid seeds')
    sw,sh=d.get('seed_grid',[3,3]);need(all(type(v) is int and 1<=v<=8 for v in (sw,sh)),'seed grid size')
    # Deterministic seeded backtracking with explicit work limit, not greedy.
    for s in seeds:
        rng=random.Random(s);board=[];tries=0
        def search():
            nonlocal tries
            if len(board)==sw*sh:return True
            x=len(board)%sw;y=len(board)//sw
            ids=sorted(tiles);rng.shuffle(ids)
            for k in ids:
                tries+=1
                if tries>4096:return False
                if (x and not pairs.get((board[-1],k,'e'))) or (y and not pairs.get((board[-sw],k,'s'))):continue
                board.append(k)
                if search():return True
                board.pop()
            return False
        if search():layout('seed:'+str(s),[board[i:i+sw] for i in range(0,len(board),sw)])
        else:issue('seed-budget-exhausted' if tries>4096 else 'seed-no-layout',seed=s,attempts=tries)
    r=dict(operation='art.182',asset=name(d['asset']),tile_revisions={k:v[0]['sha256'] for k,v in tiles.items()},checked_legal_pairs=tested,layouts=maps,issues=issues)
    previews={}
    for i,g in enumerate(maps[:12]):
        grid=g['grid'];canvas=Image.new('RGBA',(w*len(grid[0]),h*len(grid)))
        for y,row in enumerate(grid):
            for x,k in enumerate(row):
                if k in tiles:canvas.paste(Image.fromarray(tiles[k][-1]),(x*w,y*h))
        buf=io.BytesIO();canvas.save(buf,format='PNG');previews[f'previews/{i}.png']=buf.getvalue()
    rawzip(out,{'report.json':json.dumps(r,indent=2).encode(),**previews});return r
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:r=run(a.job,a.out);print(json.dumps({'issues':len(r['issues']),'pairs':r['checked_legal_pairs']}))
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Tileset: '+str(e)+'\n')
