"""Optional local Chromium smoke. No external URLs, physical phone or external audio."""
from pathlib import Path
import json
import os
import socket
import subprocess
import sys
import time

from playwright.sync_api import expect, sync_playwright

ROOT=Path(__file__).resolve().parents[1]
GAME=ROOT/"games/lume"
KEY="pixel.lume-vale-das-lanternas.save.1"


def check(binary,out):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    url=f"http://127.0.0.1:{port}/"
    server=subprocess.Popen([sys.executable,GAME/"play.py","--engine",binary,"--port",str(port)],
                            stdout=subprocess.PIPE,text=True)
    try:
        assert server.stdout.readline().startswith("Lume")
        with sync_playwright() as tools:
            browser=tools.chromium.launch(executable_path=os.environ.get("CHROMIUM","/usr/bin/chromium"),
                                          args=["--no-sandbox"],headless=True)
            context=browser.new_context(viewport={"width":1440,"height":900},reduced_motion="reduce")
            page=context.new_page()
            errors=[]
            audio=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.on("request",lambda req:audio.append(req.url) if req.url.endswith(".wav") else None)
            page.goto(url)
            image=page.locator("#picture")
            expect(image).to_have_attribute("data-layout","landscape")
            page.screenshot(path=out/"web-title.png",full_page=True)
            expect(page.locator("#primary")).to_have_text("Começar história")
            page.keyboard.press("Enter")
            expect(page.locator("#primary")).to_have_text("Continuar")
            page.keyboard.press("Enter")
            expect(page.locator("#primary")).to_have_text("Interagir")
            assert not audio
            expect(page.locator("#chapter-label")).to_have_text("Jardim do Entardecer")
            page.screenshot(path=out/"web-jardim.png",full_page=True)
            page.locator("#sound").click()
            expect(page.locator("#sound")).to_have_attribute("aria-pressed","true")
            page.wait_for_timeout(350)
            assert any(addr.endswith("jardim.wav") for addr in audio)
            page.keyboard.press("ArrowRight")
            expect(page.locator("#count")).to_have_text("1 de 9 encontradas")
            progress=page.evaluate("(key)=>JSON.parse(localStorage.getItem(key))",KEY)
            assert progress["actions"][-1]=="right"
            page.set_viewport_size({"width":390,"height":844})
            expect(image).to_have_attribute("data-layout","portrait")
            assert page.evaluate("() => document.querySelector('#picture').naturalWidth") == 240
            page.screenshot(path=out/"web-celular.png",full_page=True)
            expect(page.locator('[data-action="up"]')).to_be_visible()
            page.keyboard.press("Escape")
            expect(page.locator("dialog")).to_be_visible()
            page.set_viewport_size({"width":1024,"height":670})
            expect(image).to_have_attribute("data-layout","landscape")
            expect(page.locator("dialog")).to_be_visible()
            page.keyboard.press("ArrowRight")
            assert page.evaluate("(key)=>JSON.parse(localStorage.getItem(key))",KEY)==progress
            page.keyboard.press("Escape")
            expect(page.locator("dialog")).to_be_hidden()
            page.reload()
            expect(page.locator("#count")).to_have_text("1 de 9 encontradas")
            fresh=browser.new_context(viewport={"width":820,"height":1024},has_touch=True)
            tab=fresh.new_page()
            tab.goto(url)
            expect(tab.locator("#count")).to_have_text("0 de 9 encontradas")
            tab.locator("#primary").tap()
            tab.locator("#primary").tap()
            expect(tab.locator("#primary")).to_have_text("Interagir")
            tab.locator('[data-action="right"]').tap()
            expect(tab.locator("#count")).to_have_text("1 de 9 encontradas")
            assert not errors,errors
            (out/"web.json").write_text(json.dumps({"status":"verified","browser":browser.version,
               "views":["1440x900 landscape","390x844 portrait","1024x670 landscape","820x1024 emulated touch"],
               "checks":["keyboard move","touch move","portrait raster","modal during rotate","audio gesture and mute default",
                         "save reload","separate browser storage","no page errors"]},indent=2)+"\n")
            browser.close()
    finally:
        server.terminate();server.wait(timeout=5)


if __name__=="__main__":
    out=Path(sys.argv[2]).resolve()
    out.mkdir(parents=True,exist_ok=True)
    check(str(Path(sys.argv[1]).resolve()),out)
