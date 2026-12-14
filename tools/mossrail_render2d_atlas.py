"""Decode workspace PNGs and slice exact, bounded RGBA regions."""
from hashlib import sha256
from io import BytesIO
import re
from mossrail_document import Fault

MAX_IMAGE_PIXELS = 4 * 1024**2
MAX_TOTAL_PIXELS = 16 * 1024**2

def need(ok, code='SCHEMA'):
    if not ok:
        raise Fault('MR_RENDER2D_ATLAS_' + code, 'Invalid 2D image/atlas definition or source.')

def name(v):
    return type(v) is str and re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]{0,63}', v) is not None

def atlas(scene, root):
    from PIL import Image
    singles, sheets = scene.get('sprites', {}), scene.get('sheets', {})
    need(type(singles) is dict and type(sheets) is dict and len(singles) + len(sheets) <= 64)
    need(all(map(name, singles.keys() | sheets.keys())))
    outputs, sources = {}, []
    loaded = pixels = cuts = 0

    def read_image(src, expected):
        nonlocal loaded
        need(type(src) is dict and src.keys() in (expected, expected | {'sha256'}))
        path, pin = src['path'], src.get('sha256')
        need(type(path) is str and path.lower().endswith('.png'))
        need('sha256' not in src or type(pin) is str and re.fullmatch(r'[a-f0-9]{64}', pin))
        raw, _ = root.read(path, 16 * 1024**2)
        digest = sha256(raw).hexdigest()
        need(pin is None or digest == pin, 'PIN')
        need(len(raw) >= 29 and raw[:8] == b'\x89PNG\r\n\x1a\n' and raw[12:16] == b'IHDR' and raw[24] <= 8, 'FORMAT')
        try:
            with Image.open(BytesIO(raw), formats=['PNG']) as img:
                w, h = img.size
                loaded += w * h
                need(0 < w <= 4096 and 0 < h <= 4096 and w*h <= MAX_IMAGE_PIXELS and loaded <= MAX_TOTAL_PIXELS, 'LIMIT')
                need(not getattr(img, 'is_animated', False), 'FORMAT')
                rgba = img.convert('RGBA')
                rgba.info.clear()
        except Image.DecompressionBombError:
            raise Fault('MR_RENDER2D_ATLAS_LIMIT', 'PNG exceeds decompression limits.') from None
        except (OSError, ValueError, SyntaxError, EOFError):
            raise Fault('MR_RENDER2D_ATLAS_FORMAT', 'PNG could not be decoded.') from None
        sources.append({'path': path, 'width': w, 'height': h, 'sha256': digest})
        return rgba

    def reserve(key, size):
        nonlocal pixels
        need(name(key) and key not in outputs)
        pixels += size[0] * size[1]
        need(len(outputs) < 256 and pixels <= MAX_TOTAL_PIXELS, 'LIMIT')

    for key, src in sorted(singles.items()):
        image = read_image(src, {'path'})
        reserve(key, image.size)
        outputs[key] = image
    for _, sheet in sorted(sheets.items()):
        image = read_image(sheet, {'path', 'sprites'})
        frames = sheet['sprites']
        need(type(frames) is dict and 1 <= len(frames) <= 256 and all(map(name, frames)))
        for key, rect in sorted(frames.items()):
            need(type(rect) is list and len(rect) == 4 and all(type(x) is int for x in rect))
            x, y, w, h = rect
            need(x >= 0 and y >= 0 and w > 0 and h > 0 and x+w <= image.width and y+h <= image.height, 'BOUNDS')
            reserve(key, (w, h))
            outputs[key] = image.crop((x, y, x+w, y+h))
            cuts += 1
    return outputs, {'source_count': len(sources), 'sheet_count': len(sheets),
                     'sprite_count': len(outputs), 'atlas_frames': cuts,
                     'rgba_bytes': 4*pixels, 'sources': sources}
