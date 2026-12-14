"""Texture prep and cross-light reference renders for headless material agents."""
import argparse
import io
import math
import sys
import zipfile
from pathlib import Path

from PIL import Image

from mossrail_art_direction_compare import _decode,_read
from mossrail_document import Workspace, Fault, decode, encode, sha
from mossrail_studio_art_bible import integer, keys, require, slug
from mossrail_studio_material_shade import render, srgb_to_linear
from mossrail_studio_surface_atlas import import_regions,apply_decal,build_atlas,periodic_tile
from mossrail_studio_material_codec import encode_texture

ROOT=Path(__file__).resolve().parents[1]


def u8(x):
    return max(0,min(255,round(x*255)))


def normalize(v):
    z=math.sqrt(sum(x*x for x in v))
    return tuple(x/z for x in v)


def source(w,r):
    require(keys(r,('path','sha256')), 'Expected a pinned RGBA PNG.')
    data=_read(w,r['path'])
    require(sha(data)==r['sha256'],'Texture source changed.')
    im=_decode(data,Image)
    icc=im.info.get('icc_profile')
    if icc:
        from PIL import ImageCms
        alpha=im.getchannel('A')
        converted=ImageCms.profileToProfile(im.convert('RGB'),ImageCms.ImageCmsProfile(io.BytesIO(icc)),
                                            ImageCms.createProfile('sRGB'),outputMode='RGB')
        converted.putalpha(alpha)
        return converted,{'source_profile':'ICC converted to working sRGB','icc_sha256':sha(icc)}
    require(not any(k in im.info for k in ('gamma','chromaticity','cicp')) or im.info.get('srgb') is not None,
            'A non-sRGB tagged color input needs a matching explicit ICC profile.')
    return im,{'source_profile':'tagged sRGB' if im.info.get('srgb') is not None else 'author interpreted untagged ImageGen PNG as sRGB'}


def join_rim(im,band,normal=False):
    """Symmetric periodic rim blend; keep all pixels outside the declared band intact."""
    w,h=im.size;out=im.copy();before=im.tobytes()
    require(integer(band,1,min(w,h)//4),'Invalid seam band.')
    for horizontal in (True,False):
        major,minor=(w,h) if horizontal else (h,w)
        coord=lambda d,j:(d,j) if horizontal else (j,d)
        for d in range(band):
            strength=(band-d)/(2*band)
            for j in range(minor):
                a,b=coord(d,j),coord(major-1-d,j)
                va,vb=out.getpixel(a),out.getpixel(b)
                pair=(va,vb) if type(va) is tuple else ((va,),(vb,))
                def mix(x,y):
                    v=[(1-strength)*c+strength*z for c,z in zip(x,y)]
                    if normal:
                        v=[(q+1)*127.5 for q in normalize([c/127.5-1 for c in v])]
                    return tuple(round(x) for x in v) if type(va) is tuple else round(v[0])
                out.putpixel(a,mix(*pair))
                out.putpixel(b,mix(*reversed(pair)))
    changed=sum(a!=b for a,b in zip(before,out.tobytes(),strict=True))
    require(im.crop((band,band,w-band,h-band)).tobytes()==out.crop((band,band,w-band,h-band)).tobytes(),
            'Rim blend modified the protected interior.')
    return out,changed


def validate_maps(maps):
    require(set(maps)=={'albedo','normal','roughness','metallic','ao'},'Expected all five surface maps.')
    al=maps['albedo'];size=al.size
    require(all(v.size==size for v in maps.values()) and all(maps[k].mode==m for k,m in
            {'albedo':'RGB','normal':'RGB','roughness':'L','metallic':'L','ao':'L'}.items()),
            'Missing, mis-sized or wrong transfer/channel format.')
    reader=(iter(maps['normal'].tobytes()),)*3
    bad=0
    for rgb in zip(*reader):
        x,y,z=[q/127.5-1 for q in rgb]
        bad+=z < -0.01 or abs(math.sqrt(x*x+y*y+z*z)-1)>0.035
    require(bad==0,'Normal map contains invalid tangents.',bad_texels=bad)
    require(maps['roughness'].getextrema()[0]>=11,'Roughness falls below the bounded 0.045 BRDF profile.')
    return {'size':list(size),'normal_invalid':bad,'transfer':{'albedo':'IEC-sRGB','normal':'linear-data',
            'roughness':'linear-data','metallic':'linear-data','ao':'linear-data'}}


def bake(albedo, material, band):
    """Luma-based artist-authored data derivation, not a scan of physical properties."""
    w,h=albedo.size
    planes={n:Image.new('L',(w,h)) for n in ('height','roughness','metallic','ao','wear-mask')}
    normal=Image.new('RGB',(w,h))
    slope=material['normal_gain']
    flat=[]
    samples=iter(albedo.tobytes())
    for r,g,b in zip(samples,samples,samples):
        flat.append(sum(a*srgb_to_linear(x/255) for a,x in zip((.2126,.7152,.0722),(r,g,b))))
    def at(x,y):
        return flat[(y%h)*w+x%w]
    for y in range(h):
        for x in range(w):
            m=at(x,y)
            g=(at(x+1,y)-at(x-1,y),at(x,y+1)-at(x,y-1))
            n=normalize((-g[0]*slope,g[1]*slope,1))
            normal.putpixel((x,y),tuple(u8((v+1)*.5) for v in n))
            neighbors=sum(at(x+xx,y+yy) for xx,yy in ((-1,0),(1,0),(0,-1),(0,1)))*.25
            wear=max(0.,min(1.,(m-material['wear_threshold'])*3.0))
            rough,metal=material['roughness'],material['metallic']
            values={'roughness':max(.045,min(1.,rough+wear*material['wear_roughness'])),
                    'metallic':metal*(1-wear*.3),'ao':max(.22,1-max(0.,neighbors-m)*1.8),
                    'height':m,'wear-mask':wear}
            for k,v in values.items():
                planes[k].putpixel((x,y),u8(v))
    maps={'albedo':albedo,'normal':normal,**{k:planes[k] for k in ('roughness','metallic','ao')}}
    changes={}
    for k,image in maps.items():
        if k=='albedo':
            continue
        maps[k],changes[k]=join_rim(image,band,k=='normal')
    stats=validate_maps(maps)
    stats.update(rim_changed_channels=changes,
                 approximation='authored roughness/metallic with luma-derived wear, height/normal and AO proxy')
    return maps,{'height':planes['height'],'wear-mask':planes['wear-mask']},stats


def png(im):
    out=io.BytesIO();im.save(out,format='PNG');return out.getvalue()


def run(w,d):
    require(keys(d,('sheet','rects','materials','resolution','band','light_profiles','stage_m','decal_xy'))
            and integer(d['resolution'],24,192) and integer(d['band'],1,12)
            and integer(d['stage_m'],1,16) and type(d['materials']) is dict and set(d['materials'])=={'slate','brass'},
            'Invalid material job.')
    sheet,color=source(w,d['sheet'])
    regions,source_report=import_regions(sheet,d['rects'])
    source_report['color']=color
    require(set(regions)=={'slate','brass','decal'},'Missing authored material or decal regions.')
    side=d['resolution'];band=d['band']
    rendered={};material_reports={}
    require(type(d['light_profiles']) is dict and 2<=len(d['light_profiles'])<=6
            and all(slug(k) for k in d['light_profiles']),'Expected named light profiles.')
    albedos={}
    for kind,recipe in d['materials'].items():
        names=('roughness','metallic','normal_gain','wear_threshold','wear_roughness','meters_per_tile')
        require(keys(recipe,names) and all(type(recipe[k]) in (int,float) and math.isfinite(recipe[k]) for k in names)
                and .045<=recipe['roughness']<=1 and 0<=recipe['metallic']<=1
                and 0<=recipe['normal_gain']<=4 and 0<=recipe['wear_threshold']<=1
                and -.3<=recipe['wear_roughness']<=.4 and .25<=recipe['meters_per_tile']<=16,
                'Invalid authored material parameters.')
        native=regions[kind].convert('RGB').resize((side,side),Image.Resampling.NEAREST)
        tiled, count=join_rim(native,band)
        albedos[kind]=tiled
        _,before=periodic_tile(native.convert('RGBA'))
        tile,after=periodic_tile(tiled.convert('RGBA'))
        maps,baked,stats=bake(tiled,recipe,band)
        rendered[kind+'-tiles.png']=png(tile)
        for k,im in {**maps,**baked}.items():
            rendered[f'{kind}/{k}.png']=png(im)
        compress={}
        for target in ('desktop','web','android'):
            for channel in maps:
                packed,receipt=encode_texture(png(maps[channel]),target,channel)
                compress[f'{target}-{channel}']=receipt
                ext=receipt['extension']
                rendered[f'{kind}/{target}-{channel}{ext}']=packed
        outputs={}
        for light,p in d['light_profiles'].items():
            require(type(p) is dict and 'mode' in p,'Invalid light profile.')
            arg={**p,'repeat':[d['stage_m']/recipe['meters_per_tile']]*2}
            im=render(maps['albedo'],maps['normal'],maps['roughness'],maps['metallic'],maps['ao'],arg)
            raw=png(im)
            rendered[f'{kind}/sphere-{light}.png']=raw
            outputs[light]=sha(raw)
        material_reports[kind]={'bake':stats,'pre_seam':before,'post_seam':after,'rim_channel_changes':count,
                                'encodes':compress,'shading_sha256':outputs,'meters_per_tile':recipe['meters_per_tile'],
                                'pixel_density_per_m':side/recipe['meters_per_tile']}
    decal=regions['decal'].copy()
    decal.thumbnail((side//2,side//3),Image.Resampling.NEAREST)
    decal_out,decal_mask,decal_receipt=apply_decal(albedos['slate'].convert('RGBA'),decal,d['decal_xy'])
    atlas,trim=build_atlas({k:albedos[k].convert('RGBA') for k in albedos}|{'decal':decal},padding=2)
    rendered.update({'trim-atlas.png':png(atlas),'slate-decal.png':png(decal_out),'slate-decal-mask.png':png(decal_mask)})
    return {'schema':'mossrail.studio-material/v1','source':source_report,'materials':material_reports,
            'stage_meters':d['stage_m'],'trim_atlas':trim,'decal':decal_receipt,
            'preview_backend':'bounded CPU reference lighting, no GPU compression or device validation'},rendered


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--job',required=True)
    p.add_argument('--zip',action='store_true')
    a=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:
            report,files=run(w,decode(w.read(a.job,192*1024)[0]))
        if not a.zip:
            sys.stdout.buffer.write(encode(report))
        else:
            out=io.BytesIO()
            with zipfile.ZipFile(out,'w') as z:
                z.writestr(zipfile.ZipInfo('review.json'),encode(report))
                for name,data in sorted(files.items()):z.writestr(zipfile.ZipInfo(name),data)
            sys.stdout.buffer.write(out.getvalue())
    except (Fault,OSError,ValueError) as e:
        p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())


if __name__=='__main__': main()
