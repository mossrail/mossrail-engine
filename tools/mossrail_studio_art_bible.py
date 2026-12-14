"""Author, version, and review an art bible against pinned native PNGs."""
import argparse
import json
import re
from collections import Counter
from copy import deepcopy
from pathlib import Path

from mossrail_art_direction_compare import _decode, _read, compare, PIN
from mossrail_document import Fault, Workspace, address, decode, encode, sha

ROOT = Path(__file__).resolve().parents[1]
RULES = 'forms proportions density materials lighting contrast silhouette scale composition'.split()
SLUG = re.compile(r'[a-z][a-z0-9-]{0,62}\Z')
COLOR = re.compile(r'#[0-9a-fA-F]{6}\Z')
LIMIT = 128 * 1024
M = 1_000_000
RANGES = {'width': 4096, 'height': 4096, 'fill_ppm': M, 'contrast': 255}
KEYS = {f'{which}_{k}' for which in ('min', 'max') for k in RANGES} | {'min_palette_ppm', 'max_edge_ppm'}
REVIEW_KEYS = {'candidate_sha256', 'bible_sha256', 'profile', 'reviewer', 'observations', 'exceptions'}


def require(condition, message, **fields):
    if not condition:
        raise Fault('MR_ART_BIBLE_INVALID', message, **fields)


def words(value):
    return type(value) is str and 8 <= len(value.strip()) <= 700 and value.isprintable()


def keys(obj, expected):
    return type(obj) is dict and obj.keys() == set(expected)


def integer(n, lo, hi):
    return type(n) is int and lo <= n <= hi


def pin(value):
    return type(value) is str and PIN.fullmatch(value)


def slug(value):
    return type(value) is str and SLUG.fullmatch(value)


def revision(d):
    return sha(json.dumps(d, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode())


def validate(w, d, *, check_images=True):
    require(keys(d, ('id', 'version', 'parent', 'profiles')) and slug(d['id']) and integer(d['version'], 1, 65535),
            'Expected a named and versioned art bible.')
    require((d['version'] == 1 and d['parent'] is None) or (d['version'] > 1 and pin(d['parent'])),
            'A later version requires the parent revision.')
    profiles = d['profiles']
    require(type(profiles) is dict and 1 <= len(profiles) <= 24, 'Expected at most 24 profiles.')
    for name, p in profiles.items():
        require(slug(name) and keys(p, RULES + ['palette', 'references', 'limits']), 'Invalid profile.', profile=name)
        require(all(words(p[k]) for k in RULES), 'All visual rules must be described.', profile=name)
        colors = p['palette']
        require(type(colors) is list and 2 <= len(colors) <= 32
                and all(type(c) is str and COLOR.fullmatch(c) for c in colors)
                and len({c.lower() for c in colors}) == len(colors), 'Invalid palette.', profile=name)
        limits = p['limits']
        require(keys(limits, KEYS), 'Incomplete metric limits.', profile=name)
        for k, maximum in RANGES.items():
            lo, hi = (limits[prefix + '_' + k] for prefix in ('min', 'max'))
            require(integer(lo, int(k in ('width', 'height')), maximum) and integer(hi, lo, maximum),
                    'Invalid metric range.', profile=name, metric=k)
        require(all(integer(limits[k], 0, M) for k in ('min_palette_ppm', 'max_edge_ppm')),
                'Invalid ratio limits.', profile=name)
        refs = p['references']
        require(keys(refs, ('positive', 'negative')), 'Positive and negative references are required.', profile=name)
        seen = set()
        for polarity in ('positive', 'negative'):
            rows = refs[polarity]
            require(type(rows) is list and 1 <= len(rows) <= 3, 'Expected one to three references.', profile=name)
            for r in rows:
                require(keys(r, ('path', 'sha256', 'note')) and pin(r['sha256']) and words(r['note']),
                        'Invalid reference.', profile=name)
                address(r['path'])
                require(r['sha256'] not in seen, 'Positive and negative cannot reuse the same image.', profile=name)
                seen.add(r['sha256'])
                if check_images:
                    artifact(w, r['path'], expected=r['sha256'], metrics=False)
    return d


def artifact(w, path, palette=(), *, expected=None, metrics=True):
    from PIL import Image
    raw = _read(w, path)
    digest = sha(raw)
    require(expected is None or digest == expected, 'Reference bytes do not match their pin.', path=path)
    with _decode(raw, Image) as im:
        width, height = im.size
        if not metrics:
            return
        # Uniform art metrics, never resize. Ignore transparent margins in palette and contrast.
        luminance = bytearray(width * height)
        opaque = bytearray(width * height)
        colors = Counter()
        hist = [0] * 256
        rgba = im.tobytes()
        channels = (iter(rgba),) * 4
        for i, (r, g, b, a) in enumerate(zip(*channels)):
            if a >= 128:
                opaque[i] = 1
                luminance[i] = l = (54 * r + 183 * g + 19 * b + 128) // 256
                hist[l] += 1
                colors[(r, g, b)] += 1
        n = sum(hist)
        require(n > 0, 'Candidate/reference has no visible pixels.', path=path)
        def percentile(p):
            cumulative = 0
            for value, count in enumerate(hist):
                cumulative += count
                if cumulative * 100 >= p * n:
                    return value
        edges = pairs = 0
        for i, present in enumerate(opaque):
            if not present:
                continue
            if i % width and opaque[i - 1]:
                pairs += 1
                edges += abs(luminance[i] - luminance[i - 1]) >= 32
            if i >= width and opaque[i - width]:
                pairs += 1
                edges += abs(luminance[i] - luminance[i - width]) >= 32
        allowed = [tuple(bytes.fromhex(c[1:])) for c in palette]
        match = sum(v for (r, g, b), v in colors.items()
                    if any((r-a)**2 + (g-d)**2 + (b-e)**2 <= 42**2 for a, d, e in allowed))
        return {'path': path, 'sha256': digest, 'width': width, 'height': height, 'visible_pixels': n,
                'fill_ppm': n * M // (width * height), 'contrast': percentile(90) - percentile(10),
                'palette_ppm': match * M // n, 'edge_ppm': edges * M // max(1, pairs)}


def review(w, d, profile, candidate, signoff=None):
    require(slug(profile) and profile in d['profiles'], 'Unknown art profile.')
    p = d['profiles'][profile]
    current = artifact(w, candidate, p['palette'])
    findings = {}
    for rule, boundary in sorted(p['limits'].items()):
        direction, metric = rule.split('_', 1)
        v = current[metric]
        if (direction == 'min' and v < boundary) or (direction == 'max' and v > boundary):
            findings[rule] = {'observed': v, 'limit': boundary}
    references = {}
    for kind, rows in p['references'].items():
        references[kind] = []
        for r in rows:
            ref = artifact(w, r['path'], p['palette'], expected=r['sha256'])
            deltas = {m: current[m] - ref[m] for m in ('width', 'height', 'fill_ppm', 'contrast', 'palette_ppm', 'edge_ppm')}
            diff = compare(w, {'path': r['path'], 'sha256': r['sha256']}, candidate, M)
            references[kind].append({'metrics': ref, 'comparison_delta': deltas, 'native_rgba_diff_ppm': diff['diff_ppm'],
                                     'note': r['note']})
    status = 'visual_review_pending' if not findings else 'outside_limits'
    if signoff is not None:
        require(keys(signoff, REVIEW_KEYS) and signoff['candidate_sha256'] == current['sha256']
                and signoff['bible_sha256'] == revision(d) and signoff['profile'] == profile and words(signoff['reviewer']),
                'Visual review is not tied to this candidate, art-bible version and profile.')
        observations, exceptions = signoff['observations'], signoff['exceptions']
        require(keys(observations, RULES) and all(keys(v, ('pass', 'note')) and type(v['pass']) is bool
                and words(v['note']) for v in observations.values()), 'Visual observations required for each art rule.')
        bad_visual = {'visual:' + k for k, v in observations.items() if not v['pass']}
        problems = set(findings) | bad_visual
        require(type(exceptions) is dict and set(exceptions) <= problems and all(words(v) for v in exceptions.values()),
                'Exceptions require a specific active issue and justification.')
        status = 'rejected' if problems - set(exceptions) else ('approved_with_exceptions' if exceptions else 'approved')
    return {'schema': 'mossrail.art-bible-review/v1', 'bible_sha256': revision(d), 'style_version': d['version'],
            'profile': profile, 'candidate': current, 'findings': findings, 'references': references,
            'signoff': signoff, 'status': status}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('op', choices=('create', 'validate', 'query', 'compare', 'revise', 'export'))
    p.add_argument('--bible', required=True, help='Workspace JSON style source.')
    p.add_argument('--profile')
    p.add_argument('--candidate')
    p.add_argument('--signoff')
    p.add_argument('--changes', help='Workspace JSON profile replacements, keyed by profile ID.')
    args = p.parse_args()
    try:
        with Workspace(ROOT, ROOT / 'build/engine', read_only=True) as w:
            read = lambda path: decode(w.read(path, LIMIT)[0])
            d = read(args.bible)
            if args.op == 'create':
                require(keys(d, ('id', 'profiles')), 'Creation needs only an id and profiles.')
                d = {**d, 'version': 1, 'parent': None}
            validate(w, d)
            if args.op == 'compare':
                require(args.candidate is not None and args.profile is not None, 'Comparison needs a profile and candidate.')
                out = review(w, d, args.profile, args.candidate, read(args.signoff) if args.signoff else None)
            elif args.op == 'revise':
                require(args.changes is not None, 'Revision needs profile replacements.')
                changes = read(args.changes)
                require(type(changes) is dict and bool(changes), 'Expected replacement profiles.')
                updated = deepcopy(d)
                updated['profiles'].update(changes)
                require(updated['profiles'] != d['profiles'], 'No changes.')
                updated.update(version=d['version'] + 1, parent=revision(d))
                out = validate(w, updated)
            elif args.op == 'query':
                require(args.profile in d['profiles'], 'Unknown art profile.')
                out = {'style_version': d['version'], 'bible_sha256': revision(d),
                       'profile': d['profiles'][args.profile]}
            elif args.op == 'validate':
                out = {'valid': True, 'style_version': d['version'], 'bible_sha256': revision(d),
                       'profiles': sorted(d['profiles'])}
            else:
                out = d
        print(encode(out).decode(), end='')
        if args.op == 'compare' and out['status'] in ('outside_limits', 'rejected'):
            raise SystemExit(3)
    except (Fault, OSError, ImportError) as err:
        p.exit(2, encode(err.data if isinstance(err, Fault) else {'code': 'MR_ART_BIBLE_IO', 'message': str(err)}).decode())


if __name__ == '__main__':
    main()
