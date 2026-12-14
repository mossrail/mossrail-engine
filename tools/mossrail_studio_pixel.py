"""Native pixel-art editing/review for an explicitly pinned local asset pack."""
import argparse
import io
import sys
import zipfile
from pathlib import Path

from PIL import Image

from mossrail_art_direction_compare import _decode, _read
from mossrail_document import Fault, Workspace, decode, encode, sha
from mossrail_studio_art_bible import integer, keys, require, slug
from mossrail_studio_pixel_edit import edit
from mossrail_studio_pixel_layers import composite, crop_scale, extrude, onion, verify_extrusion
from mossrail_studio_pixel_metrics import analyze, inspect_pixel, compare

ROOT = Path(__file__).resolve().parents[1]
M = 1_000_000


def image(w, record):
    require(keys(record, ('path', 'sha256')), 'Expected pinned pack entry.')
    raw = _read(w, record['path'])
    require(sha(raw) == record['sha256'], 'Asset differs from the authorized pack pin.')
    return _decode(raw, Image)


def mask(size, xy):
    require(type(xy) is list and 1 <= len(xy) <= 65536, 'Mask requires a bounded list of explicit native pixels.')
    layer = Image.new('L', size, 0)
    for pair in xy:
        require(type(pair) is list and len(pair) == 2 and integer(pair[0], 0, size[0]-1)
                and integer(pair[1], 0, size[1]-1), 'Mask point is off the native canvas.')
        layer.putpixel(tuple(pair), 255)
    return layer


def atlased(images, pad):
    entries = [(k, im, extrude(im, pad)) for k, im in sorted(images.items())]
    width = sum(out.width for _, _, out in entries)
    height = max(out.height for _, _, out in entries)
    require(width * height <= 4 * M and width <= 4096 and height <= 4096, 'Atlas exceeds output budget.')
    dst = Image.new('RGBA', (width, height))
    cursor, report = 0, {}
    for k, im, out in entries:
        dst.paste(out, (cursor, 0))
        box = (cursor+pad, pad, cursor+pad+im.width, pad+im.height)
        report[k] = {'content_xyxy': list(box), 'uv_edges': [box[0]/width, box[1]/height, box[2]/width, box[3]/height],
                     'uv_texel_centers': [(box[0]+0.5)/width, (box[1]+0.5)/height,
                                          (box[2]-0.5)/width, (box[3]-0.5)/height],
                     'rgba_exact': dst.crop(box).tobytes() == im.tobytes(), 'padding': pad}
        cursor += out.width
    for entry in report.values():
        entry['guard_matches_edge'] = verify_extrusion(dst, (entry['content_xyxy'][0], entry['content_xyxy'][1], entry['content_xyxy'][2]-entry['content_xyxy'][0], entry['content_xyxy'][3]-entry['content_xyxy'][1]), pad)
        require(entry['rgba_exact'] and entry['guard_matches_edge'], 'Atlas lost native pixels or guard texels.')
    return dst, report


def run(w, d):
    fields = ('pack', 'purpose', 'candidate', 'palette', 'anchor', 'inspect', 'mask', 'operations',
              'crop', 'zoom', 'atlas_padding', 'layers', 'onion')
    require(keys(d, fields) and d['purpose'] == 'authorized-local-review', 'Provide a local authorized pack job.')
    pack, name = d['pack'], d['candidate']
    require(type(pack) is dict and 1 <= len(pack) <= 8 and all(slug(k) for k in pack)
            and slug(name) and name in pack, 'Unknown pack entry.')
    require('retouched' not in pack, 'Reserved atlas slot.')
    assets = {k: image(w, r) for k, r in pack.items()}
    candidate = assets[name]
    pal = d['palette']
    require(type(pal) is list and 2 <= len(pal) <= 256
            and all(type(c) is list and len(c) == 3 and all(integer(v, 0, 255) for v in c) for c in pal)
            and len({tuple(c) for c in pal}) == len(pal), 'Palette must contain unique RGB entries.')
    origin, inspect = d['anchor'], d['inspect']
    require(type(origin) is list and len(origin) == 2 and all(integer(v, -4096, 4096) for v in origin),
            'Two integer native anchor coordinates are required.')
    require(type(inspect) is list and len(inspect) == 2 and
            integer(inspect[0], 0, candidate.width-1) and integer(inspect[1], 0, candidate.height-1),
            'Pixel inspection coordinates out of bounds.')
    require(integer(d['zoom'], 1, 16) and integer(d['atlas_padding'], 1, 8), 'Invalid check scale or padding.')
    region = mask(candidate.size, d['mask'])
    hexpal = ["#%02x%02x%02x" % tuple(c) for c in pal]
    pre = analyze(candidate, palette=hexpal)
    revised, edits = edit(candidate, region, pal, d['operations'])
    post = analyze(revised, palette=hexpal)
    cropped = crop_scale(revised, d['crop'], 1)
    enlarged = crop_scale(revised, d['crop'], d['zoom'])
    grid = analyze(enlarged, scale=d['zoom'], anchor=tuple(origin), palette=hexpal)
    require(type(d['layers']) is list and 1 <= len(d['layers']) <= 8, 'Layer list out of bounds.')
    layers = []
    for entry in d['layers']:
        require(keys(entry, ('asset', 'at', 'opacity', 'visible')) and slug(entry['asset'])
                and entry['asset'] in assets, 'Unknown layer asset.')
        layers.append({'image': assets[entry['asset']], 'at': entry['at'],
                       'visible': entry['visible'], 'opacity': entry['opacity']})
    draft = composite(candidate.size, layers)
    require(keys(d['onion'], ('previous', 'next', 'opacity')), 'Invalid onion-skin configuration.')
    prev, nxt, opacity = (d['onion'][k] for k in ('previous', 'next', 'opacity'))
    require(all(k is None or k == '@original' or k == '@layers' for k in (prev, nxt)), 'Unrecognized neighboring frame.')
    known = {None: None, '@original': candidate, '@layers': draft}
    ghost = onion(revised, known[prev], known[nxt], opacity=opacity)
    atlas, rects = atlased({**assets, 'retouched': revised}, d['atlas_padding'])
    review = {'schema': 'mossrail.studio-pixel-review/v1', 'native_anchor': origin, 'authorized_pack': pack,
              'preflight': pre, 'after': post, 'preview_grid': grid, 'pixel': inspect_pixel(candidate, *inspect),
              'edits': edits, 'atlas': rects, 'atlas_size': list(atlas.size),
              'comparison': compare(revised, candidate, reference_sha256=sha(candidate.tobytes()))}
    return review, {'native.png': cropped, 'zoom.png': enlarged, 'retouched.png': revised,
                    'layer-composite.png': draft, 'onion.png': ghost, 'atlas.png': atlas}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--job', required=True, help='Workspace-relative JSON.')
    p.add_argument('--zip', action='store_true', help='Save report and native PNG captures to stdout ZIP.')
    a = p.parse_args()
    try:
        with Workspace(ROOT, ROOT / 'build/engine', read_only=True) as w:
            report, assets = run(w, decode(w.read(a.job, 256*1024)[0]))
        if not a.zip:
            sys.stdout.buffer.write(encode(report))
        else:
            b = io.BytesIO()
            with zipfile.ZipFile(b, 'w') as z:
                z.writestr(zipfile.ZipInfo('review.json'), encode(report))
                for k, im in sorted(assets.items()):
                    png = io.BytesIO()
                    im.save(png, format='PNG')
                    z.writestr(zipfile.ZipInfo(k), png.getvalue())
            sys.stdout.buffer.write(b.getvalue())
    except (Fault, PermissionError, OSError, ValueError) as err:
        p.exit(2, encode(err.data if isinstance(err, Fault) else {'message': str(err)}).decode())


if __name__ == '__main__':
    main()
