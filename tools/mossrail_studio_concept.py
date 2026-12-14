"""Portable, credential-free concept-art handoff and review for Mossrail agents."""
import argparse
import io
import zipfile
from pathlib import Path

from mossrail_art_direction_compare import _read, PIN
from mossrail_document import Workspace, decode, encode, sha
from mossrail_studio_art_bible import keys, require, slug
from mossrail_studio_concept_regions import composite, import_transparent
from mossrail_studio_concept_sheet import inspect_sheet

ROOT = Path(__file__).resolve().parents[1]
PORTABLE = 'mossrail.concept-job/v1'
WORKFLOW = {'imagegen': ['generate', 'edit'], 'local-png': ['generate', 'edit']}
SHEET = ('front', 'profile', 'back', 'neutral', 'happy', 'worried', 'rain', 'winter', 'environment')


def note(n, lo=10, hi=4000):
    return isinstance(n, str) and lo <= len(n.strip()) <= hi and '\x00' not in n


def pinned(w, row):
    require(keys(row, ('path', 'sha256')) and isinstance(row['sha256'], str) and PIN.fullmatch(row['sha256']),
            'Expected a pinned PNG record.')
    raw = _read(w, row['path'])
    require(sha(raw) == row['sha256'], 'PNG does not match its source pin.', path=row['path'])
    return raw


def job(w, item):
    require(keys(item, ('id', 'provider', 'operation', 'prompt', 'reference', 'deliverable')) and slug(item['id']), 'Invalid job.')
    provider, operation = item['provider'], item['operation']
    require(type(provider) is str and operation in WORKFLOW.get(provider, []), 'Unsupported provider or operation.')
    require(note(item['prompt']), 'Prompt is missing or too long.')
    require(item['deliverable'] in ('sheet-3x3', 'transparent-png'), 'Unsupported deliverable.')
    require(item['reference'] is not None or operation != 'edit', 'An edit requires its original reference.')
    if item['reference'] is not None:
        pinned(w, item['reference'])
    adapter = {'invocation': 'external-tool-handoff' if provider == 'imagegen' else 'local-export-handoff',
               'mode': operation, 'prompt': item['prompt'], 'reference': item['reference'],
               'expected': list(SHEET) if item['deliverable'] == 'sheet-3x3' else ['transparent-png']}
    return {'schema': PORTABLE, 'job': item, 'job_sha256': sha(encode(item)), 'adapter': adapter}


def accept(w, item, response):
    plan = job(w, item)
    require(keys(response, ('job_sha256', 'id', 'artifact', 'receipt')) and slug(response['id'])
            and response['job_sha256'] == plan['job_sha256'] and note(response['receipt'], hi=500),
            'The returned candidate must match a job and include provenance.')
    raw = pinned(w, response['artifact'])
    if item['deliverable'] == 'sheet-3x3':
        assets, report = inspect_sheet(raw)
    else:
        png, report = import_transparent(w, response['artifact']['path'])
        require(raw == png, 'The source changed during import.')
        assets = {'transparent': png}
    return {'job': plan, 'response': response, 'image': report}, assets


def choose(w, manifest):
    require(keys(manifest, ('job', 'candidates', 'selection')), 'Invalid selection manifest.')
    require(type(manifest['candidates']) is list and 1 <= len(manifest['candidates']) <= 8, 'Expected at most eight candidates.')
    sel = manifest['selection']
    require(keys(sel, ('id', 'reviewer', 'reason')) and slug(sel['id']) and note(sel['reviewer'], 3, 100)
            and note(sel['reason'], hi=1000), 'Selection needs an ID, reviewer and reason.')
    rows, chosen = {}, None
    for r in manifest['candidates']:
        proof, assets = accept(w, manifest['job'], r)
        require(r['id'] not in rows, 'Duplicate candidate ID.')
        rows[r['id']] = proof
        if r['id'] == sel['id']:
            chosen = assets
    require(chosen is not None, 'Selection refers to a missing candidate.')
    return {'schema': 'mossrail.concept-review/v1', 'selection': sel, 'candidates': rows}, chosen


def region(w, envelope):
    require(keys(envelope, ('job', 'candidate', 'mask')), 'Invalid region plan.')
    require(envelope['job']['operation'] == 'edit' and envelope['job']['deliverable'] == 'transparent-png', 'Region plan needs an edit job.')
    reviewed, _ = accept(w, envelope['job'], envelope['candidate'])
    pinned(w, envelope['mask'])
    base = envelope['job']['reference']
    art = envelope['candidate']['artifact']
    # Pass the actual read-once pins to the compositing module via its
    # Workspace-compatible reader so inputs cannot change after validation.
    pins = {r['path']: pinned(w, r) for r in (base, art, envelope['mask'])}
    class Snapshot:
        def read(self, path, limit):
            raw = pins[path]
            require(len(raw) <= limit, 'Pinned PNG exceeds compositing limit.')
            return raw, sha(raw)
    png, report = composite(Snapshot(), base['path'], art['path'], envelope['mask']['path'])
    return {'schema': 'mossrail.concept-region/v1', 'candidate': reviewed, 'region': report}, {'regional.png': png}


def package(report, assets):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.writestr(zipfile.ZipInfo('review.json'), encode(report))
        for key, raw in sorted(assets.items()):
            path = key if key.endswith('.png') else key + '.png'
            z.writestr(zipfile.ZipInfo(path), raw)
    return out.getvalue()


def main():
    from mossrail_document import Fault
    import sys
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('op', choices=('plan', 'select', 'region'))
    p.add_argument('--input', required=True, help='Workspace-relative JSON manifest.')
    p.add_argument('--zip', action='store_true', help='Emit reviewed assets and JSON as ZIP to stdout.')
    a = p.parse_args()
    try:
        with Workspace(ROOT, ROOT / 'build/engine', read_only=True) as w:
            d = decode(w.read(a.input, 128 * 1024)[0])
            report, assets = (job(w, d), {}) if a.op == 'plan' else (choose(w, d) if a.op == 'select' else region(w, d))
            sys.stdout.buffer.write(package(report, assets) if a.zip else encode(report))
    except (Fault, OSError, ImportError, ValueError) as exc:
        p.exit(2, encode(exc.data if isinstance(exc, Fault) else {'message': str(exc)}).decode())


if __name__ == '__main__':
    main()
