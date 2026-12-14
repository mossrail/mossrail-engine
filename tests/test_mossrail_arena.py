"""End-to-end local fantasy arena checks, with disposable authored scenarios."""
import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def fighter(id_, team, pos, **stats):
    return {'id': id_, 'team': team, 'pos': pos, 'radius': 1,
            'life': 80, 'shield': 0, 'energy': 50, 'mana': 50, 'stamina': 50,
            'armor': 0, 'resist': {}, **stats}


def ability(id_, **fields):
    return {'id': id_, 'style': 'melee', 'kind': 'physical', 'damage': 40,
            'range': 8, 'radius': 1, 'speed': 1, 'resource': 'mana', 'cost': 5,
            'cooldown': 2, 'windup': 0, 'max_charge': 0, 'combo_window': 0,
            'critical_ppm': 0, 'critical_multiplier_ppm': 2_000_000,
            'stagger': 0, 'invulnerability': 0, 'knockback': 0, **fields}


def command(tick, actor, kind, **params):
    return dict(tick=tick, actor=actor, kind=kind, **params)


def scenario(actors, abilities, commands, *, ticks=12, friendly_fire=False):
    return dict(schema='mossrail.arena/v1', ticks=ticks, seed=11, friendly_fire=friendly_fire,
                actors=actors, abilities=abilities, commands=commands)


def cast(tick, ability_id, target, who='mage'):
    return command(tick, who, 'cast', value=ability_id, target=target)


class FantasyArena(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='mr-arena-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / 'scenario.json'

    def cli(self, model):
        raw = json.dumps(model).encode()
        self.path.write_bytes(raw)
        run = subprocess.run([ROOT / 'mossrail', '--workspace', self.root, 'arena', 'run',
                              '--scenario', self.path.name], capture_output=True, timeout=20)
        self.assertEqual(self.path.read_bytes(), raw)
        self.assertEqual(list(self.root.iterdir()), [self.path])
        return run

    def report(self, model):
        run = self.cli(model)
        self.assertEqual(run.returncode, 0, run.stderr.decode())
        self.assertEqual(run.stderr, b'')
        report = json.loads(run.stdout)
        self.assertEqual(report['schema'], 'mossrail.arena-report/v1')
        return report

    def test_shield_first_resistance_armor_and_guard_resources(self):
        actors = [
            fighter('mage', 'dawn', [0, 0, 0]),
            fighter('dummy', 'dusk', [4, 0, 0], shield=12, armor=5,
                    resist={'physical': 250_000}),
        ]
        commands = [
            command(0, 'dummy', 'guard', value='block'), cast(0, 'staff', 'dummy'),
            cast(1, 'staff', 'dummy'), cast(5, 'staff', 'dummy'),
        ]
        model = scenario(actors, [ability('staff')], commands)
        result = self.report(model)
        target = result['actors']['dummy']
        self.assertEqual((target['life'], target['shield'], target['stamina']), (65, 0, 42))
        self.assertEqual(result['actors']['mage']['mana'], 40)
        hits = [e for e in result['events'] if e['type'] == 'impact']
        self.assertEqual([(e['status'], e['life_damage'], e['shield_damage']) for e in hits],
                         [('block', 0, 2), ('hit', 15, 10)])
        impact_cues = [cue for cue in result['feedback']['cues'] if cue['damage_number'] is not None]
        self.assertEqual([(c['impact_style'], c['damage_number'], c['hitstop_ticks']) for c in impact_cues],
                         [('shield', {'life': 0, 'shield': 2}, 1), ('hit', {'life': 15, 'shield': 10}, 2)])
        self.assertEqual(result['visual_duration_ticks'], model['ticks'] + 3)
        self.assertEqual([row['tick'] for row in result['timeline']], list(range(model['ticks'])))
        for row in result['timeline']:
            self.assertRegex(row['state_sha256'], r'^[0-9a-f]{64}$')
        self.assertEqual(self.cli(model).stdout, self.cli(model).stdout)

    def test_swept_orb_and_true_3d_offset(self):
        model = scenario([
            fighter('mage', 'dawn', [0, 0, 0]),
            fighter('dummy', 'dusk', [17, 0, 0]),
            fighter('upper', 'dusk', [17, 0, 9]),
            fighter('anchor', 'dusk', [50, 0, 0]),
        ], [ability('orb', style='orb', kind='arcane', range=60, speed=45)], [
            cast(0, 'orb', 'anchor'),
        ])
        result = self.report(model)
        self.assertEqual(result['actors']['dummy']['life'], 40)
        self.assertEqual(result['actors']['upper']['life'], 80)
        self.assertEqual(result['actors']['anchor']['life'], 80)
        hits = [e for e in result['events'] if e['type'] == 'impact']
        self.assertEqual([e['target'] for e in hits], ['dummy'])

    def test_friendly_fire_flag_changes_damage(self):
        model = scenario([
            fighter('mage', 'dawn', [0, 0, 0]),
            fighter('ally', 'dawn', [12, 0, 0]),
            fighter('dummy', 'dusk', [22, 0, 0]),
        ], [ability('ray', style='beam', kind='arcane', range=30)], [
            cast(0, 'ray', 'dummy'),
        ])
        denied = self.report(model)
        allowed = self.report({**model, 'friendly_fire': True})
        self.assertEqual(denied['actors']['ally']['life'], 80)
        self.assertEqual(allowed['actors']['ally']['life'], 40)
        self.assertEqual(denied['actors']['dummy']['life'], 40)

    def test_charge_release_combo_and_cooldown(self):
        model = scenario([
            fighter('mage', 'dawn', [0, 0, 0], mana=10),
            fighter('dummy', 'dusk', [4, 0, 0], life=400),
        ], [ability('charge', damage=12, windup=1, max_charge=3, combo_window=6)], [
            command(0, 'mage', 'lock', target='dummy'),
            command(1, 'mage', 'cast', value='charge'),
            command(3, 'mage', 'release'),
            cast(4, 'charge', 'dummy'),  # still cooling down from tick 3
            cast(5, 'charge', 'dummy'),
            command(7, 'mage', 'release'),
            cast(10, 'charge', 'dummy'),  # mana exhausted
        ])
        result = self.report(model)
        self.assertEqual(result['actors']['mage']['mana'], 0)
        releases = [event for event in result['events'] if event['type'] == 'release']
        self.assertEqual([(e['tick'], e['target'], e['charge'], e['combo']) for e in releases],
                         [(3, 'dummy', 1, 1), (7, 'dummy', 1, 2)])
        impact = [event for event in result['events'] if event['type'] == 'impact']
        self.assertEqual([e['tick'] for e in impact], [3, 7])
        self.assertEqual([e['life_damage'] for e in impact], [13, 15])
        self.assertEqual([e['tick'] for e in result['events'] if e['type'] == 'denied'], [4, 10])

    def test_active_dodge_and_parry_protect_life(self):
        model = scenario([
            fighter('mage', 'dawn', [0, 0, 0]),
            fighter('dummy', 'dusk', [4, 0, 0]),
        ], [ability('blade')], [
            command(0, 'dummy', 'guard', value='dodge'), cast(0, 'blade', 'dummy'),
            command(3, 'dummy', 'guard', value='parry'), cast(3, 'blade', 'dummy'),
            cast(6, 'blade', 'dummy'),
        ])
        report = self.report(model)
        self.assertEqual((report['actors']['dummy']['life'], report['actors']['dummy']['stamina']), (40, 22))
        hits = [event for event in report['events'] if event['type'] == 'impact']
        self.assertEqual([e['status'] for e in hits], ['dodge', 'parry', 'hit'])
        self.assertEqual([e['life_damage'] for e in hits], [0, 0, 40])

    def test_invalid_geometry_and_commands_reject_cleanly(self):
        model = scenario([fighter('mage', 'dawn', [0, 0, 0]),
                          fighter('dummy', 'dusk', [4, 0, 0])], [ability('staff')],
                         [cast(0, 'staff', 'dummy')])
        bad_actor = copy.deepcopy(model)
        bad_actor['actors'][1]['radius'] = -1
        bad_cast = copy.deepcopy(model)
        bad_cast['commands'][0]['value'] = 'missing'
        for obj in (bad_actor, bad_cast):
            with self.subTest(obj=obj):
                rejected = self.cli(obj)
                self.assertNotEqual(rejected.returncode, 0)
                self.assertEqual(rejected.stdout, b'')
                fault = json.loads(rejected.stderr)['diagnostics'][0]
                self.assertTrue(fault['code'].startswith('MR_ARENA'), fault)


if __name__ == '__main__':
    unittest.main()
