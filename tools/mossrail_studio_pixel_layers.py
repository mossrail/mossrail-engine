"""Native-grid RGBA layer, onion-skin, and atlas border operations."""
from PIL import Image

MAX_PIXELS = 4 * 1024 * 1024
MAX_SIDE = 8192


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _integer(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def _size(size):
    _require(type(size) in (tuple, list) and len(size) == 2
             and all(_integer(n, 1, MAX_SIDE) for n in size)
             and size[0] * size[1] <= MAX_PIXELS, 'Image size exceeds the native pixel budget.')
    return tuple(size)


def _image(image):
    _require(isinstance(image, Image.Image) and image.mode == 'RGBA',
             'Expected a decoded RGBA image.')
    return _size(image.size)


def _rect(image, rect):
    width, height = _image(image)
    _require(type(rect) in (tuple, list) and len(rect) == 4
             and all(_integer(n, 0, MAX_SIDE) for n in rect), 'Expected integer [x,y,w,h].')
    x, y, w, h = rect
    _require(w > 0 and h > 0 and x + w <= width and y + h <= height,
             'Crop must be nonempty and entirely inside the source.')
    return x, y, w, h


def composite(size, layers):
    """Composite back to front, clipping layer offsets to the output canvas."""
    width, height = _size(size)
    _require(type(layers) in (list, tuple) and len(layers) <= 64, 'Layer count exceeds 64.')
    output = Image.new('RGBA', (width, height))
    work = 0
    for row in layers:
        _require(type(row) is dict and row.keys() == {'image', 'at', 'visible', 'opacity'},
                 'Unexpected layer fields.')
        art, at, visible, opacity = (row[k] for k in ('image', 'at', 'visible', 'opacity'))
        w, h = _image(art)
        _require(type(at) in (tuple, list) and len(at) == 2
                 and all(_integer(n, -MAX_SIDE, MAX_SIDE) for n in at)
                 and type(visible) is bool and _integer(opacity, 0, 255), 'Invalid layer controls.')
        if not visible or not opacity:
            continue
        x, y = at
        l, t, r, b = max(0, x), max(0, y), min(width, x+w), min(height, y+h)
        if l >= r or t >= b:
            continue
        work += (r-l) * (b-t)
        _require(work <= 32 * MAX_PIXELS, 'Visible compositing exceeds its pixel-work budget.')
        fragment = art.crop((l-x, t-y, r-x, b-y))
        if opacity < 255:
            fragment.putalpha(fragment.getchannel('A').point([(n*opacity+127)//255 for n in range(256)]))
        output.alpha_composite(fragment, (l, t))
    return output


def onion(current, previous=None, next_=None, *, opacity=64):
    """Draw previous then next underneath current; never change the source frames."""
    size = _image(current)
    _require(_integer(opacity, 0, 255), 'Invalid onion opacity.')
    layers = []
    for neighbor in (previous, next_):
        if neighbor is not None:
            _require(_image(neighbor) == size, 'Onion frames must share exact native dimensions.')
            layers.append({'image': neighbor, 'at': (0, 0), 'visible': True, 'opacity': opacity})
    layers.append({'image': current, 'at': (0, 0), 'visible': True, 'opacity': 255})
    return composite(size, layers)


def crop_scale(image, rect, scale=1):
    """Crop without implicit padding, then scale by exact nearest-neighbor replication."""
    x, y, w, h = _rect(image, rect)
    _require(_integer(scale, 1, 16), 'Nearest scale must be an integer from 1 to 16.')
    size = _size((w*scale, h*scale))
    cropped = image.crop((x, y, x+w, y+h))
    return cropped if scale == 1 else cropped.resize(size, Image.Resampling.NEAREST)


def extrude(image, padding):
    """Duplicate nearest edge texels and corners, preserving raw RGBA including invisible RGB."""
    w, h = _image(image)
    _require(_integer(padding, 0, 32), 'Atlas padding must be an integer from 0 to 32.')
    p = padding
    if not p:
        return image.copy()
    output = Image.new('RGBA', _size((w+2*p, h+2*p)))
    output.paste(image, (p, p))
    xs = ((0, 1, 0, p), (0, w, p, w), (w-1, w, p+w, p))
    ys = ((0, 1, 0, p), (0, h, p, h), (h-1, h, p+h, p))
    for ix, (l, r, x, width) in enumerate(xs):
        for iy, (t, b, y, height) in enumerate(ys):
            if ix == iy == 1:
                continue
            tile = image.crop((l, t, r, b)).resize((width, height), Image.Resampling.NEAREST)
            output.paste(tile, (x, y))
    return output


def verify_extrusion(atlas, rect, padding):
    """Check one complete declared gutter against its own content, not a mipmap claim."""
    x, y, w, h = _rect(atlas, rect)
    _require(_integer(padding, 1, 32), 'Verification requires 1 to 32 pixels of padding.')
    p = padding
    actual = crop_scale(atlas, (x-p, y-p, w+2*p, h+2*p))
    expected = extrude(crop_scale(atlas, rect), p)
    return actual.tobytes() == expected.tobytes()
