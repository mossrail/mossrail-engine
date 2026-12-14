"""Mossrail native ASE interchange profile: flat RGBA layers and linked cels."""
import argparse,io,json,struct as S,zlib
from pathlib import Path
from PIL import Image
from mossrail_creative_document import Store,enc_png,png
from mossrail_creative_rig3d import check
from mossrail_creative_hybrid import integer
U=S.unpack_from; P=S.pack

def read(b,put):
    check(128<=len(b)<=32*1024*1024,'invalid ASE size')
    length,magic,n,W,H,depth,flags=U('<IHHHHHI',b)
    check(length==len(b) and magic==0xA5E0 and depth==32 and flags&~3==0,'unsupported ASE flags, depth or signature')
    integer(n,1,256);integer(W,1,512);integer(H,1,512);check(W*H*n<=16_000_000,'ASE frame budget')
    current=128;layers=[];frames=[];decoded=0
    for i in range(n):
        check(current+16<=len(b),'truncated frame')
        size,magic,short,ms,long=U('<IHHH2xI',b,current);end=current+size;current+=16
        check(magic==0xF1FA and current<=end<=len(b) and ms>0,'bad ASE frame header')
        count=long if short==65535 else short;integer(count,0,2064)
        cels={}
        for j in range(count):
            check(current+6<=end,'truncated ASE chunk');extent,kind=U('<IH',b,current)
            check(6<=extent<=end-current,'invalid ASE chunk extent');part=b[current+6:current+extent];current+=extent
            if kind==0x2004:
                check(i==0 and len(part)>=16 and len(layers)<128,'unsupported ASE layer order')
                opts,typ,child,width,height,blend,opacity,L=U('<6HB3xH',part)
                check(typ==child==blend==0 and L+18==len(part),'unsupported ASE group/tilemap/blend')
                layers.append({'name':part[18:].decode('utf-8'),'visible':bool(opts&1),'opacity':opacity if flags&1 else 255})
            elif kind==0x2005:
                check(len(part)>=18,'truncated ASE cel');k,x,y,opacity,typ,z=U('<HhhBHh',part)
                check(k<len(layers) and z==0 and k not in cels,'unsupported cel order/layer')
                cell={'at':[x,y],'opacity':opacity}
                if typ==1:
                    link=U('<H',part,16)[0];check(len(part)==18 and link<i and str(k) in frames[link]['cels'],'invalid linked cel')
                    cell['link']=link
                else:
                    check(typ in (0,2) and len(part)>=20,'unsupported ASE cel type')
                    w,h=U('<HH',part,16);integer(w,1,512);integer(h,1,512);sz=w*h*4
                    decoded+=sz;check(decoded<=64*1024*1024,'ASE decoded budget')
                    if typ==2:
                        z=zlib.decompressobj();raw=z.decompress(part[20:],sz+1)
                        check(z.eof and not z.unused_data and not z.unconsumed_tail,'bad cel compression')
                    else:raw=part[20:]
                    check(len(raw)==sz,'cel byte count mismatch')
                    blob=enc_png(Image.frombytes('RGBA',(w,h),raw));cell['png']=put(blob)
                cels[str(k)]=cell
            elif kind==0x2007:
                check(len(part)>=16 and U('<HH',part)==(1,0),'only default sRGB profile is supported')
            elif kind not in (0x0004,0x0011,0x2019):
                raise ValueError('unmapped ASE chunk '+hex(kind))
        check(current==end,'unexpected trailing chunk bytes')
        frames.append({'ms':ms,'cels':cels})
    check(current==len(b) and layers,'ASE trailing bytes or empty layers')
    return {'size':[W,H],'layers':layers,'frames':frames}

def write(d,get):
    W,H=d['size'];integer(W,1,512);integer(H,1,512)
    layers=d['layers'];frames=d['frames'];integer(len(layers),1,128);integer(len(frames),1,256)
    def chunk(k,b):return P('<IH',len(b)+6,k)+b
    chunks=[]
    for L in layers:
        name=L['name'].encode();integer(len(name),1,1024);op=integer(L['opacity'],0,255)
        chunks.append(chunk(0x2004,P('<6HB3xH',1 if L['visible'] else 0,0,0,0,0,0,op,len(name))+name))
    ret=[];pixels=0
    for i,frame in enumerate(frames):
        cs=list(chunks) if i==0 else []
        for k,r in sorted(frame['cels'].items(),key=lambda x:int(x[0])):
            index=integer(int(k),0,len(layers)-1);x,y=r['at'];integer(x,-32768,32767);integer(y,-32768,32767)
            o=integer(r['opacity'],0,255)
            if 'link' in r:
                f=integer(r['link'],0,i-1);check(k in frames[f]['cels'],'linked cel is missing')
                b=P('<HhhBHh5xH',index,x,y,o,1,0,f)
            else:
                im=png(get(r['png']));integer(im.width,1,512);integer(im.height,1,512)
                pixels+=im.width*im.height;check(pixels<=16_000_000,'export decoded budget')
                b=P('<HhhBHh5xHH',index,x,y,o,2,0,*im.size)+zlib.compress(im.tobytes(),7)
            cs.append(chunk(0x2005,b))
        q=b''.join(cs);ms=integer(frame['ms'],1,60000)
        ret.append(P('<IHHH2xI',len(q)+16,0xF1FA,len(cs),ms,0)+q)
    body=b''.join(ret);check(len(body)<32*1024*1024-128,'ASE output limit')
    header=P('<IHHHHHIH8xB3xHBBhhHH',len(body)+128,0xA5E0,len(ret),W,H,32,1,frames[0]['ms'],0,0,1,1,0,0,16,16)
    return header.ljust(128,b'\0')+body
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('store',type=Path);p.add_argument('verb',choices=['import','export'])
    p.add_argument('input',type=Path);p.add_argument('output',type=Path);q=p.parse_args()
    try:
        s=Store(q.store);check(q.input.stat().st_size<=32*1024*1024,'input size limit')
        b=json.dumps(read(q.input.read_bytes(),s.put),indent=2).encode() if q.verb=='import' else write(json.loads(q.input.read_text()),s.blob)
        with q.output.open('xb') as f:f.write(b)
    except (ValueError,KeyError,TypeError,OSError,S.error,zlib.error) as e:p.exit(2,'MossASE: '+str(e)+'\n')
