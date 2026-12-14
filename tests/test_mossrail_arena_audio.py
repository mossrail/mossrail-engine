"""Play actual arena-emitted cues through the existing sample-addressed mixer."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave

ROOT=Path(__file__).resolve().parents[1]
FIX=Path('fixtures/arena-combat')

class ArenaAudio(unittest.TestCase):
    def test_actual_cues_cross_into_mixer_and_no_synthetic_damage(self):
        def arena(*flags):
            return subprocess.check_output([ROOT/'mossrail','arena','run','--scenario',FIX/'orchard.json',*flags],cwd=ROOT)
        report=json.loads(arena())
        track=arena('--format','feedback-track')
        doc=json.loads(track)
        self.assertEqual(doc['frame_count'],report['visual_duration_ticks'])
        frames={e['type']:row['frame'] for row in doc['frames'] for e in row['events']}
        self.assertEqual(frames['critical_tone'],2)
        self.assertEqual(frames['heal_tone'],21)
        self.assertTrue(any(e['type']=='impact' and e['target']=='moss' and e['life_damage']==10 for e in report['events']))
        self.assertEqual([e['healed'] for e in report['events'] if e['type']=='heal'],[8])
        with tempfile.TemporaryDirectory(prefix='mossrail-arena-audio-') as tmp:
            p=Path(tmp)
            (p/'track.json').write_bytes(track)
            subprocess.run([sys.executable,ROOT/'tools/mossrail_audio_mix.py','--score',ROOT/FIX/'diagnostic-audio.json',
                            '--media-root',ROOT/FIX,'--telemetry',p/'track.json','--out',p/'render'],
                           timeout=15,check=True,capture_output=True)
            mix=json.loads((p/'render/report.json').read_bytes())
            self.assertEqual({r['id']:r['start'] for r in mix['sources']},{'proof-critical':1600,'proof-heal':16800})
            with wave.open(str(p/'render/audio.wav'),'rb') as w:
                self.assertEqual((w.getnframes(),w.getframerate()),(48000,48000))
                self.assertTrue(any(w.readframes(48000)))

if __name__=='__main__':
    unittest.main()
