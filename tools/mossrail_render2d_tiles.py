"""Expand bounded tilemaps into ordered screen-plane sprite coordinates."""
import re
from mossrail_document import fail

ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}\Z')

def need(ok, msg):
    if not ok:
        fail('MR_RENDER2D_TILES', msg)

def ident(v):
    return type(v) is str and ID.fullmatch(v) is not None

def integer(v, a, b):
    return type(v) is int and a <= v <= b

def pair(v, a, b):
    return type(v) is list and len(v) == 2 and all(integer(k, a, b) for k in v)

def tile_commands(spec, tick):
    need(type(spec) is dict and spec.keys() == {'layout', 'origin', 'size', 'rows', 'tiles'}, 'Invalid tilemap fields.')
    need(integer(tick, 0, 2**31-1), 'Invalid tile tick.')
    layout, origin, size, rows, raw = (spec[k] for k in ('layout', 'origin', 'size', 'rows', 'tiles'))
    need(type(layout) is str and layout in ('orthogonal', 'isometric', 'hex') and pair(origin, -65536, 65536) and pair(size, 1, 512), 'Invalid layout, origin or tile size.')
    ox, oy = origin
    w, h = size
    need(layout == 'orthogonal' or h % 2 == 0 and w % (4 if layout == 'hex' else 2) == 0, 'Isometric requires even dimensions; hex requires width divisible by 4 and even height.')
    need(type(rows) is list and 1 <= len(rows) <= 128 and all(type(r) is list for r in rows), 'Expected a bounded row array.')
    cols, height = len(rows[0]), len(rows)
    need(1 <= cols <= 128 and cols*height <= 4096 and all(len(r) == cols for r in rows), 'Tiles must form a rectangular grid of at most 4096 cells.')
    valid_masks = {str(x) for x in range(64 if layout == 'hex' else 16)}
    need(type(raw) is dict and 1 <= len(raw) <= 128, 'Invalid tile definitions.')
    terrain, variants, animated = {}, {}, {}
    for key, v in raw.items():
        need(ident(key) and type(v) is dict and {'sprite'} <= v.keys() <= {'sprite', 'terrain', 'variants', 'animation'} and ident(v['sprite']), 'Invalid tile definition.')
        terrain[key], variants[key] = tr, vr = v.get('terrain'), v.get('variants', {})
        frames = v.get('animation', [])
        need(tr is None or ident(tr), 'Invalid terrain label.')
        need(type(vr) is dict and len(vr) <= len(valid_masks) and (not vr or tr is not None) and all(m in valid_masks and ident(sp) for m, sp in vr.items()), 'Invalid terrain mask.')
        need(type(frames) is list and len(frames) <= 32 and all(type(f) is dict and f.keys() == {'sprite', 'ticks'} and ident(f['sprite']) and integer(f['ticks'],1,4096) for f in frames), 'Invalid tile animation.')
        animated[key] = v['sprite']
        if frames:
            remaining = tick % sum(f['ticks'] for f in frames)
            for f in frames:
                if remaining < f['ticks']:
                    animated[key] = f['sprite']
                    break
                remaining -= f['ticks']
    need(all(t is None or ident(t) and t in raw for row in rows for t in row), 'Unknown tile ID.')
    out = []
    for row, line in enumerate(rows):
        for col, key in enumerate(line):
            if key is None:
                continue
            if layout == 'orthogonal':
                x, y = ox+col*w, oy+row*h
            elif layout == 'isometric':
                x, y = ox+(col-row)*(w//2), oy+(col+row)*(h//2)
            else:
                x, y = ox+col*(w*3//4), oy+row*h+(col%2)*(h//2)
            sprite = animated[key]
            if variants[key]:
                u = col % 2 - 1
                offsets = ((0,-1),(1,u),(1,u+1),(0,1),(-1,u+1),(-1,u)) if layout == 'hex' else ((0,-1),(1,0),(0,1),(-1,0))
                mask = 0
                for bit, (dc, dr) in enumerate(offsets):
                    nc, nr = col+dc, row+dr
                    if 0 <= nc < cols and 0 <= nr < height and terrain.get(rows[nr][nc]) == terrain[key]:
                        mask |= 1 << bit
                sprite = variants[key].get(str(mask), sprite)
            out.append((y, x, row, col, {'sprite': sprite, 'x': x, 'y': y}))
    out.sort(key=lambda item: item[:4])
    return [entry[-1] for entry in out]
