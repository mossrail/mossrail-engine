#!/usr/bin/env python3
"""Native external camera samples without changing session playback or bundle."""
import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT/"build/engine"


def camera(**updates):
    return {"eye":[0,8,0], "target":[0,0,0], "projection":"orthographic",
            "fov":55,"span":6,"hide_player":False,**updates}


def sample(**updates):
    return {"action":"camera-view","camera_view":camera(**updates)}


def raster(row):
    return base64.b64decode(row["indexed_frame"],validate=True)


class SpaceCamera(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="mossrail-space-camera-")))
        self.world = self.root/"world.json"
        self.world.write_text(json.dumps({
            "version":1,"ticks":120,"sky":0,
            "palette":["#07132b","#253631","#456542","#78934a","#834434","#b47a52","#e9b072",
                       "#892026","#b43a58","#ee6d76"],
            "materials":{"floor":[1,2,3],"block":[4,5,6],"player":[7,8,9]},
            "player":{"at":[0,0,0],"material":"player"},
            "boxes":[{"id":"floor","min":[-8,-.5,-8],"max":[8,0,8],"material":"floor"},
                     {"id":"marker","min":[1,0,1],"max":[2,1,2],"material":"block"}],
        }))

    def run_native(self, commands, bundle=None):
        command = [ENGINE,"workshop","session3d","--in",self.world]
        if bundle: command += ["--out",bundle]
        result = subprocess.run(command, text=True, capture_output=True, timeout=15,
                                input="".join(json.dumps(row)+"\n" for row in commands),check=True)
        self.assertEqual(result.stderr,"")
        return [json.loads(line) for line in result.stdout.splitlines()]

    def test_external_rasters_project_actual_geometry_and_hide_only_rendered_player(self):
        commands = [sample(), sample(hide_player=True), sample(projection="perspective"),
                    sample(eye=[0,-8,0]), sample(fov=1000,span=.01),
                    sample(span=900), sample(), {"end":True}]
        handshake, top, hidden, perspective, below, narrow, wide, second, end = self.run_native(commands)
        self.assertEqual(handshake["size"],[320,180])
        self.assertEqual(end,{"ok":True,"end":True,"tick":0})
        for row in (top,hidden,perspective,below,narrow,wide,second):
            self.assertEqual(set(row),{"ok","next_tick","indexed_frame","camera"})
            self.assertIs(row["ok"],True)
            self.assertEqual(row["next_tick"],0)
            self.assertEqual(len(raster(row)),320*180)
            self.assertLess(max(raster(row)),len(handshake["palette"]))
        self.assertEqual(top,second)
        player_colors = set(raster(top)) & {7,8,9}
        self.assertTrue(player_colors)
        self.assertFalse(set(raster(hidden)) & {7,8,9})
        self.assertTrue(set(raster(hidden)) & {4,5,6})
        self.assertNotEqual(raster(top),raster(perspective))
        self.assertNotEqual(raster(top),raster(below))
        self.assertEqual((narrow["camera"]["fov"],narrow["camera"]["span"]),(95,.25))
        self.assertEqual(wide["camera"]["span"],200)
        self.assertNotEqual(raster(top),raster(wide))

    def test_samples_and_rejections_are_not_logged_as_simulation_or_bundled(self):
        first = {"action":"n","ticks":10,"debug":True}
        second = {"action":"turn_right","ticks":2}
        clean, altered = self.root/"clean",self.root/"altered"
        base = self.run_native([first,second,{"end":True}],clean)
        invalid = [
            sample(target=[0,8,0]),sample(target=[0,7.999,0]),sample(eye=[400,8,0]),
            sample(projection="other"),sample(fov=0),sample(span=-2),sample(hide_player=1),
            {**sample(),"ticks":2},
        ]
        responses = self.run_native([sample(),first,*invalid,sample(hide_player=True),
                                     second,{"end":True}],altered)
        self.assertEqual(responses[2],base[1])
        self.assertEqual(responses[-2:],base[-2:])
        for response in responses[3:-3]:
            self.assertIs(response["ok"],False)
            self.assertEqual(response["next_tick"],10)
            self.assertNotIn("indexed_frame",response)
        self.assertEqual(responses[-3]["next_tick"],10)
        for filename in ("trace.jsonl","commands.jsonl","session.json","last.png"):
            self.assertEqual((clean/filename).read_bytes(),(altered/filename).read_bytes())


if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        ENGINE = Path(sys.argv.pop(1)).resolve()
    unittest.main()
