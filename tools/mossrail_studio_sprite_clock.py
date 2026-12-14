"""Integer-tick sprite direction, segment, exposure and cue clock."""
from bisect import bisect_right
import re

LIMIT = 3600
ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z')
SHA = re.compile(r'[0-9a-f]{64}\Z')
PHASES = ('idle', 'anticipation', 'action', 'smear', 'follow-through', 'recovery')


def _need(ok, message):
    if not ok:
        raise ValueError(message)


def _int(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def _id(value):
    return type(value) is str and len(value) <= 64 and ID.fullmatch(value) is not None


def _point(point):
    return type(point) in (list, tuple) and len(point) == 2 and all(_int(v, -8192, 8192) for v in point)


def _delta(a, b):
    return [b[0]-a[0], b[1]-a[1]]


def _prepare(spec):
    _need(type(spec) is dict and spec.keys() == {'directions'}, 'Expected an explicit direction map.')
    dirs = spec['directions']
    _need(type(dirs) is dict and 1 <= len(dirs) <= 16, 'Direction count outside budget.')
    prepared = {}
    total = 0
    required = {'cel', 'exposure', 'phase', 'cues', 'pivot', 'feet'}
    for direction, clips in dirs.items():
        _need(_id(direction) and type(clips) is dict and 1 <= len(clips) <= 32, 'Invalid direction or segment table.')
        for segment, clip in clips.items():
            _need(_id(segment) and type(clip) is dict and {'loop', 'frames'} <= clip.keys() <=
                  {'loop', 'frames', 'variant'} and type(clip['loop']) is bool, 'Invalid segment fields.')
            frames, variant = clip['frames'], clip.get('variant')
            _need(type(frames) is list and 1 <= len(frames) <= 128 and (variant is None or _id(variant)),
                  'Invalid frame count or segment variant.')
            total += len(frames)
            _need(total <= 2048, 'Authored cel budget exceeded.')
            cursor, starts, rows = 0, [], []
            for row in frames:
                _need(type(row) is dict and required <= row.keys() <= required | {'variants', 'provenance_sha256'},
                      'Unexpected cel fields.')
                cel, exposure, phase, cues, pivot, feet = (row[k] for k in ('cel','exposure','phase','cues','pivot','feet'))
                variants, pin = row.get('variants', {}), row.get('provenance_sha256')
                _need(_id(cel) and _int(exposure, 1, 600) and phase in PHASES and _point(pivot)
                      and type(feet) is dict and len(feet) <= 16 and
                      all(_id(key) and _point(at) for key, at in feet.items()), 'Invalid frame or contact anchors.')
                _need(type(cues) is list and len(cues) <= 16 and all(map(_id, cues))
                      and len(set(cues)) == len(cues), 'Invalid or repeated entry cues.')
                _need(type(variants) is dict and len(variants) <= 16 and
                      all(_id(k) and _id(v) for k, v in variants.items())
                      and (not variants or variant is None or variant in variants), 'Unresolved segment variant.')
                _need(pin is None or (type(pin) is str and len(pin) == 64 and SHA.fullmatch(pin)),
                      'Invalid authored base cel provenance pin.')
                chosen = variants.get(variant, cel)
                starts.append(cursor)
                rows.append({'cel': chosen, 'base_cel': cel, 'exposure': exposure, 'phase': phase,
                             'cues': tuple(cues), 'pivot': list(pivot), 'feet': {k:list(v) for k,v in sorted(feet.items())},
                             'authored_base_sha256': pin})
                cursor += exposure
            _need(cursor <= LIMIT, 'Segment duration exceeds 3600 ticks.')
            prepared[direction,segment] = (clip['loop'], variant, cursor, starts, rows)
    return prepared


def sequence(spec, direction, segment, start_tick, count):
    """Sample an absolute half-open interval. A finite segment holds its last cel."""
    _need(_id(direction) and _id(segment) and _int(start_tick, 0, 2**31-1) and _int(count, 1, LIMIT)
          and start_tick+count <= 2**31, 'Invalid direction, segment or requested ticks.')
    prepared = _prepare(spec)
    _need((direction,segment) in prepared, 'Unknown direction or segment; no implicit fallback.')
    loop, variant, duration, starts, cels = prepared[direction,segment]
    samples = []
    for tick in range(start_tick,start_tick+count):
        finished = not loop and tick >= duration
        local = tick % duration if loop else min(tick,duration-1)
        slot = bisect_right(starts,local)-1
        row = cels[slot]
        entry = not finished and starts[slot] == local
        samples.append({'tick':tick,'local_tick':local,'cycle':tick//duration if loop else 0,
                        'frame_index':slot,'cel':row['cel'],'phase':row['phase'],'entered':entry,
                        'finished':finished,'cues':list(row['cues']) if entry else [],
                        'pivot':list(row['pivot']),'feet':{k:list(v) for k,v in row['feet'].items()}})
    first,last = cels[0],cels[-1]
    common = sorted(first['feet'].keys() & last['feet'].keys())
    feet_delta = {k:_delta(_delta(last['pivot'],last['feet'][k]),_delta(first['pivot'],first['feet'][k])) for k in common}
    pivot_delta = _delta(last['pivot'], first['pivot'])
    missing_feet = sorted(first['feet'].keys() ^ last['feet'].keys())
    return {'samples':samples,'audit':{'schema':'mossrail.studio-sprite-clock/v1',
            'direction':direction,'segment':segment,'variant':variant,'loop':loop,'duration':duration,
            'provenance':[{'start_tick':start,'cel':row['cel'],'base_cel':row['base_cel'],
                           'authored_base_sha256':row['authored_base_sha256'],'exposure':row['exposure'],
                           'phase':row['phase']} for start,row in zip(starts,cels)],
            'loop_seam':{'pivot_delta':pivot_delta,'feet_relative_delta':feet_delta,'unmatched_feet':missing_feet,
                         'exact':not any(pivot_delta) and not missing_feet and not any(map(any,feet_delta.values()))} if loop else None}}
