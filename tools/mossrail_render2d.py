"""Bounded deterministic 2D render graph: workspace in; PNG or JSON on stdout."""
from hashlib import sha256
from io import BytesIO
from math import floor
from PIL import Image, ImageDraw, ImageOps
from mossrail_document import decode, encode, fail
from mossrail_render2d_atlas import atlas, name
from mossrail_render2d_camera import postprocess, project
from mossrail_render2d_composite import composite
from mossrail_render2d_tiles import tile_commands

MAX_PIXELS = 4 * 1024**2
MAX_RASTER = 24 * 1024**2
MAX_COMMANDS = 8192

def need(ok, message):
    if not ok:
        fail('MR_RENDER2D', message)

def fields(row, required, optional=''):
    a, b = set(required.split()), set(optional.split())
    need(type(row) is dict and a <= row.keys() <= a | b, 'Unexpected/missing render fields.')

def whole(v, lo, hi):
    return type(v) is int and lo <= v <= hi

def number(v, lo, hi):
    return type(v) in (int, float) and lo <= v <= hi

def pair(v, lo, hi, check):
    return type(v) is list and len(v) == 2 and all(check(x, lo, hi) for x in v)

def rgba(v):
    need(type(v) is list and len(v) == 4 and all(whole(q, 0, 255) for q in v), 'Expected RGBA8.')
    return tuple(v)

def rows(v, limit):
    need(type(v) is list and len(v) <= limit, 'Render list exceeds its budget.')
    return v

def order(layer, depth, y, current):
    need(whole(layer, -8192, 8192) and number(depth, -100000, 100000), 'Invalid layer/depth.')
    return layer, depth, y, current

def frame(scene, root, tick):
    fields(scene, 'schema passes present', 'sprites sheets')
    need(scene['schema'] == 'mossrail.render2d/v1' and whole(tick, 0, 1_000_000), 'Invalid render schema or tick.')
    textures, resources = atlas(scene, root)
    targets, report, pixels, count, raster = {}, {}, 0, 0, 0

    def charge(area):
        nonlocal raster
        raster += area
        need(raster <= MAX_RASTER, 'Render pixel work budget exceeded.')

    for ps in rows(scene['passes'], 12):
        fields(ps, 'id size', 'backend clear camera parallax pixel_snap y_sort commands tiles primitives lighting normals postprocess')
        key, size = ps['id'], ps['size']
        need(name(key) and key not in textures and key not in targets, 'Target IDs must be unique and distinct from sprites.')
        need(pair(size, 1, 4096, whole) and size[0]*size[1] <= MAX_PIXELS, 'Invalid render target dimensions.')
        w, h = size
        charge(w*h)
        clear = rgba(ps.get('clear', [0,0,0,0]))
        backend = ps.get('backend','cpu')
        need(backend in ('cpu','gles-batch'), 'Unsupported 2D pass backend.')
        dest = Image.new('RGBA', (w,h), clear) if backend=='cpu' else None
        cam, parallax, snap = ps.get('camera'), ps.get('parallax', 1), ps.get('pixel_snap', True)
        y_sort = ps.get('y_sort', False)
        need(type(y_sort) is bool, 'y_sort must be boolean.')
        project(0, 0, cam, parallax, snap)  # validate even for an empty pass
        zoom = 1 if cam is None else cam.get('zoom', 1)
        queue = []

        def get_source(source):
            need(name(source) and (source in targets or source in textures), 'Unknown texture or forward render target.')
            return textures[source] if source in textures else targets[source]

        def add(command, layer=0, depth=0):
            nonlocal count
            count += 1
            need(count <= MAX_COMMANDS, 'Too many draw commands.')
            kind = command.get('type', 'sprite')
            if kind == 'sprite':
                fields(command, 'sprite at', 'type layer depth sort_y elevation parallax flip_x flip_y alpha clip mask blend material')
                source = command['sprite']
                sprite = get_source(source)
                at = command['at']
                need(pair(at, -100000, 100000, number), 'Invalid sprite origin.')
                elevation = command.get('elevation',0)
                need(number(elevation,-16384,16384), 'Invalid elevation.')
                x, y = project(at[0],at[1]-elevation,cam,command.get('parallax',parallax),snap)
                y_key = command.get('sort_y', at[1] + sprite.height)
                need(number(y_key, -105000, 105000), 'Invalid Y sort anchor.')
                mask = get_source(command['mask']) if 'mask' in command else None
                clip = command.get('clip')
                need(clip is None or type(clip) is list and len(clip) == 4 and all(whole(v,-100000,100000) for v in clip) and min(clip[2:]) >= 0, 'Invalid screen clip.')
                fx, fy, alpha = command.get('flip_x', False), command.get('flip_y', False), command.get('alpha',255)
                mode = command.get('blend','normal')
                need(type(fx) is bool and type(fy) is bool and whole(alpha,0,255) and mode in ('normal','add','multiply','screen'), 'Invalid sprite transform or blend.')
                need(mask is None or mask.size == sprite.size, 'Sprite and mask must have equal native dimensions.')
                material = command.get('material')
                style = None
                if material is not None:
                    fields(material,'tint','shader')
                    shader=material.get('shader','tint')
                    need(shader in ('tint','monochrome','invert'), 'Unknown 2D material shader.')
                    style=(rgba(material['tint']),shader)
                queue.append((order(command.get('layer', layer), command.get('depth', depth), y_key if y_sort else 0, len(queue)),
                    ('sprite', source, sprite, floor(x), floor(y), fx, fy, alpha, mode, clip, mask, style)))
            else:
                base = command['a'][1] if kind == 'line' else max(p[1] for p in command['points'])
                queue.append((order(layer, depth, base if y_sort else 0, len(queue)), (kind, command)))

        for tile in rows(ps.get('tiles', []), 16):
            fields(tile, 'map', 'layer depth')
            for cmd in tile_commands(tile['map'], tick):
                add({'sprite':cmd['sprite'],'at':[cmd['x'],cmd['y']]}, tile.get('layer',0), tile.get('depth',0))
        for cmd in rows(ps.get('commands', []), 4096):
            fields(cmd,'sprite at','layer depth sort_y elevation parallax flip_x flip_y alpha clip mask blend material')
            add(cmd)
        if 'primitives' in ps:
            from mossrail_render2d_primitives import expand
            for elem in rows(ps['primitives'], 512):
                fields(elem, 'shape', 'layer depth')
                for cmd in expand(elem['shape'], tick):
                    add(cmd, elem.get('layer',0), elem.get('depth',0))

        # CPU consecutive batches never reorder draw calls. Transform cache covers repeated tile atlas refs.
        last, batches, drawn, skipped, cache, cached_pixels = None, 0, 0, 0, {}, 0
        gpu_jobs, gpu_report = [], None
        for _, element in sorted(queue):
            if element[0] == 'sprite':
                _, ref, sprite, x, y, fx, fy, alpha, mode, clip, mask, style = element
                tint,shader=style or ((255,255,255,255),'tint')
                sw, sh = sprite.width*zoom, sprite.height*zoom
                if x >= w or y >= h or x+sw <= 0 or y+sh <= 0 or not alpha:
                    skipped += 1
                    continue
                charge(min(sw, w)*min(sh, h))
                need(sw <= 8192 and sh <= 8192 and sw*sh <= MAX_PIXELS, 'Scaled sprite exceeds pixel budget.')
                if backend=='gles-batch':
                    need(mode=='normal' and alpha==255 and mask is None and clip is None and not fx and not fy
                         and tint[3]==255, 'GLES batch uses plain cutouts; select CPU for masks, flips, clips or translucency.')
                    gpu_jobs.append((ref,sprite,x,y,sw,sh,tint[:3],shader))
                    drawn += 1
                    continue
                state = (ref, fx, fy, alpha, mode, id(mask), style, None if clip is None else tuple(clip))
                if state != last:
                    batches += 1
                last = state
                cache_key = (ref,fx,fy,alpha,id(mask),style)
                if cache_key in cache:
                    spr, msk = cache[cache_key]
                else:
                    spr, msk = sprite, mask
                    def transform(im):
                        if fx: im = ImageOps.mirror(im)
                        if fy: im = ImageOps.flip(im)
                        if zoom != 1: im = im.resize((sw,sh), Image.Resampling.NEAREST)
                        return im
                    if fx or fy or zoom != 1 or alpha != 255 or style is not None:
                        charge(sw*sh*(1 + (mask is not None)))
                    spr = transform(spr)
                    msk = transform(msk) if msk is not None else None
                    if alpha != 255 or style is not None:
                        rgb=list(spr.split())
                        if shader=='monochrome':
                            # Matches the fixed high-precision GLES shader's integer coefficients.
                            from PIL import ImageMath
                            grey=ImageMath.lambda_eval(lambda a:(a['r']*77+a['g']*150+a['b']*29+128)>>8,
                                r=rgb[0].convert('I'),g=rgb[1].convert('I'),b=rgb[2].convert('I')).convert('L')
                            rgb[:3]=[grey]*3
                        elif shader=='invert':
                            rgb[:3]=[ImageOps.invert(band) for band in rgb[:3]]
                        colors = [band.point([((i*f+127)//255) for i in range(256)]) for band, f in zip(rgb,tint)]
                        colors[3] = colors[3].point([((i*alpha+127)//255) for i in range(256)])
                        spr = Image.merge('RGBA', colors)
                    held = sw*sh*(1 + (mask is not None))
                    if cached_pixels + held <= MAX_PIXELS and len(cache) < 128:
                        cache[cache_key] = (spr,msk)
                        cached_pixels += held
                composite(dest, spr, x,y,mode=mode,clip=clip,mask=msk)
                drawn += 1
                continue
            need(backend=='cpu','GLES batch accepts sprite commands only.')
            last = None
            kind, cmd = element
            points = [cmd['a'],cmd['b']] if kind == 'line' else cmd['points']
            xy = [tuple(map(floor,project(*p, cam, parallax, snap))) for p in points]
            line = cmd.get('width', 0)*zoom
            pad = line + 1
            x0,x1 = max(0,min(p[0] for p in xy)-pad), min(w,max(p[0] for p in xy)+pad+1)
            y0,y1 = max(0,min(p[1] for p in xy)-pad), min(h,max(p[1] for p in xy)+pad+1)
            if x0 >= x1 or y0 >= y1:
                skipped += 1
                continue
            charge((x1-x0)*(y1-y0))
            patch = Image.new('RGBA',(x1-x0,y1-y0))
            draw = ImageDraw.Draw(patch)
            xy = [(x-x0,y-y0) for x,y in xy]
            if kind == 'line': draw.line(xy,fill=tuple(cmd['rgba']),width=line)
            else: draw.polygon(xy,fill=tuple(cmd['rgba']))
            composite(dest, patch, x0,y0)
            batches += 1
            drawn += 1
        if backend=='gles-batch':
            from mossrail_render2d_gles import draw
            dest, gpu_report = draw((w,h),clear,gpu_jobs)
        if 'lighting' in ps:
            from mossrail_render2d_lighting import lighting
            dest = lighting(dest, ps['lighting'], get_source(ps['normals']) if 'normals' in ps else None)
        else:
            need('normals' not in ps, 'Normal texture requires lighting.')
        dest = postprocess(dest, ps.get('postprocess', []))
        pixels += dest.width*dest.height
        need(pixels <= 2*MAX_PIXELS,'Retained render targets exceed budget.')
        targets[key] = dest
        report[key] = {'size':list(dest.size),'drawn':drawn,'culled':skipped,'cpu_batches':batches,'gpu':gpu_report,
                       'rgba_sha256':sha256(dest.tobytes()).hexdigest()}
    present = scene['present']
    need(name(present) and present in targets, 'Present must reference a completed render target.')
    return targets[present], {'schema':'mossrail.render2d-report/v1','tick':tick,'present':present,
                              'resources':resources,'commands':count,'raster_work':raster,'passes':report}

def run(root, scene, tick, format):
    im, result = frame(decode(root.read(scene)[0]), root, tick)
    if format == 'json':
        return encode(result)
    buf = BytesIO()
    im.save(buf, format='PNG', compress_level=6)
    return buf.getvalue()
