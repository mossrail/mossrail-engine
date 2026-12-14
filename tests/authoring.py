"""CLI contracts for lossless import, copy-on-write, previews and atomic conflicts."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False))


def test(binary):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)

        def call(*args, failure=False):
            proc = subprocess.run([binary, *map(str, args), "--json"], capture_output=True, text=True)
            assert proc.returncode == int(failure), (proc.args, proc.stdout, proc.stderr)
            return json.loads(proc.stderr if failure else proc.stdout)

        image = Image.new("RGBA", (14, 7))
        colors = ("#1c2d41", "#de955b", "#fff0ac80", "#61265e")
        px = [(28,45,65,255), (222,149,91,255), (255,240,172,128), (97,38,94,255)]
        for x in range(14):
            for y in range(7):
                if y in range(1,6) and x % 7 in range(1,6):
                    image.putpixel((x,y), px[(x+y)%4])
        png, spec, original = (root/name for name in ("atlas.png","import.json","original.json"))
        image.save(png)
        frames = [dict(id=name,rect=[i*7,0,7,7],pivot=[3,5],duration=i+5,hitbox=[-2,-3,5,4],
                       anchors={"tip":[3,1]},events=[{"tick":2,"type":"swish"}])
                  for i,name in enumerate(("idle","lean"))]
        write(spec,dict(version=1,id="sample",palette=colors,frames=frames))
        expected = hashlib.sha256(png.read_bytes()).hexdigest()
        assert call("asset","import","--in",png,"--spec",spec,"--out",original)["lossless"]
        original_bytes = original.read_bytes()
        info = call("asset","inspect","--in",original)
        assert info["dependencies"][0]["sha256"] == expected
        out = root/"proof"
        call("asset","render","--in",original,"--out",out)
        assert call("asset","render","--in",original,"--out",out)["cache_hit"]
        for i in range(2):
            assert Image.open(out/f"pose-{i}-1x.png").tobytes() == image.crop((i*7,0,(i+1)*7,7)).tobytes()
        assert Image.open(out/"pose-0-4x.png").size == (28,28)
        restored=root/"restored.json"
        call("asset","import","--in",out/"atlas.png","--spec",out/"reimport.json","--out",restored)
        assert all(f["changed_pixels"]==0 for f in call("asset","diff","--before",original,"--after",restored)["frames"])
        assert len(call("asset","render","--in",original,"--out",root/"static","--reduced-motion")["frames"])==1
        bigger=root/"atlas-2x.png"
        image.resize((28,14),Image.Resampling.NEAREST).save(bigger)
        scaled=root/"scaled-import.json"
        scaled_frames=[dict(f,rect=[v*2 for v in f["rect"]]) for f in frames]
        write(scaled,dict(version=1,id="sample",palette=colors,frames=scaled_frames,scale=2))
        scaled_out=root/"logical.json"
        assert call("asset","import","--in",bigger,"--spec",scaled,"--out",scaled_out)["lossless"]
        assert all(f["changed_pixels"]==0 for f in call("asset","diff","--before",original,"--after",scaled_out)["frames"])
        assert json.loads((out/"atlas.json").read_text())["frames"][1]["events"] == frames[1]["events"]

        source = json.loads(original_bytes)
        source["layers"].append({"id":"shine","mask":["#######"]*7})
        source["frames"][1]["cels"]["ink"] = source["frames"][0]["cels"]["ink"]
        approved = root/"approved.json"
        write(approved, source)
        approved_bytes = approved.read_bytes()
        rev = call("asset","inspect","--in",approved)["revision"]
        patch = root/"patch.json"
        write(patch,dict(version=1,base_revision=rev,operations=[
            dict(op="line",frame="idle",layer="shine",region=[2,1,3,1],mask=[".##"],color="3",**{"from":[0,1],"to":[6,1]})]))
        variant = root/"variant.json"
        dry=call("asset","patch","--in",approved,"--patch",patch,"--out",variant,"--dry-run")
        assert not variant.exists() and dry["changes"][0]["changed_pixels"]==2
        applied=call("asset","patch","--in",approved,"--patch",patch,"--out",variant)
        assert applied["revision"]==dry["revision"] and approved.read_bytes()==approved_bytes
        assert original.read_bytes()==original_bytes
        diff=call("asset","diff","--before",approved,"--after",variant,"--out",root/"diff")
        assert diff["frames"][0]["changed_pixels"]==2 and diff["frames"][0]["layers_changed"]==["shine"]
        assert diff["frames"][1]["changed_pixels"]==0
        assert call("asset","patch","--in",variant,"--patch",patch,"--dry-run",failure=True)["diagnostics"][0]["pointer"]=="/base_revision"
        before=variant.read_bytes()
        call("asset","patch","--in",approved,"--patch",patch,"--out",variant,failure=True)
        assert variant.read_bytes()==before
        assert not any(p.name.startswith(".variant.") for p in root.iterdir())

        wrong = root/"wrong.json"
        write(wrong,dict(version=1,id="sample",palette=colors[:2],frames=frames))
        failed=call("asset","import","--in",png,"--spec",wrong,"--out",root/"blocked.json",failure=True)
        assert failed["diagnostics"][0]["details"]["unmapped_unique"]==2
        assert not (root/"blocked.json").exists()
        preview=call("asset","import","--in",png,"--spec",wrong,"--out",root/"preview","--preview")
        assert preview["preview"] and not preview["lossless"] and (root/"preview"/"frame-0.png").exists()
        indexed = root/"indexed.png"
        image.convert("P",palette=Image.Palette.ADAPTIVE,colors=5).save(indexed,bits=4)
        call("asset","import","--in",indexed,"--spec",spec,"--out",root/"indexed.json")
        print("Authoring PNG/GIF-independent: lossless RGBA, SHA-256, copy-on-write, metadata, cache and atomic conflicts")


if __name__ == "__main__":
    test(str(Path(sys.argv[1]).resolve()))
