"""Browser QA: author, scrub, play, replace sprites, reuse hierarchy, and reopen."""
import io
import json
import os
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path
from playwright.sync_api import sync_playwright

EDITOR = Path(__file__).resolve().parents[1] / "tools/scene-editor.html"


def png(color, w=16, h=16):
    buf = io.BytesIO()
    buf.write(b"\x89PNG\r\n\x1a\n")
    def chunk(tag, data):
        buf.write(struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data)))
    chunk(b"IHDR", struct.pack(">2I5B", w, h, 8, 2, 0, 0, 0))
    chunk(b"IDAT", zlib.compress((b"\0" + bytes(color) * w) * h))
    chunk(b"IEND", b"")
    return buf.getvalue()


def args(name, kind, data):
    return {"name": name, "mimeType": kind, "buffer": data}


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.environ["CHROMIUM"], args=["--no-sandbox"])
    page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, accept_downloads=True)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(EDITOR.as_uri())
    def tap(id):
        page.locator("#" + id).tap()

    def edit(id, value):
        field = page.locator("#" + id)
        field.fill(str(value))
        field.evaluate("el => el.dispatchEvent(new Event('change', {bubbles:true}))")

    def export(id):
        with page.expect_download() as ev:
            tap(id)
        return json.loads(Path(ev.value.path()).read_text())

    def pixel(x, y):
        return page.locator("#canvas").evaluate(
            "(c,[x,y])=>[...c.getContext('2d').getImageData(x,y,1,1).data]", [x, y]
        )

    def seek(t):
        page.locator("#motion-time").evaluate(
            "(i,t)=>{i.value=t;i.dispatchEvent(new Event('input',{bubbles:true}))}", t
        )

    scene = {"version": 1, "nodes": [
        {"id": "Guardião"}, {"id": "Onça", "parent": "Guardião"},
    ], "visual": {"camera": {"x": 0, "y": 0, "width": 208, "height": 112}}}
    page.locator("#file").set_input_files(args("scene.json", "application/json", json.dumps(scene).encode()))
    page.locator("#tree [data-node='Onça']").tap()
    page.locator("#png-file").set_input_files(args("gold.png", "image/png", png((205, 104, 49))))
    page.locator("#status").get_by_text("PNG vinculado ao nó.").wait_for()
    page.locator("#tree [data-node='Guardião']").tap()
    tap("tab-timeline")
    tap("motion-key")
    seek(2)
    tap("motion-stop")
    edit("x", 72)
    tap("motion-key")
    seek(1)
    tap("fit-art")
    zoom = page.locator("#zoom-status").inner_text().split("%")[0]
    cx, cy, scale, ratio = page.locator("#canvas").evaluate(
        "c=>[c.width/2,c.height/2,Math.min((c.clientWidth-28)/208,(c.clientHeight-28)/112),c.width/c.clientWidth]"
    )
    assert pixel(round(cx+scale*36*ratio), round(cy)) == [205, 104, 49, 255], zoom
    saved = export("export")
    assert saved["nodes"][0]["local"]["position"] == [72, 0]
    assert [key["local"]["position"] for key in saved["visual"]["motion"]["tracks"]["Guardião"]] == [[0, 0], [72, 0]]
    if os.environ.get("OFICINA_NATIVE"):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp)
            path=tmp/"mesa-export.json"
            path.write_text(json.dumps(saved),encoding="utf-8")
            out=tmp/"native-render"
            native=subprocess.run([str(Path(os.environ["OFICINA_NATIVE"]).resolve()),"scene-visual","render",
                                   str(path),"--out",str(out),"--time-ms","1000"],check=True,capture_output=True,text=True)
            assert json.loads(native.stdout)["sample_seconds"]==1
            with Image.open(out/"frame.png") as im:
                assert im.getpixel((104+36,56))==(205,104,49,255)
                assert im.getpixel((104,56))==(0,0,0,0)
        print("Mesa JSON export -> render C++: pixel da pose interpolada bate")
    tap("motion-run")
    page.wait_for_function("document.querySelector('#motion-clock').value !== '1,00 s'")
    tap("motion-run")
    tap("motion-stop")
    page.locator("#tree [data-node='Onça']").tap()
    page.locator("#png-file").set_input_files(args("green.png", "image/png", png((34, 144, 80))))
    page.locator("#status").get_by_text("PNG trocado no mesmo nó.").wait_for()
    sprite = export("export")["visual"]["sprites"]["Onça"]
    assert sprite["data"] != saved["visual"]["sprites"]["Onça"]["data"]
    assert sprite["pivot"] == [8, 8] and sprite["frame_width"] == 16
    page.locator("#png-file").set_input_files(args("wrong.png", "image/png", png((34, 144, 80), 8, 8)))
    page.locator("#status").get_by_text("Os quadros não cabem no PNG.").wait_for()
    assert export("export")["visual"]["sprites"]["Onça"] == sprite
    page.locator("#tree [data-node='Guardião']").tap()
    prefab = export("prefab-export")
    assert prefab["nodes"][0]["parent"] is None
    assert "camera" not in prefab["visual"]
    page.locator("#prefab-file").set_input_files(args("branch.json", "application/json", json.dumps(prefab).encode()))
    page.locator("#status").get_by_text("Ramo inserido como cópia editável.").wait_for()
    expanded = export("export")
    assert [(n["id"], n["parent"]) for n in expanded["nodes"]] == [
        ("Guardião", None), ("Onça", "Guardião"), ("Guardião · 2", "Guardião"), ("Onça · 2", "Guardião · 2")]
    assert expanded["visual"]["sprites"]["Onça · 2"] == sprite
    assert expanded["visual"]["motion"]["tracks"]["Guardião · 2"] == saved["visual"]["motion"]["tracks"]["Guardião"]
    tap("undo")
    assert len(export("export")["nodes"]) == 2
    tap("redo")
    page.reload()
    assert export("export") == expanded
    assert page.locator("body").evaluate("b=>b.scrollWidth <= document.documentElement.clientWidth")
    assert not errors, errors
    browser.close()
print("Mesa: prévia interpolada, play/pause, troca de PNG, ramo reutilizável, undo/redo e reabertura por toque OK")
