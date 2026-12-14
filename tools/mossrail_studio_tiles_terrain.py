"""Shared native grid projection with cardinal transitions and concave corners."""
import re

ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z')
CARDINAL = (('N',0,-1,1),('E',1,0,2),('S',0,1,4),('W',-1,0,8))
DIAGONAL = (('NE',1,-1,1,'N','E'),('SE',1,1,2,'S','E'),
            ('SW',-1,1,4,'S','W'),('NW',-1,-1,8,'N','W'))


def _need(ok, message):
    if not ok:
        raise ValueError(message)


def _int(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def _id(x):
    return type(x) is str and len(x) <= 64 and ID.fullmatch(x) is not None


def _symbol(x):
    return type(x) is str and len(x) == 1 and 33 <= ord(x) <= 126


def _overlay(m, key, mask):
    value = m.get(key)
    if not mask or value is None:
        return None
    return value if type(value) is str else value.get(str(mask))


def derive(rows, origin, tile_px, materials):
    """Return native placements, their adjacency masks, and optional overlay commands."""
    _need(type(materials) is dict and len(materials) == 2 and all(map(_symbol,materials)),
          'Declare exactly two printable ASCII terrain symbols.')
    for material in materials.values():
        _need(type(material) is dict and {'base'} <= material.keys() <= {'base','edge','corner'}
              and _id(material['base']), 'Invalid native terrain art mapping.')
        for kind in ('edge','corner'):
            if kind in material:
                v = material[kind]
                _need(_id(v) or (type(v) is dict and len(v)<=15 and all(
                    k in {str(i) for i in range(1,16)} and _id(art) for k,art in v.items())),
                    'Optional overlays require an art ID or mapping from decimal masks 1–15.')
    _need(type(rows) is list and 1 <= len(rows) <= 128 and type(rows[0]) is str
          and 1 <= len(rows[0]) <= 128, 'Native grid must be nonempty and at most 128 by 128.')
    w,h = len(rows[0]),len(rows)
    _need(w*h <= 8192 and all(type(row) is str and len(row) == w and set(row) <= materials.keys() for row in rows),
          'Ragged grid, unknown terrain, or excessive cells.')
    _need(type(origin) in (tuple,list) and len(origin)==2 and all(_int(v,-1000000,1000000) for v in origin)
          and _int(tile_px,1,128), 'Invalid integer shared origin or square tile size.')
    ox,oy = origin

    def at(x,y):
        return rows[y][x] if 0<=x<w and 0<=y<h else None

    cells=[]; commands=[]; transitions=0
    for y,row in enumerate(rows):
        for x,symbol in enumerate(row):
            neighbors={d:at(x+dx,y+dy) for d,dx,dy,_ in CARDINAL}
            same=sum(bit for d,_,_,bit in CARDINAL if neighbors[d]==symbol)
            edges=[{'edge':d,'neighbor':neighbors[d]} for d,_,_,_ in CARDINAL
                   if neighbors[d] is not None and neighbors[d]!=symbol]
            edge=sum(bit for d,_,_,bit in CARDINAL if neighbors[d] is not None and neighbors[d]!=symbol)
            corner=0
            for _,dx,dy,bit,a,b in DIAGONAL:
                diagonal=at(x+dx,y+dy)
                if neighbors[a]==neighbors[b]==symbol and diagonal is not None and diagonal!=symbol:
                    corner |= bit
            transitions += sum(item['edge'] in ('E','S') for item in edges)
            xy=[ox+x*tile_px,oy+y*tile_px]
            art=materials[symbol]
            choices=(art['base'],_overlay(art,'edge',edge),_overlay(art,'corner',corner))
            cells.append({'cell':[x,y],'at':xy[:],'material':symbol,'same_mask':same,'edge_mask':edge,
                          'corner_mask':corner,'edges_to':edges,
                          'art':dict(zip(('base','edge','corner'),choices))})
            for layer,sprite in enumerate(choices):
                if sprite is not None:
                    commands.append({'at':xy[:],'sprite':sprite,'layer':layer})
    # A stable back-to-front stream, without allowing overlays to redefine geometry.
    commands.sort(key=lambda row:row['layer'])
    return {'schema':'mossrail.studio-tiles-terrain/v1','size':[w,h],'origin':[ox,oy],'tile_px':tile_px,
            'cells':cells,'commands':commands,'transition_boundaries':transitions,
            'coordinate_space':'orthogonal-native-pixels','boundary_policy':'no-outside-material'}


def audit_seam(rgba, width, height, a, b, edge):
    """Compare exact opposing texel rows/columns of strictly touching native rectangles."""
    _need(_int(width,1,8192) and _int(height,1,8192) and width*height<=4*1024*1024
          and type(rgba) is bytes and len(rgba)==4*width*height, 'Invalid rendered RGBA frame.')
    for rect in (a,b):
        _need(type(rect) in (list,tuple) and len(rect)==4 and all(type(v) is int for v in rect),
              'Expected rectangular native samples.')
        x,y,w,h=rect
        _need(0<=x<x+w<=width and 0<=y<y+h<=height, 'Rendered seam rectangle outside frame.')
    x,y,w,h=a; u,v,j,k=b
    if edge in ('E','W'):
        _need(y==v and h==k and (x+w==u if edge=='E' else u+j==x), 'Horizontal seam is not adjacent/aligned.')
        pairs=(((x+w-1,y+i),(u,v+i)) if edge=='E' else ((x,y+i),(u+j-1,v+i)) for i in range(h))
        length=h
    elif edge in ('N','S'):
        _need(x==u and w==j and (y+h==v if edge=='S' else v+k==y), 'Vertical seam is not adjacent/aligned.')
        pairs=(((x+i,y+h-1),(u+i,v)) if edge=='S' else ((x+i,y),(u+i,v+k-1)) for i in range(w))
        length=w
    else:
        raise ValueError('Seam edge must be N, E, S or W.')
    def pixel(p):
        pos=(p[1]*width+p[0])*4
        return rgba[pos:pos+4]
    mismatches=[i for i,(left,right) in enumerate(pairs) if pixel(left)!=pixel(right)]
    return {'edge':edge,'samples':length,'mismatches':len(mismatches),
            'mismatch_indices':mismatches,'passed':not mismatches}
