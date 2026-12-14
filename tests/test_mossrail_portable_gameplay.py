"""Offline browser: real Ronda Neon portable WASM replay drives authored quest + loot."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / 'fixtures/portable-gameplay/ronda-neon.json'
KEY = {'left': 1, 'right': 2, 'up': 4, 'down': 8, 'jump': 16, 'interact': 32}


def run(entry, chromium, expect_visual_script=False):
    fixture = ROOT / 'demos/portable/ronda-neon/input.json'
    inputs = {r['frame']: sum(KEY[k] for k in r['keys']) for r in json.loads(fixture.read_bytes())['events']}
    sequence, mask = [], 0
    for frame in range(200):
        mask = inputs.get(frame, mask)
        sequence.append(mask)

    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        output = temp / 'campaign.html'
        installer = [sys.executable, ROOT / 'tools/mossrail_gameplay_portable.py', '--entry', entry,
                     '--profile', PROFILE, '--out', output]
        subprocess.run(installer, check=True, timeout=15)
        wasm = re.compile(rb'<script id="oficina-wasm"[^>]*>([A-Za-z0-9+/=]+)</script>')
        assert wasm.search(entry.read_bytes()).group(1) == wasm.search(output.read_bytes()).group(1)
        assert subprocess.run(installer, capture_output=True, timeout=15).returncode == 2
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=chromium, args=['--no-sandbox'])
            context = browser.new_context(offline=True)
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda exc: errors.append(str(exc)))
            context.on('console', lambda msg: errors.append(msg.text) if msg.type == 'error' else None)
            page.goto(entry.as_uri())
            page.wait_for_function('globalThis.OficinaPortable !== undefined')
            baseline = page.evaluate('masks => OficinaPortable.replay(masks)', sequence)
            page.goto(output.as_uri())
            page.wait_for_function('globalThis.OficinaPortable !== undefined')
            result, extensions = page.evaluate('masks => [OficinaPortable.replay(masks), OficinaPortable.extensions()]', sequence)
            snap = extensions['gameplay']
            if expect_visual_script:
                graph = extensions['visual-script']
                assert graph['ok'] and graph['state']['state']['completed'] is True
            assert result == baseline, 'WASM frames, state or audio changed when attaching the session bridge'
            assert snap['ok'] and snap['state']['fault'] is None
            state = snap['state']
            matches = [r for r in state['receipts']]
            assert [r['engine_type'] for r in matches] == ['interact', 'goal']
            assert matches[0]['engine_actor'] == 'keeper'
            assert all(any(e['type'] == record['engine_type'] and e.get('actor') == record['engine_actor']
                           for e in result[record['frame']]['state']['events']) for record in matches)
            journal = state['game']['quests']['journal']
            assert journal[0]['status'] == 'complete'
            assert state['game']['inventory']['coins'] == 8
            assert {row['item'] for row in state['game']['inventory']['rows']} == {'seal', 'medal'}
            again = page.evaluate('masks => {OficinaPortable.replay(masks);return OficinaPortable.extensions().gameplay;}', sequence)
            assert again == snap, 'replay reset must reproduce campaign state'
            page.locator('#reset').click()
            reset = page.evaluate('() => OficinaPortable.extensions().gameplay.state')
            assert reset['receipts'] == [] and reset['game']['quests']['journal'][0]['status'] == 'active'
            assert reset['game']['inventory']['coins'] == 3
            # Independent of the replay helper: the RAF/input loop must deliver
            # the transient interaction event produced by real keyboard input.
            page.keyboard.down('ArrowRight')
            page.wait_for_function('OficinaPortable.state().entities[0].pivot[0] >= 110')
            page.keyboard.up('ArrowRight')
            page.keyboard.down('KeyE')
            page.wait_for_function("OficinaPortable.extensions().gameplay.state.receipts.some(r => r.engine_actor === 'keeper')")
            page.keyboard.up('KeyE')

            # Real campaign softlock: flood the only slot with a required
            # seal, leaving no slot for the mandatory medal reward.
            blocked_profile = json.loads(PROFILE.read_bytes())
            blocked_profile['gameplay']['inventory']['slots'] = 1
            blocked_input = temp / 'blocked-profile.json'
            blocked_input.write_text(json.dumps(blocked_profile), encoding='utf-8')
            blocked = temp / 'blocked.html'
            subprocess.run([sys.executable, ROOT / 'tools/mossrail_gameplay_portable.py',
                            '--entry', entry, '--out', blocked, '--profile', blocked_input],
                           check=True, timeout=15)
            page.goto(blocked.as_uri())
            page.wait_for_function('globalThis.OficinaPortable !== undefined')
            bad_replay, bad = page.evaluate(
                'm => [OficinaPortable.replay(m),OficinaPortable.extensions().gameplay.state]',
                sequence + [0] * 60)
            assert bad_replay[:len(sequence)] == baseline
            assert bad_replay[-1]['state']['goal'] is True
            assert bad['fault']['code'] == 'INV_CAPACITY'
            assert bad['fault']['frame'] == matches[-1]['frame']
            assert bad['game']['quests']['journal'][0]['status'] == 'active'
            assert bad['game']['inventory']['coins'] == 3
            assert [r['item'] for r in bad['game']['inventory']['rows']] == ['seal']
            page.locator('#reset').click()
            assert page.evaluate('OficinaPortable.extensions().gameplay.state.fault') is None
            assert not errors, errors
            browser.close()
    report = {'frames_exact': len(result), 'offline_chromium': True, 'goal': result[-1]['state']['goal'],
              'engine_events': [{'frame': r['frame'], 'type': r['engine_type']} for r in matches],
              'quest': journal[0]['status'], 'coins': 8, 'reset': True, 'live_keyboard_interact': True,
              'capacity_softlock': {'engine_goal': True, 'quest': 'active', 'fault': 'INV_CAPACITY',
                                    'frame': bad['fault']['frame'], 'followup_frames': 60}}
    if expect_visual_script:
        report['composed_visual_script'] = True
    print(json.dumps(report, sort_keys=True))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--entry', type=Path, required=True)
    parser.add_argument('--chromium', default=os.environ.get('CHROMIUM'))
    parser.add_argument('--expect-visual-script', action='store_true')
    args = parser.parse_args()
    run(args.entry.resolve(), args.chromium, args.expect_visual_script)
