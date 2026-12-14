"""Exercise actor visibility from an actual native render, not from predicted rectangles."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
DEMO=ROOT/"demos/portable/ronda-neon"

def main():
    engine=Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as directory:
        root=Path(directory)
        project=root/"project"
        shutil.copytree(DEMO,project)
        doc_path=project/"project.json"
        doc=json.loads(doc_path.read_text())
        player=doc["player"]
        player.pop("effect",None)
        player.pop("amplitude",None)
        doc["actors"].append({"id":"mirror","at":player["at"],"sprite":player["sprite"]})
        doc_path.write_text(json.dumps(doc))
        def run(name,*args,code=0):
            out=root/name
            method=subprocess.run([str(engine),"--project",str(project),"--frames","2",
                "--out",str(out),*args],capture_output=True,text=True,timeout=20)
            assert method.returncode==code,method.stderr
            return out
        baseline=run("baseline","--capture","1","--scale","1")
        for frame in (0,1):
            current=run(f"probe_{frame}","--capture","1","--scale","1","--visual-frame",str(frame))
            for name in ("telemetry.json","animation.gif","screenshot.png","audio.wav"):
                assert (baseline/name).read_bytes()==(current/name).read_bytes(),name
            report=json.loads((current/"visual.json").read_text())
            assert report["version"]==1 and report["frame"]==frame
            rows={row["id"]:row for row in report["entities"]}
            player,mirror=rows["player"],rows["mirror"]
            assert player["screen_pivot"]==mirror["screen_pivot"]
            assert player["drawn_pixels_in_canvas"]==mirror["drawn_pixels_in_canvas"]>0
            assert mirror["topmost_sprite_pixels"]==0 and mirror["topmost_rect"] is None
            assert mirror["covered_by_other_sprites"]==player["drawn_pixels_in_canvas"]
            assert not player["covered_by_other_sprites"] and player["clipped_pixels"]==0
            assert not player["filtered_by_fog_of_war"]
            left,top,right,bottom=player["topmost_rect"]
            assert left<right and top<bottom
            assert 0<=left<=right<=report["resolution"][0] and 0<=top<=bottom<=report["resolution"][1]
            assert sum(row["topmost_sprite_pixels"] for row in rows.values())<=report["resolution"][0]*report["resolution"][1]
        run("range","--visual-frame","2",code=1)
        run("headless","--headless","1","--visual-frame","0",code=1)
        print("Visual probe: true per-pixel sprite overlap, camera-relative geometry, byte-identical artifacts and strict frame bounds.")

if __name__=="__main__":
    main()
