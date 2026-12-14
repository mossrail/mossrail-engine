"""Drive the opt-in gameplay framework through the actual native 2D runtime."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else ROOT / "build/engine"
DEMO = ROOT / "demos/portable/ronda-neon"
PROFILE = ROOT / "fixtures/gameplay-framework/ronda-neon.json"


def write(file, obj):
    file.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf8")
    return file


def read(file):
    return json.loads(file.read_bytes())


class GameplayFramework(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def launch(self, *args, code=0):
        proc = subprocess.run([ENGINE,*map(str,args)], cwd=self.root, stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=25)
        self.assertEqual(code,proc.returncode,(proc.stdout,proc.stderr))
        return proc

    def fingerprints(self):
        return {p.relative_to(self.root): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.root.rglob("*") if p.is_file()}

    def framework(self, profile=PROFILE, project=DEMO, *, script=None, frames=200, code=0):
        before=self.fingerprints()
        pinned=Path(profile).read_bytes()
        source=(project/"project.json").read_bytes()
        proc=self.launch("gameplay-framework","run",profile,"--project",project,"--input",
                         script or project/"input.json","--frames",frames,code=code)
        self.assertEqual(before,self.fingerprints())
        self.assertEqual(pinned,Path(profile).read_bytes())
        self.assertEqual(source,(project/"project.json").read_bytes())
        if code:
            self.assertEqual(b"",proc.stdout)
            return proc.stderr.decode()
        return json.loads(proc.stdout)

    @staticmethod
    def native_events(report, kind):
        return [(row,event) for row in report["events"] for event in row["engine"] if event["type"]==kind]

    def test_ronda_goal_progression_and_effect_identity(self):
        result=self.framework()
        self.assertEqual(result,self.framework())
        self.assertEqual("mossrail.gameplay-framework/v1",result["schema"])
        self.assertEqual(("keyboard","player","topdown-rpg"),(result["controller"],result["pawn"],result["genre"]))
        self.assertEqual(("won",179),(result["rules"]["phase"],result["processed_frames"]))
        self.assertTrue(result["rules"]["objectives"]["exit"]["complete"])
        self.assertEqual([178],[row["frame"] for row,_ in self.native_events(result,"goal")])
        self.assertEqual(1,result["checkpoints"]["captures"])
        self.assertEqual(20,result["checkpoints"]["next_frame"])
        rows={row["frame"]:row for row in result["events"]}
        self.assertEqual(15,rows[0]["effects"]["attributes"]["armor"])
        self.assertEqual(17,rows[0]["effects"]["attributes"]["mana"])
        self.assertIn({"type":"ability_used","id":"guard"},rows[0]["effects"]["signals"])
        self.assertIn({"type":"ability_denied","id":"guard","reason":"cooldown"},rows[1]["effects"]["signals"])
        self.assertEqual(17,rows[1]["effects"]["attributes"]["mana"])
        self.assertTrue(rows[19]["rules"]["checkpoint"])
        self.assertIn({"type":"interact","actor":"keeper"},rows[19]["engine"])
        self.assertIn({"type":"progression_skill_unlocked","skill":"focus"},rows[20]["progression"]["signals"])
        progress=result["progression"]
        self.assertEqual(30,progress["xp"])
        self.assertEqual({"focus"},set(progress["skills"]))
        self.assertEqual({"bright-light","night-patrol"},set(progress["perks"]))
        self.assertEqual(("watch","east-watch",5,3),(progress["faction"],progress["team"],
                       progress["reputation"]["watch"],progress["relationships"]["keeper"]))

    def coin_stage(self):
        stage=self.root/"ronda-with-token"
        shutil.copytree(DEMO,stage)
        project=read(stage/"project.json")
        project["loot"]="tested-loot.json"
        project["loot_at"]=[[5,7]]
        write(stage/"project.json",project)
        write(stage/"tested-loot.json",[{"id":"beacon","weight":1,"color":12}])
        return stage

    def test_real_collectible_from_staged_level_updates_score_and_xp(self):
        result=self.framework(project=self.coin_stage())
        coins=self.native_events(result,"coin")
        self.assertEqual(1,len(coins))
        frame,coin=coins[0]
        self.assertEqual("beacon",coin["item"])
        self.assertEqual(100,frame["rules"]["score"])
        self.assertEqual(5,frame["progression"]["xp"])
        self.assertEqual(100,result["rules"]["score"])
        self.assertEqual(35,result["progression"]["xp"])
        self.assertEqual("won",result["rules"]["phase"])

    def test_recollecting_one_placement_after_respawn_cannot_award_it_twice(self):
        profile=read(PROFILE)
        profile["commands"]=[{"frame":7,"action":{"type":"damage","amount":100}}]
        replay=write(self.root/"recollect.json",profile)
        result=self.framework(replay,project=self.coin_stage(),frames=18)
        hits=self.native_events(result,"coin")
        self.assertEqual(2,len(hits))
        first,again=(evt["instance"] for _,evt in hits)
        self.assertEqual(first,again)
        self.assertEqual([100,100],[row["rules"]["score"] for row,_ in hits])
        self.assertEqual([5,5],[row["progression"]["xp"] for row,_ in hits])
        self.assertEqual(1,result["checkpoints"]["restores"])

    def test_death_rewinds_real_scene_checkpoint_but_timer_stays_absolute(self):
        profile=read(PROFILE)
        profile["commands"].append({"frame":110,"action":{"type":"damage","amount":100}})
        profile=write(self.root/"death.json",profile)
        result=self.framework(profile,frames=117)
        rows={row["frame"]:row for row in result["events"]}
        captured=rows[19]
        restore=next(row for row in rows.values() if row["rules"]["respawn"])
        death=rows[110]
        self.assertFalse(death["scene_stepped"])
        self.assertIn({"type":"defeated"},death["effects"]["signals"])
        self.assertEqual(("down",2),(death["rules"]["life_state"],death["rules"]["lives"]))
        self.assertEqual((1,1,20),(result["checkpoints"]["captures"],result["checkpoints"]["restores"],
                                   result["checkpoints"]["next_frame"]))
        self.assertEqual(112,restore["frame"])
        self.assertNotEqual(restore["pre_restore_pivot"],restore["pivot"])
        self.assertEqual(captured["pivot"],restore["pivot"])
        self.assertEqual(116,result["rules"]["elapsed"])
        self.assertEqual(100,result["effects"]["vitality"]["health"])

    def test_other_native_genres_move_and_match_regular_native_goal_and_coin_events(self):
        for genre in ("platformer","roguelike"):
            with self.subTest(genre=genre):
                project=self.root/genre
                self.launch("--new",project,"--template",genre)
                script=ROOT/"tests/fixtures"/(genre+"-input.json")
                output=self.root/(genre+"-regular")
                self.launch("--project",project,"--input",script,"--frames",120,"--headless",1,"--out",output)
                oracle=read(output/"telemetry.json")["frames"]
                actual=self.framework(project=project,script=script,frames=120)
                self.assertEqual(genre,actual["genre"])
                self.assertNotEqual(actual["initial_pivot"],actual["final_pivot"])
                selected=actual["processed_frames"]
                for kind in ("goal","coin"):
                    expected=[(row["frame"],event) for row in oracle[:selected] for event in row["events"]
                              if event["type"]==kind]
                    measured=self.native_events(actual,kind)
                    projected=[(row["frame"],{k:v for k,v in evt.items() if k!="instance"})
                               for row,evt in measured]
                    self.assertEqual(expected,projected)
                    if kind=="coin" and genre=="roguelike":
                        self.assertEqual([15,41],[row["frame"] for row,_ in measured])
                        self.assertEqual({"ember"},{evt["item"] for _,evt in measured})
                        self.assertEqual(2,len({evt["instance"] for _,evt in measured}))
                        self.assertEqual([100,200],[row["rules"]["score"] for row,_ in measured])
                        self.assertEqual([5,10],[row["progression"]["xp"] for row,_ in measured])

    def test_timeout_movement_blocking_and_invalid_profile(self):
        profile=read(PROFILE)
        profile["commands"]=profile["commands"][:1]
        profile["effects"]["statuses"][0]["modifiers"]["movement"]=-100
        profile["rules"]["timer_ticks"]=8
        result=self.framework(write(self.root/"time.json",profile),frames=30)
        self.assertEqual(("lost",8,0),(result["rules"]["phase"],result["processed_frames"],
                                      result["rules"]["timer_remaining"]))
        blocked=result["events"][0]
        self.assertTrue(blocked["movement_blocked"])
        self.assertTrue(blocked["scene_stepped"])
        self.assertEqual(result["initial_pivot"],blocked["pivot"])
        self.assertTrue(any(row["frame"]==3 and not row["movement_blocked"] for row in result["events"]))
        self.assertNotEqual(result["initial_pivot"],result["final_pivot"])
        profile["controller"]["pawn"]="wrong"
        self.assertIn("FRAMEWORK_CONTROLLER",self.framework(write(self.root/"bad.json",profile),code=1))


if __name__=="__main__":
    unittest.main()
